// SPDX-License-Identifier: GPL-2.0
/* Sahara image delivery and EFS synchronization for mi10-mdm (from mi-10-hotspot). */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <poll.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "mi10-mdm-sahara.h"

/* Sahara commands */
enum {
	SAHARA_HELLO = 0x1, SAHARA_HELLO_RESP, SAHARA_READ_DATA,
	SAHARA_END_OF_IMAGE, SAHARA_DONE, SAHARA_DONE_RESP, SAHARA_RESET,
	SAHARA_RESET_RESP, SAHARA_MEM_DEBUG, SAHARA_MEM_READ,
	SAHARA_CMD_READY, SAHARA_SWITCH_MODE, SAHARA_EXECUTE,
	SAHARA_EXECUTE_RESP, SAHARA_EXECUTE_DATA, SAHARA_MEM_DEBUG64,
	SAHARA_MEM_READ64, SAHARA_READ_DATA64, SAHARA_RESET_STATE,
};

#define MAX_IMAGES	64
#define PKT_MAX		0x10000
#define IO_TIMEOUT_MS	60000
#define MEM_CHUNK	0x40000
#define REGION_MAX	(64u << 20)

struct image {
	unsigned int id;
	char path[256];
	int fd;
	off_t size;
	uint64_t sent;
};

static struct image images[MAX_IMAGES];
static int n_images;

static double now(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec + ts.tv_nsec / 1e9;
}

/* ---- map file ---------------------------------------------------------- */

int load_map(const char *file)
{
	char line[512];
	FILE *f = fopen(file, "r");

	if (!f) {
		info("cannot open image map %s: %s", file, strerror(errno));
		return -1;
	}
	while (fgets(line, sizeof(line), f) && n_images < MAX_IMAGES) {
		struct image *im = &images[n_images];
		char *p = strchr(line, '#');

		if (p)
			*p = 0;
		if (sscanf(line, "%u %255s", &im->id, im->path) != 2)
			continue;
		im->fd = -1;
		n_images++;
	}
	fclose(f);
	dbg("image map %s: %d entries", file, n_images);
	return 0;
}

void reset_images(void)
{
	for (int i = 0; i < n_images; i++)
		images[i].sent = 0;
}

static struct image *find_image(unsigned int id)
{
	for (int i = 0; i < n_images; i++) {
		struct image *im = &images[i];

		if (im->id != id)
			continue;
		if (im->fd < 0) {
			im->fd = open(im->path, O_RDONLY | O_CLOEXEC);
			if (im->fd < 0) {
				info("image %u: cannot open %s: %s", id, im->path, strerror(errno));
				return NULL;
			}
			im->size = lseek(im->fd, 0, SEEK_END);
		}
		return im;
	}
	info("image %u requested, but the map has no file for it", id);
	return NULL;
}

/* ---- channel I/O ------------------------------------------------------- */

static int wait_readable(int fd, int ms)
{
	struct pollfd p = { .fd = fd, .events = POLLIN };
	int r;

	do
		r = poll(&p, 1, ms);
	while (r < 0 && errno == EINTR);
	if (r == 0)
		errno = ETIMEDOUT;
	return r > 0 ? 0 : -1;
}

/* One packet: the MHI char device returns one transfer per read. */
static ssize_t read_pkt(int fd, void *buf, size_t len, int ms)
{
	ssize_t n;

	if (wait_readable(fd, ms))
		return -1;
	do
		n = read(fd, buf, len);
	while (n < 0 && errno == EINTR);
	if (n == 0)
		errno = EPIPE;
	return n > 0 ? n : -1;
}

static int read_exact(int fd, void *buf, size_t len)
{
	uint8_t *p = buf;

	while (len) {
		ssize_t n = read_pkt(fd, p, len, IO_TIMEOUT_MS);

		if (n < 0)
			return -1;
		p += n;
		len -= n;
	}
	return 0;
}

static int write_all(int fd, const void *buf, size_t len)
{
	const uint8_t *p = buf;

	while (len) {
		ssize_t n = write(fd, p, len);

		if (n < 0 && (errno == EINTR || errno == EAGAIN)) {
			usleep(1000);
			continue;
		}
		if (n <= 0)
			return -1;
		p += n;
		len -= n;
	}
	return 0;
}

static int send_words(int fd, int n, ...)
{
	uint32_t w[16];
	va_list ap;

	va_start(ap, n);
	for (int i = 0; i < n; i++)
		w[i] = va_arg(ap, uint32_t);
	va_end(ap);
	return write_all(fd, w, n * 4);
}

static uint32_t le32(const uint8_t *p)
{
	return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24;
}

static uint64_t le64(const uint8_t *p)
{
	return le32(p) | (uint64_t)le32(p + 4) << 32;
}

static void hexdump(const char *what, const uint8_t *p, size_t n)
{
	char s[3 * 48 + 1] = "";

	if (n > 48)
		n = 48;
	for (size_t i = 0; i < n; i++)
		sprintf(s + 3 * i, "%02x ", p[i]);
	info("%s: %s", what, s);
}

static int hello_resp(int fd, const uint8_t *pkt, size_t n)
{
	uint32_t ver = n >= 12 ? le32(pkt + 8) : 0;
	uint32_t mode = n >= 24 ? le32(pkt + 20) : 0;

	dbg("HELLO version %u, mode %u", ver, mode);
	/* cmd, length, version, version compatible, status, mode, reserved[6] */
	return send_words(fd, 12, SAHARA_HELLO_RESP, 0x30, 2, 1, 0, mode,
			  0, 0, 0, 0, 0, 0);
}

static int serve_read(int fd, uint32_t id, uint64_t off, uint64_t len)
{
	static uint8_t buf[1 << 20];
	struct image *im = find_image(id);

	if (!im)
		return -1;
	if (im->sent == 0)
		dbg("image %u: first read (%s, %lld bytes)", id, im->path, (long long)im->size);
	while (len) {
		size_t chunk = len > sizeof(buf) ? sizeof(buf) : len;
		ssize_t n = 0;

		if ((off_t)off < im->size)
			n = pread(im->fd, buf, chunk, off);
		if (n < 0) {
			info("image %u: read error at %llu: %s", id,
			     (unsigned long long)off, strerror(errno));
			return -1;
		}
		if ((size_t)n < chunk) {
			/* beyond the end of the file: pad with zeros */
			memset(buf + n, 0, chunk - n);
		}
		if (write_all(fd, buf, chunk)) {
			info("image %u: channel write failed: %s", id, strerror(errno));
			return -1;
		}
		off += chunk;
		len -= chunk;
		im->sent += chunk;
	}
	return 0;
}

/*
 * Serve the boot images SBL asks for. Returns 0 once the modem reports the
 * whole transfer complete (DONE_RESP status 1).
 */
int sahara_images(int fd)
{
	static uint8_t pkt[PKT_MAX];
	double t0 = now(), ti = t0;
	int count = 0;

	for (;;) {
		ssize_t n = read_pkt(fd, pkt, sizeof(pkt), IO_TIMEOUT_MS);
		uint32_t cmd;

		if (n < 0) {
			info("Sahara: channel read failed: %s", strerror(errno));
			return -1;
		}
		if (n < 8) {
			hexdump("Sahara: short packet", pkt, n);
			continue;
		}
		cmd = le32(pkt);
		switch (cmd) {
		case SAHARA_HELLO:
			if (hello_resp(fd, pkt, n))
				return -1;
			break;
		case SAHARA_READ_DATA:
			if (n < 20 || serve_read(fd, le32(pkt + 8), le32(pkt + 12), le32(pkt + 16)))
				return -1;
			break;
		case SAHARA_READ_DATA64:
			if (n < 32 || serve_read(fd, (uint32_t)le64(pkt + 8), le64(pkt + 16), le64(pkt + 24)))
				return -1;
			break;
		case SAHARA_END_OF_IMAGE: {
			uint32_t id = n >= 12 ? le32(pkt + 8) : 0;
			uint32_t st = n >= 16 ? le32(pkt + 12) : 0;
			struct image *im = NULL;

			for (int i = 0; i < n_images; i++)
				if (images[i].id == id)
					im = &images[i];
			if (st) {
				info("Sahara: the modem rejected image %u (%s), status %u",
				     id, im ? im->path : "?", st);
				return -1;
			}
			info("image %u loaded (%s, %.1fs)", id,
			     im ? strrchr(im->path, '/') + 1 : "?", now() - ti);
			ti = now();
			count++;
			if (send_words(fd, 2, SAHARA_DONE, 8))
				return -1;
			break;
		}
		case SAHARA_DONE_RESP:
			if (n >= 12 && le32(pkt + 8) == 1) {
				info("all %d images loaded in %.1fs", count, now() - t0);
				return 0;
			}
			break;	/* more images: the next HELLO follows */
		case SAHARA_CMD_READY:
			/* command mode: ask for image transfer instead */
			if (send_words(fd, 3, SAHARA_SWITCH_MODE, 12, 0))
				return -1;
			break;
		case SAHARA_MEM_DEBUG:
		case SAHARA_MEM_DEBUG64:
			info("Sahara: the modem offers a RAM dump instead of booting (it crashed in SBL)");
			send_words(fd, 2, SAHARA_RESET, 8);
			return -1;
		default:
			hexdump("Sahara: unexpected packet", pkt, n);
			break;
		}
	}
}

/* ---- EFS sync ---------------------------------------------------------- */

static int mem_read(int fd, int wide, uint64_t addr, uint8_t *dst, uint64_t len)
{
	while (len) {
		uint64_t n = len > MEM_CHUNK ? MEM_CHUNK : len;
		int r;

		if (wide)
			r = send_words(fd, 6, SAHARA_MEM_READ64, 0x18,
				       (uint32_t)addr, (uint32_t)(addr >> 32),
				       (uint32_t)n, (uint32_t)(n >> 32));
		else
			r = send_words(fd, 4, SAHARA_MEM_READ, 0x10, (uint32_t)addr, (uint32_t)n);
		if (r || read_exact(fd, dst, n))
			return -1;
		addr += n;
		dst += n;
		len -= n;
	}
	return 0;
}

static void safe_name(char *dst, const uint8_t *src, size_t len, int idx)
{
	size_t j = 0;

	for (size_t i = 0; i < len && src[i]; i++) {
		char c = src[i];

		if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
		    (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-')
			dst[j++] = c;
	}
	if (!j)
		j = sprintf(dst, "region%02d.bin", idx);
	dst[j] = 0;
}

/* The modem hands its file system over: read every region into RAM. */
static int efs_regions(int fd, int wide, uint64_t table_addr, uint64_t table_len, const char *efs_dir)
{
	size_t esz = wide ? 64 : 52;
	uint8_t *table;
	int saved = 0;

	if (table_len > 64 * 64 || table_len < esz) {
		info("EFS: odd region table length %llu", (unsigned long long)table_len);
		return -1;
	}
	table = malloc(table_len);
	if (!table || mem_read(fd, wide, table_addr, table, table_len)) {
		info("EFS: cannot read the region table: %s", strerror(errno));
		free(table);
		return -1;
	}
	mkdir(efs_dir, 0700);
	for (size_t i = 0; i + esz <= table_len; i += esz) {
		const uint8_t *e = table + i;
		uint64_t addr = wide ? le64(e + 8) : le32(e + 4);
		uint64_t len = wide ? le64(e + 16) : le32(e + 8);
		const uint8_t *fname = e + (wide ? 44 : 32);
		char name[32], path[512], tmp[520];
		uint8_t *buf;
		int out;

		safe_name(name, fname, 20, (int)(i / esz));
		if (!len)
			continue;
		if (len > REGION_MAX) {
			info("EFS: region %s is %llu bytes, skipped", name, (unsigned long long)len);
			continue;
		}
		buf = malloc(len);
		if (!buf || mem_read(fd, wide, addr, buf, len)) {
			info("EFS: reading region %s failed: %s", name, strerror(errno));
			free(buf);
			free(table);
			return -1;
		}
		snprintf(path, sizeof(path), "%s/%s", efs_dir, name);
		snprintf(tmp, sizeof(tmp), "%s.tmp", path);
		out = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
		if (out < 0 || write_all(out, buf, len) || close(out) || rename(tmp, path))
			info("EFS: cannot save %s: %s", path, strerror(errno));
		else
			saved++;
		dbg("EFS: region %s, %llu bytes", name, (unsigned long long)len);
		free(buf);
	}
	free(table);
	return saved;
}

/* Serve EFS sync sessions on an open channel until it fails. */
void efs_serve(int fd, const char *efs_dir)
{
	static uint8_t pkt[PKT_MAX];
	int syncs = 0;

	for (;;) {
		ssize_t n = read_pkt(fd, pkt, sizeof(pkt), -1);
		uint32_t cmd;

		if (n < 0) {
			info("EFS: channel closed (%s) after %d sync(s)", strerror(errno), syncs);
			return;
		}
		if (n < 8) {
			hexdump("EFS: short packet", pkt, n);
			continue;
		}
		cmd = le32(pkt);
		switch (cmd) {
		case SAHARA_HELLO:
			if (hello_resp(fd, pkt, n))
				return;
			break;
		case SAHARA_MEM_DEBUG:
		case SAHARA_MEM_DEBUG64: {
			int wide = cmd == SAHARA_MEM_DEBUG64;
			uint64_t a = wide ? le64(pkt + 8) : le32(pkt + 8);
			uint64_t l = wide ? le64(pkt + 16) : le32(pkt + 12);
			int saved = efs_regions(fd, wide, a, l, efs_dir);

			if (saved < 0)
				return;
			syncs++;
			/* first sync, and then only now and then, to the kernel log */
			logmsg(syncs == 1 || syncs % 20 == 0,
			       "EFS sync %d: %d region(s) kept in RAM (%s)", syncs, saved, efs_dir);
			/* closing the session is the host's job */
			if (send_words(fd, 2, SAHARA_RESET, 8))
				return;
			break;
		}
		case SAHARA_RESET_RESP:
			break;
		case SAHARA_READ_DATA:
			if (n < 20 || serve_read(fd, le32(pkt + 8), le32(pkt + 12), le32(pkt + 16)))
				return;
			break;
		case SAHARA_READ_DATA64:
			if (n < 32 || serve_read(fd, (uint32_t)le64(pkt + 8), le64(pkt + 16), le64(pkt + 24)))
				return;
			break;
		case SAHARA_END_OF_IMAGE:
			if (send_words(fd, 2, SAHARA_DONE, 8))
				return;
			break;
		case SAHARA_DONE_RESP:
			break;
		default:
			hexdump("EFS: unexpected packet", pkt, n);
			break;
		}
	}
}
