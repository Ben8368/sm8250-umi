// SPDX-License-Identifier: GPL-2.0-only
/* Scripted MHI transfers. Every real file is relative to the test sandbox. */
/* Exercise the real private handlers without running the device entry point. */
#define main mi10_mdm_main
#include "../mi10-mdm.c"
#undef main

#include "fixture.h"

#define CHANNEL 1234
struct packet { const void *data; size_t len; };
#define WORDS(...) { (const uint32_t[]){ __VA_ARGS__ }, sizeof((uint32_t[]){ __VA_ARGS__ }) }
#define BYTES(s) { s, sizeof(s) - 1 }

static const struct packet *input;
static size_t pending, produced;
static uint8_t output[256];
static int interrupt_poll, interrupt_read, interrupt_write, split_write, fail_write, timeout;
static int first_reads;

int __real_poll(struct pollfd *, nfds_t, int);
ssize_t __real_read(int, void *, size_t);
ssize_t __real_write(int, const void *, size_t);

int __wrap_poll(struct pollfd *p, nfds_t count, int ms)
{
	if (count != 1 || p->fd != CHANNEL)
		return __real_poll(p, count, ms);
	if (interrupt_poll) {
		interrupt_poll = 0;
		errno = EINTR;
		return -1;
	}
	if (timeout && !pending) {
		CHECK(ms == 60000);
		timeout = 0;
		return 0;
	}
	p->revents = POLLIN;
	return 1;
}

ssize_t __wrap_read(int fd, void *buf, size_t len)
{
	if (fd != CHANNEL)
		return __real_read(fd, buf, len);
	if (interrupt_read) {
		interrupt_read = 0;
		errno = EINTR;
		return -1;
	}
	if (!pending)
		return 0;
	CHECK(input->len <= len);
	memcpy(buf, input->data, input->len);
	len = input->len;
	input++;
	pending--;
	return len;
}

static int fail_region_write;

ssize_t __wrap_write(int fd, const void *buf, size_t len)
{
	if (fd != CHANNEL) {
		const char first_read[] = "image 42: first read";

		if (fd == STDERR_FILENO && len >= sizeof(first_read) - 1 &&
		    !memcmp(buf, first_read, sizeof(first_read) - 1))
			first_reads++;
		if (fail_region_write && fd > STDERR_FILENO) {
			if (fail_region_write++ == 1)
				return __real_write(fd, buf, 1);
			errno = ENOSPC;
			return -1;
		}
		return __real_write(fd, buf, len);
	}
	if (interrupt_write || fail_write) {
		errno = interrupt_write ? EINTR : EIO;
		interrupt_write = 0;
		return -1;
	}
	if (split_write && len > 2)
		len = 2;
	CHECK(len <= sizeof(output) - produced);
	memcpy(output + produced, buf, len);
	produced += len;
	return len;
}

static void script(const struct packet *packets, size_t count)
{
	input = packets;
	pending = count;
	produced = 0;
	interrupt_poll = interrupt_read = interrupt_write = split_write = fail_write = timeout = 0;
}

#define SCRIPT(p) script(p, sizeof(p) / sizeof((p)[0]))

static int fd_count(void)
{
	DIR *dir = opendir("/proc/self/fd");
	int n = 0;

	CHECK(dir);
	while (readdir(dir))
		n++;
	CHECK(closedir(dir) == 0);
	return n;
}

static void image_handshake_and_restart(void)
{
	const struct packet packets[] = {
		WORDS(1, 48, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0),
		WORDS(3, 20, 42, 2, 4), WORDS(4, 16, 42, 0), WORDS(6, 12, 1),
	};
	const uint32_t hello[] = { 2, 48, 2, 1, 0, 0, 0, 0, 0, 0, 0, 0 };
	const uint32_t done[] = { 5, 8 };
	int before = fd_count();

	for (int session = 0; session < 2; session++) {
		SCRIPT(packets);
		interrupt_poll = interrupt_read = interrupt_write = split_write = 1;
		/* Model the per-image counter reset in load_images(), without opening MHI. */
		images[0].sent = 0;
		CHECK(sahara_images(CHANNEL) == 0 && !pending);
		CHECK(produced == sizeof(hello) + 4 + sizeof(done));
		CHECK(!memcmp(output, hello, sizeof(hello)));
		CHECK(!memcmp(output + sizeof(hello), "cd\0\0", 4));
		CHECK(!memcmp(output + sizeof(hello) + 4, done, sizeof(done)));
		CHECK(first_reads == session + 1);
		CHECK(fd_count() == before + 1 && images[0].sent == 4);
		int flags = fcntl(images[0].fd, F_GETFL);
		CHECK(flags >= 0 && (flags & O_ACCMODE) == O_RDONLY);
	}
}

static void image_invalid_requests_and_io(void)
{
	const struct packet short_read[] = { WORDS(3, 20, 42) };
	const struct packet unmapped[] = { WORDS(3, 20, 43, 0, 4) };
	const struct packet unsupported[] = { WORDS(99, 8), WORDS(6, 12, 1) };
	const struct packet write_error[] = { WORDS(3, 20, 42, 0, 1) };

	SCRIPT(short_read);
	CHECK(sahara_images(CHANNEL) == -1 && !produced);
	SCRIPT(unmapped);
	CHECK(sahara_images(CHANNEL) == -1 && !produced);
	SCRIPT(unsupported);
	CHECK(sahara_images(CHANNEL) == 0 && !pending && !produced);
	SCRIPT(write_error);
	fail_write = 1;
	CHECK(sahara_images(CHANNEL) == -1 && !produced);
	script(NULL, 0);
	timeout = 1;
	CHECK(sahara_images(CHANNEL) == -1 && !timeout && !produced);
}

static void serve_efs(const char *directory)
{
	efs_dir = directory;
	efs_serve(CHANNEL);
}

static void efs_region_integrity(void)
{
	/* Wire table layout is 52 bytes with filename at byte 32. */
	const uint8_t table[52] = {
		[4] = 0x20, [8] = 4, [32] = 'r', [33] = '/', [34] = 'a', [35] = 'm',
	};
	const struct packet packets[] = {
		WORDS(9, 16, 0x10, sizeof(table)), { table, sizeof(table) },
		BYTES("ab"), BYTES("cd"),
	};
	const uint32_t expected[] = { 10, 16, 0x10, 52, 10, 16, 0x20, 4, 7, 8 };
	char bytes[5];
	int before = fd_count();

	SCRIPT(packets);
	interrupt_read = 1;
	serve_efs("efs-fixture");
	CHECK(!pending && produced == sizeof(expected));
	CHECK(fd_count() == before);
	CHECK(!memcmp(output, expected, sizeof(expected)));
	int fd = open("efs-fixture/ram", O_RDONLY);
	CHECK(fd >= 0 && read(fd, bytes, sizeof(bytes)) == 4 && !memcmp(bytes, "abcd", 4));
	CHECK(close(fd) == 0 && access("efs-fixture/ram.tmp", F_OK) == -1);
}

static void efs_persistence_failure(void)
{
	const uint8_t original[] = "old", replacement[] = "updated";
	uint8_t bytes[sizeof(original)];
	int before = fd_count();

	CHECK(save_region("region", original, sizeof(original)) == 0);
	fail_region_write = 1;
	CHECK(save_region("region", replacement, sizeof(replacement)) == -1 && errno == ENOSPC);
	fail_region_write = 0;
	CHECK(fd_count() == before && access("region.tmp", F_OK) == -1 && errno == ENOENT);
	int fd = open("region", O_RDONLY);
	CHECK(fd >= 0 && read(fd, bytes, sizeof(bytes)) == sizeof(bytes));
	CHECK(!memcmp(bytes, original, sizeof(bytes)) && close(fd) == 0);
	CHECK(mkdir("occupied", 0700) == 0);
	CHECK(save_region("occupied", replacement, sizeof(replacement)) == -1 && errno == EISDIR);
	CHECK(fd_count() == before && access("occupied.tmp", F_OK) == -1 && errno == ENOENT);
	CHECK(save_region("region", replacement, sizeof(replacement)) == 0);
}

static void efs_wide_region_limits(void)
{
	const uint8_t table[128] = {
		[8] = 0x20, [12] = 1, [16] = 2, [44] = 'w',
		[64 + 16] = 1, [64 + 19] = 4, [64 + 44] = 'x',
	};
	const struct packet packets[] = {
		WORDS(16, 24, 0x10, 1, sizeof(table), 0), { table, sizeof(table) }, BYTES("ok"),
	};
	const uint32_t expected[] = { 17, 24, 0x10, 1, 128, 0, 17, 24, 0x20, 1, 2, 0, 7, 8 };
	char bytes[3];

	SCRIPT(packets);
	serve_efs("wide-efs");
	CHECK(!pending && produced == sizeof(expected) && !memcmp(output, expected, sizeof(expected)));
	CHECK(access("wide-efs/x", F_OK) == -1);
	int fd = open("wide-efs/w", O_RDONLY);
	CHECK(fd >= 0 && read(fd, bytes, sizeof(bytes)) == 2 && !memcmp(bytes, "ok", 2));
	CHECK(close(fd) == 0);
}

static void efs_failed_transfers(void)
{
	const uint8_t table[52] = { [4] = 0x20, [8] = 4, [32] = 'x' };
	const struct packet bad_size[] = { WORDS(9, 16, 0x10, 51) };
	const struct packet short_table[] = { WORDS(9, 16, 0x10, 52), BYTES("ab") };
	const struct packet short_region[] = {
		WORDS(9, 16, 0x10, 52), { table, sizeof(table) }, BYTES("ab"),
	};
	const struct packet complete[] = {
		WORDS(9, 16, 0x10, 52), { table, sizeof(table) }, BYTES("abcd"),
	};

	int before = fd_count();

	SCRIPT(bad_size);
	serve_efs("incomplete-efs");
	CHECK(!produced && access("incomplete-efs", F_OK) == -1);
	SCRIPT(short_table);
	serve_efs("incomplete-efs");
	CHECK(produced == 16 && access("incomplete-efs", F_OK) == -1);
	SCRIPT(short_region);
	serve_efs("incomplete-efs");
	CHECK(produced == 32 && access("incomplete-efs/x", F_OK) == -1);
	/* An ordinary file where the output directory belongs prevents saving. */
	SCRIPT(complete);
	serve_efs("image-fixture");
	CHECK(!pending && produced == 40 && access("image-fixture/x", F_OK) == -1);
	CHECK(fd_count() == before);
}

int main(void)
{
	int fd = open("image-fixture", O_WRONLY | O_CREAT | O_EXCL, 0600);
	CHECK(fd >= 0 && write(fd, "abcd", 4) == 4 && close(fd) == 0);
	FILE *map = fopen("image-map", "w");
	CHECK(map && fputs("42 image-fixture\n", map) >= 0 && fclose(map) == 0);
	CHECK(load_map("image-map") == 0);
	RUN(image_handshake_and_restart);
	RUN(image_invalid_requests_and_io);
	RUN(efs_region_integrity);
	RUN(efs_persistence_failure);
	RUN(efs_wide_region_limits);
	RUN(efs_failed_transfers);
	CHECK(close(images[0].fd) == 0);
	return 0;
}
