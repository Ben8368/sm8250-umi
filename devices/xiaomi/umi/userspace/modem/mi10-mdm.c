// SPDX-License-Identifier: GPL-2.0
/*
 * mi10-mdm: boot the Mi 10's SDX55 modem without Android's mdm_helper and ks,
 * on the stock 4.19 kernel or on mainline. From mi-10-hotspot.
 *
 * What the kernel expects from userspace (drivers/esoc, drivers/bus/mhi):
 *  - a "request engine" registered on /dev/esoc-0 (ESOC_REG_REQ_ENG);
 *  - someone holding /dev/subsys_esoc0 open: opening it powers the modem up
 *    (subsystem_get) and blocks until boot is confirmed; closing it powers
 *    the modem down;
 *  - on ESOC_REQ_IMG: the modem is out of reset. PCIe2 is not enumerated at
 *    boot on this board (qcom,boot-option = 1); the kernel brings the link
 *    up during power-on, and we only enumerate it if the modem is still not
 *    on the bus. The MHI driver then loads sdx55m/sbl1.mbn by itself, and
 *    SBL asks for the rest of its images over Sahara on the SAHARA channel.
 *    We serve those from a map file (image id -> file or partition), then
 *    send ESOC_IMG_XFER_DONE, and ESOC_BOOT_DONE once MDM2AP_STATUS is high;
 *  - on ESOC_REQ_DEBUG (the modem crashed and offers RAM dumps): we take no
 *    dumps and answer ESOC_DEBUG_DONE, so the kernel restarts it.
 *
 * The modem keeps its NV (IMEI, calibration, settings) in the phone's
 * mdm1m9kefs1..3 partitions: it receives them as Sahara images at boot, and
 * in mission mode it "syncs" them back over the EFS channel (Sahara memory
 * debug: a region table, then reads). We save those regions to a RAM
 * directory and never write to the phone's storage: partitions and files
 * are only ever opened read-only.
 *
 * On mainline (-M) there is no esoc: the MHI PCI driver loads SBL over BHI
 * by itself, and the SAHARA and EFS channels are /dev/mhi_sahara and
 * /dev/mhi_efs (mhi_sahara_cdev). We serve SBL whenever /dev/mhi_sahara
 * exists; it goes away when the modem reaches mission mode and comes back
 * if the modem restarts.
 *
 * Usage: mi10-mdm -m MAP [-e EFS_DIR] [-l LINK_INFO]    (stock esoc kernel)
 *        mi10-mdm -M -m MAP [-e EFS_DIR]                (mainline)
 *   MAP lines: "<image id> <path>"; '#' starts a comment.
 * Test hooks (no esoc): -S FD serves image loading on an open fd,
 *   -E FD serves EFS sync on an open fd.
 */

#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <inttypes.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <time.h>
#include <unistd.h>

#include "mi10-mdm-sahara.h"

/* include/uapi/linux/esoc_ctrl.h of the device kernel */
#define ESOC_CODE		0xCC
#define ESOC_WAIT_FOR_REQ	_IOR(ESOC_CODE, 2, unsigned int)
#define ESOC_NOTIFY		_IOW(ESOC_CODE, 3, unsigned int)
#define ESOC_GET_STATUS		_IOR(ESOC_CODE, 4, unsigned int)
#define ESOC_REG_REQ_ENG	_IO(ESOC_CODE, 7)
#define ESOC_SET_BOOT_FAIL_ACT	_IOW(ESOC_CODE, 10, unsigned int)

enum { BOOT_FAIL_ACTION_SHUTDOWN = 2 };
enum {
	ESOC_IMG_XFER_DONE = 1, ESOC_BOOT_DONE, ESOC_BOOT_FAIL,
	ESOC_IMG_XFER_RETRY, ESOC_IMG_XFER_FAIL, ESOC_UPGRADE_AVAILABLE,
	ESOC_DEBUG_DONE, ESOC_DEBUG_FAIL,
};
enum {
	ESOC_REQ_IMG = 1, ESOC_REQ_DEBUG, ESOC_REQ_SHUTDOWN,
	ESOC_REQ_SEND_SHUTDOWN, ESOC_REQ_CRASH_SHUTDOWN,
};

static const char *efs_dir = "/var/run/mi10-mdm/efs";
static char link_info[64] = "0306_02.01.00";
/* channel device nodes, set in main() */
static char sahara_name[96];
static char efs_name[96];
static int kmsg_fd = -1;

void logmsg(int to_kmsg, const char *fmt, ...)
{
	char line[512];
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vsnprintf(line, sizeof(line) - 1, fmt, ap);
	va_end(ap);
	if (n < 0)
		return;
	if (n > (int)sizeof(line) - 2)
		n = sizeof(line) - 2;
	line[n++] = '\n';
	if (write(STDERR_FILENO, line, n) < 0) {
		/* nothing to do */
	}
	if (to_kmsg && kmsg_fd >= 0) {
		char k[540];
		int m = snprintf(k, sizeof(k), "mi10: modem: %.*s", n, line);

		if (write(kmsg_fd, k, m) < 0) {
			/* nothing to do */
		}
	}
}
/* ---- device nodes and the bus ------------------------------------------ */

/*
 * Open /dev/<name>, (re)making the node from sysfs first: procd's hotplug
 * normally makes it, but after a modem restart a stale node could point at
 * a minor number that now belongs to another channel.
 */
static int open_node(const char *name, int flags)
{
	char path[128], pat[160];
	unsigned int ma, mi;
	struct stat st;
	glob_t g;
	FILE *f;

	snprintf(path, sizeof(path), "/dev/%s", name);
	snprintf(pat, sizeof(pat), "/sys/class/*/%s/dev", name);
	if (glob(pat, 0, NULL, &g) == 0) {
		f = fopen(g.gl_pathv[0], "r");
		if (f && fscanf(f, "%u:%u", &ma, &mi) == 2 &&
		    (stat(path, &st) || st.st_rdev != makedev(ma, mi))) {
			unlink(path);
			mknod(path, S_IFCHR | 0600, makedev(ma, mi));
		}
		if (f)
			fclose(f);
		globfree(&g);
	}
	return open(path, flags | O_CLOEXEC);
}

/*
 * MHI channel devices exist only while the modem is in the matching state
 * (class mhi_uci on the stock kernel, misc on mainline).
 */
static int node_exists(const char *name)
{
	char pat[160];
	glob_t g;
	int found;

	snprintf(pat, sizeof(pat), "/sys/class/*/%s", name);
	found = glob(pat, 0, NULL, &g) == 0;
	if (found)
		globfree(&g);
	return found;
}

static int modem_on_pci(void)
{
	glob_t g;
	int found = 0;

	if (glob("/sys/bus/pci/devices/*/device", 0, NULL, &g))
		return 0;
	for (size_t i = 0; i < g.gl_pathc && !found; i++) {
		FILE *f = fopen(g.gl_pathv[i], "r");
		unsigned int id = 0;

		if (f && fscanf(f, "%x", &id) == 1 && id == 0x0306)
			found = 1;
		if (f)
			fclose(f);
	}
	globfree(&g);
	return found;
}

/* PCIe root complex for the modem: cell-index == domain from link_info */
static int enumerate_pcie(void)
{
	unsigned int domain = 2;
	char want[64] = "";
	glob_t g;
	int done = -1;

	sscanf(link_info, "%*x_%u.", &domain);
	if (glob("/sys/bus/platform/devices/*/enumerate", 0, NULL, &g)) {
		info("no PCIe 'enumerate' attribute in sysfs");
		return -1;
	}
	for (size_t i = 0; i < g.gl_pathc; i++) {
		char ci[256];
		uint8_t be[4];
		int f;

		snprintf(ci, sizeof(ci), "%.*s/of_node/cell-index",
			 (int)(strrchr(g.gl_pathv[i], '/') - g.gl_pathv[i]), g.gl_pathv[i]);
		f = open(ci, O_RDONLY);
		if (f < 0)
			continue;
		if (read(f, be, 4) == 4 &&
		    (unsigned)(be[0] << 24 | be[1] << 16 | be[2] << 8 | be[3]) == domain)
			snprintf(want, sizeof(want), "%s", g.gl_pathv[i]);
		close(f);
	}
	if (!*want && g.gl_pathc)
		info("no PCIe controller with cell-index %u", domain);
	if (*want) {
		int f = open(want, O_WRONLY);

		if (f >= 0 && write(f, "1", 1) == 1)
			done = 0;
		if (f >= 0)
			close(f);
		info("PCIe%u enumeration requested (%s)%s", domain, want, done ? ": write failed" : "");
	}
	globfree(&g);
	return done;
}

static int wait_node(const char *name, int seconds)
{
	for (int i = 0; i < seconds * 10; i++) {
		if (node_exists(name))
			return 0;
		usleep(100000);
	}
	return -1;
}

/* ---- esoc -------------------------------------------------------------- */

/*
 * Note: these ioctls return a positive value on success too
 * (ESOC_WAIT_FOR_REQ returns the number of bytes it read), so only a
 * negative return is a failure.
 */
static int esoc_fd = -1;
/* set while the power thread is inside open(/dev/subsys_esoc0) */
static volatile sig_atomic_t powering;

static void notify(unsigned int what)
{
	if (ioctl(esoc_fd, ESOC_NOTIFY, &what) < 0)
		info("ESOC_NOTIFY %u failed: %s", what, strerror(errno));
}

/*
 * The power thread waits in open() for the boot to be confirmed, and that
 * wait cannot be interrupted: a process exiting mid-boot would hang there
 * forever. Telling the kernel the boot failed ends the wait (the kernel
 * then powers the modem off), so the process can exit. Async-signal-safe.
 */
static void abort_boot(void)
{
	unsigned int v = ESOC_BOOT_FAIL;

	if (powering && esoc_fd >= 0)
		ioctl(esoc_fd, ESOC_NOTIFY, &v);
}

static void die_esoc(const char *what)
{
	info("%s: %s", what, strerror(errno));
	abort_boot();
	exit(1);
}

static int load_images(void)
{
	const char *sahara = sahara_name;
	int fd, ret;

	for (int tries = 0; tries < 2 && !node_exists(sahara); tries++) {
		if (!modem_on_pci())
			enumerate_pcie();
		if (wait_node(sahara, 20) == 0)
			break;
		info("no Sahara channel (%s) after 20 s%s", sahara,
		     modem_on_pci() ? " (modem is on PCIe)" : " (modem not on PCIe)");
	}
	fd = open_node(sahara, O_RDWR);
	if (fd < 0) {
		info("cannot open /dev/%s: %s", sahara, strerror(errno));
		return -1;
	}
	info("serving boot images on /dev/%s", sahara);
	reset_images();
	ret = sahara_images(fd);
	close(fd);
	return ret;
}

static void *efs_thread(void *arg)
{
	const char *efs = efs_name;

	(void)arg;
	for (;;) {
		int fd;

		while (!node_exists(efs))
			sleep(1);
		fd = open_node(efs, O_RDWR);
		if (fd < 0) {
			sleep(1);
			continue;
		}
		info("EFS sync channel open (/dev/%s)", efs);
		efs_serve(fd, efs_dir);
		close(fd);
		sleep(1);
	}
	return NULL;
}

static void *power_thread(void *arg)
{
	int fd;

	(void)arg;
	info("powering the modem up (open /dev/subsys_esoc0)");
	powering = 1;
	fd = open_node("subsys_esoc0", O_RDONLY);
	powering = 0;
	if (fd < 0) {
		info("modem power-up FAILED: %s", strerror(errno));
		exit(1);
	}
	info("modem is up (boot confirmed to the kernel)");
	for (;;)
		pause();	/* holding the fd keeps the modem powered */
	return NULL;
}

static void on_signal(int sig)
{
	(void)sig;
	abort_boot();
	_exit(0);	/* closing subsys_esoc0 powers the modem down */
}

static void run_esoc(void)
{
	unsigned int v = BOOT_FAIL_ACTION_SHUTDOWN;
	pthread_t t;

	esoc_fd = open_node("esoc-0", O_RDWR);
	if (esoc_fd < 0)
		die_esoc("cannot open /dev/esoc-0");
	if (ioctl(esoc_fd, ESOC_SET_BOOT_FAIL_ACT, &v) < 0)
		info("ESOC_SET_BOOT_FAIL_ACT failed: %s", strerror(errno));
	if (ioctl(esoc_fd, ESOC_REG_REQ_ENG) < 0)
		die_esoc("cannot register with esoc (ESOC_REG_REQ_ENG)");
	pthread_create(&t, NULL, efs_thread, NULL);
	pthread_create(&t, NULL, power_thread, NULL);

	for (;;) {
		unsigned int req = 0, st = 0;
		int i;

		if (ioctl(esoc_fd, ESOC_WAIT_FOR_REQ, &req) < 0) {
			if (errno == EINTR)
				continue;
			die_esoc("ESOC_WAIT_FOR_REQ failed");
		}
		switch (req) {
		case ESOC_REQ_IMG:
			info("the modem is out of reset and wants its images");
			if (load_images()) {
				info("image transfer FAILED");
				notify(ESOC_IMG_XFER_FAIL);
				break;
			}
			notify(ESOC_IMG_XFER_DONE);
			/* the kernel gives MDM2AP_STATUS 120 s (MDM2AP_STATUS_TIMEOUT_MS) */
			for (i = 0; i < 1200; i++) {
				if (ioctl(esoc_fd, ESOC_GET_STATUS, &st) >= 0 && st)
					break;
				usleep(100000);
			}
			if (st) {
				info("MDM2AP status is high after %.1f s: boot done", i / 10.0);
				notify(ESOC_BOOT_DONE);
			} else {
				info("MDM2AP status never went high: boot FAILED");
				notify(ESOC_BOOT_FAIL);
			}
			break;
		case ESOC_REQ_DEBUG:
			info("the modem crashed and offers RAM dumps: skipped, restarting it");
			notify(ESOC_DEBUG_DONE);
			break;
		case ESOC_REQ_SHUTDOWN:
		case ESOC_REQ_SEND_SHUTDOWN:
		case ESOC_REQ_CRASH_SHUTDOWN:
			info("shutdown request %u from the kernel", req);
			break;
		default:
			info("unknown esoc request %u", req);
			break;
		}
	}
}

/* ---- mainline: no esoc ------------------------------------------------ */

static void run_mhi(void)
{
	pthread_t t;

	pthread_create(&t, NULL, efs_thread, NULL);
	for (;;) {
		int fd, ret;

		info("waiting for the modem to reach SBL (/dev/%s)", sahara_name);
		while (!node_exists(sahara_name))
			usleep(200000);
		fd = open_node(sahara_name, O_RDWR);
		if (fd < 0) {
			info("cannot open /dev/%s: %s", sahara_name, strerror(errno));
			sleep(1);
			continue;
		}
		info("the modem is in SBL and wants its images (/dev/%s)", sahara_name);
		reset_images();
		ret = sahara_images(fd);
		close(fd);
		info(ret ? "image transfer FAILED" : "images served, waiting for mission mode");
		/* the node goes away once the modem leaves SBL */
		for (int i = 1; node_exists(sahara_name); i++) {
			sleep(1);
			if (i == 30)
				info("the modem is still in SBL 30 s later");
		}
		info("the modem left SBL");
	}
}

int main(int argc, char **argv)
{
	int mainline = 0;
	const char *map = NULL;
	int sahara_fd = -1, efs_fd = -1;
	int opt;

	while ((opt = getopt(argc, argv, "Mm:e:l:S:E:")) != -1) {
		switch (opt) {
		case 'M': mainline = 1; break;
		case 'm': map = optarg; break;
		case 'e': efs_dir = optarg; break;
		case 'l': snprintf(link_info, sizeof(link_info), "%s", optarg); break;
		case 'S': sahara_fd = atoi(optarg); break;
		case 'E': efs_fd = atoi(optarg); break;
		default:
			fprintf(stderr, "usage: %s [-M] -m MAP [-e EFS_DIR] [-l LINK_INFO]\n", argv[0]);
			return 2;
		}
	}
	if (!map || load_map(map))
		return 2;
	signal(SIGTERM, on_signal);
	signal(SIGINT, on_signal);
	signal(SIGPIPE, SIG_IGN);

	if (sahara_fd >= 0)
		return sahara_images(sahara_fd) ? 1 : 0;
	if (efs_fd >= 0) {
		efs_serve(efs_fd, efs_dir);
		return 0;
	}
	kmsg_fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
	if (mainline) {
		snprintf(sahara_name, sizeof(sahara_name), "mhi_sahara");
		snprintf(efs_name, sizeof(efs_name), "mhi_efs");
		run_mhi();
		return 0;
	}
	snprintf(sahara_name, sizeof(sahara_name), "mhi_%s_pipe_2", link_info);
	snprintf(efs_name, sizeof(efs_name), "mhi_%s_pipe_10", link_info);
	run_esoc();
	return 0;
}
