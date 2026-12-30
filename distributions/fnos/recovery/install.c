/* SPDX-License-Identifier: GPL-2.0-only */
#include "install.h"
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <inttypes.h>
#include <limits.h>
#include <linux/fs.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <termios.h>
#include <unistd.h>

static int compatible_board(void)
{
	char compatible[256], *item, *next;
	int fd = open("/sys/firmware/devicetree/base/compatible", O_RDONLY | O_CLOEXEC);
	ssize_t length;

	if (fd < 0)
		return 0;
	length = read(fd, compatible, sizeof(compatible));
	close(fd);
	if (length <= 0 || length == sizeof(compatible) || compatible[length - 1])
		return 0;
	/* ABL can substitute its reference board ID in the running DT. The
	 * controller path, LUN and both GPTs must still match independently.
	 */
	for (item = compatible; item < compatible + length; item = next) {
		next = item + strlen(item) + 1;
		if (!strcmp(item, "xiaomi,umi") || !strcmp(item, "qcom,kona-mtp"))
			return 1;
	}
	return 0;
}

static int primary_ufs(const char *sys)
{
	char path[PATH_MAX], device[PATH_MAX], *controller, *scsi;

	snprintf(path, sizeof(path), "%s/device", sys);
	/* The platform device suffix follows the DT node name, which differs
	 * between the official kernel and the Recovery DT.
	 */
	if (!realpath(path, device))
		return 0;
	controller = strstr(device, "/1d84000.");
	if (!controller || !(controller = strchr(controller + 1, '/')) ||
	    strncmp(controller, "/host", 5))
		return 0;
	scsi = strrchr(device, ':');
	return scsi && !strcmp(scsi, ":0");
}

static int block_node(const char *sys, int flags)
{
	char path[PATH_MAX];
	unsigned int major_id, minor_id;
	struct stat info;
	FILE *file;
	int fd;

	snprintf(path, sizeof(path), "%s/dev", sys);
	file = fopen(path, "re");
	if (!file)
		return -1;
	int parsed = fscanf(file, "%u:%u", &major_id, &minor_id);
	fclose(file);
	if (parsed != 2)
		return -1;
	snprintf(path, sizeof(path), "/dev/%s", strrchr(sys, '/') + 1);
	fd = open(path, flags | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0)
		return -1;
	if (fstat(fd, &info) || !S_ISBLK(info.st_mode) ||
	    info.st_rdev != makedev(major_id, minor_id)) {
		close(fd);
		return -1;
	}
	return fd;
}

static int geometry(int fd, uint64_t bytes)
{
	uint64_t capacity;
	int sector;

	return !ioctl(fd, BLKGETSIZE64, &capacity) && capacity == bytes &&
		!ioctl(fd, BLKSSZGET, &sector) && sector == SECTOR;
}

/* Return -2 for a visible LUN whose identity or geometry is invalid. */
static int find_disk(char sys[PATH_MAX])
{
	glob_t blocks;
	int result = -1;

	if (glob("/sys/class/block/*", GLOB_NOSORT, NULL, &blocks))
		return -1;
	for (size_t i = 0; i < blocks.gl_pathc; i++) {
		const char *path = blocks.gl_pathv[i];
		int fd;

		if (!primary_ufs(path))
			continue;
		fd = block_node(path, O_RDONLY);
		if (fd < 0 || !geometry(fd, UFS_BYTES) || result >= 0 ||
		    !realpath(path, sys)) {
			printf("UFS LUN 0 candidate %s failed device or geometry checks\n", path);
			if (fd >= 0)
				close(fd);
			if (result >= 0)
				close(result);
			result = -2;
			break;
		}
		result = fd;
	}
	globfree(&blocks);
	return result;
}

static int attribute(const char *sys, const char *key, uint64_t expected)
{
	char path[PATH_MAX];
	uint64_t value;
	FILE *file;

	if (snprintf(path, sizeof(path), "%s/%s", sys, key) >= (int)sizeof(path))
		return 0;
	file = fopen(path, "re");
	if (!file)
		return 0;
	int parsed = fscanf(file, "%" SCNu64, &value);
	fclose(file);
	return parsed == 1 && value == expected;
}

static int partition(const char *disk, const struct layout *layout, int flags)
{
	char pattern[PATH_MAX], child[PATH_MAX];
	glob_t parts;
	int fd = -1;

	if (snprintf(pattern, sizeof(pattern), "%s/*/partition", disk) >= (int)sizeof(pattern) ||
	    glob(pattern, GLOB_NOSORT, NULL, &parts))
		return -1;
	for (size_t i = 0; i < parts.gl_pathc; i++) {
		if (strlen(parts.gl_pathv[i]) >= sizeof(child))
			continue;
		strcpy(child, parts.gl_pathv[i]);
		*strrchr(child, '/') = '\0';
		if (!attribute(child, "partition", layout->number))
			continue;
		if (attribute(child, "start", layout->start / 512) &&
		    attribute(child, "size", layout->bytes / 512))
			fd = block_node(child, flags);
		break;
	}
	globfree(&parts);
	if (fd >= 0 && !geometry(fd, layout->bytes)) {
		close(fd);
		fd = -1;
	}
	return fd;
}

static int hex_digest(const char *text, uint8_t digest[DIGEST_SIZE])
{
	const char *hex = "0123456789abcdef";

	if (strlen(text) != 2 * DIGEST_SIZE)
		return -1;
	for (size_t i = 0; i < DIGEST_SIZE; i++) {
		const char *hi = strchr(hex, text[2 * i]), *lo = strchr(hex, text[2 * i + 1]);

		if (!hi || !lo)
			return -1;
		digest[i] = (hi - hex) * 16 + (lo - hex);
	}
	return 0;
}

static int command(char *line, size_t capacity)
{
	for (size_t i = 0; i < capacity - 1; i++) {
		if (read_link_data(STDIN_FILENO, &line[i], 1))
			return -1;
		if (line[i] == '\n') {
			line[i] = '\0';
			return 0;
		}
		if (line[i] < ' ' || line[i] > '~')
			return -1;
	}
	return -1;
}

static void report_layout(const char *protocol, const struct layout *layout)
{
	char uuid[37];

	format_uuid(layout->partuuid, uuid);
	printf("%s %s %" PRIu64 " ", protocol, uuid, layout->bytes);
	for (size_t i = 0; i < DIGEST_SIZE; i++)
		printf("%02x", layout->digest[i]);
	putchar('\n');
}

static int session(void)
{
	char sys[PATH_MAX], uuid[37], request[160], id[37], hex[65], extra;
	uint8_t digest[DIGEST_SIZE];
	struct layout layout;
	uint64_t size;
	int system, result = -1;
	int disk;

	if (!compatible_board()) {
		puts("ERROR unexpected Recovery device-tree compatible");
		return -1;
	}
	/* USB ACM can come up before the kernel finishes scanning UFS. */
	for (int seconds = 0; ; seconds++) {
		disk = find_disk(sys);
		if (disk != -1 || seconds == 25)
			break;
		sleep(1);
	}
	if (disk < 0) {
		puts("ERROR expected the 256 GB Umi internal UFS LUN 0");
		return -1;
	}
	if (inspect_gpt(disk, &layout)) {
		if (!inspect_first_install_gpt(disk, &layout) &&
		    (system = partition(sys, &layout, O_RDONLY)) >= 0) {
			close(system);
			report_layout("UMI_FIRST_INSTALL/1", &layout);
			result = 0;
			goto close_disk;
		}
		puts("ERROR invalid or unsupported GPT and userdata geometry");
		goto close_disk;
	}
	system = partition(sys, &layout, O_RDONLY);
	if (system < 0) {
		puts("ERROR invalid or unsupported GPT and userdata geometry");
		goto close_disk;
	}
	close(system);
	format_uuid(layout.partuuid, uuid);
	report_layout("UMI_INSTALL/1", &layout);
	if (command(request, sizeof(request)))
		goto close_disk;
	if (!strcmp(request, "QUIT")) {
		result = 0;
		goto close_disk;
	}
	if (sscanf(request, "INSTALL %36s %" SCNu64 " %64s %c", id, &size, hex, &extra) != 3 ||
	    strcmp(id, uuid) || size < IMAGE_MIN || size > layout.bytes ||
	    size % SECTOR || hex_digest(hex, digest)) {
		puts("ERROR invalid install request");
		goto close_disk;
	}
	system = partition(sys, &layout, O_RDWR | O_EXCL | O_DIRECT);
	if (system < 0) {
		puts("ERROR cannot exclusively open userdata");
		goto close_disk;
	}
	if (!receive_image(STDIN_FILENO, disk, system, &layout, size, digest)) {
		puts("DONE");
		result = 0;
	} else {
		puts("ERROR install failed");
	}
	close(system);
close_disk:
	close(disk);
	return result;
}

int main(void)
{
	struct termios original, raw;
	int result;

	if (geteuid() || tcgetattr(STDIN_FILENO, &original))
		return EXIT_FAILURE;
	raw = original;
	cfmakeraw(&raw);
	if (tcsetattr(STDIN_FILENO, TCSAFLUSH, &raw))
		return EXIT_FAILURE;
	setvbuf(stdout, NULL, _IOLBF, 0);
	result = session();
	tcdrain(STDOUT_FILENO);
	tcsetattr(STDIN_FILENO, TCSAFLUSH, &original);
	return result ? EXIT_FAILURE : EXIT_SUCCESS;
}
