/* SPDX-License-Identifier: GPL-2.0-only */
#include "install.h"
#include <errno.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static const uint64_t supers[] = {SUPER_PRIMARY, SUPER_BACKUP};

int read_link_data(int fd, void *data, size_t size)
{
	struct pollfd input = {.fd = fd, .events = POLLIN};
	uint8_t *p = data;

	while (size) {
		ssize_t count;
		int ready = poll(&input, 1, 30000);

		if (ready < 0 && errno == EINTR)
			continue;
		if (ready <= 0 || !(input.revents & POLLIN))
			return -1;
		count = read(fd, p, size);
		if (count < 0 && errno == EINTR)
			continue;
		if (count <= 0)
			return -1;
		p += count;
		size -= count;
	}
	return 0;
}

static int write_disk(int fd, const void *buf, size_t size, uint64_t offset)
{
	ssize_t count;

	do {
		count = pwrite(fd, buf, size, offset);
	} while (count < 0 && errno == EINTR);
	return count == (ssize_t)size ? 0 : -1;
}

static int valid_super(const uint8_t *super, uint64_t offset, uint64_t bytes)
{
	return !memcmp(super + 0x40, "_BHRfS_M", 8) && le64(super + 0x30) == offset &&
		le64(super + 0x70) == bytes && le64(super + 0x88) == 1 &&
		le32(super + 0x90) == SECTOR;
}

static int same_layout(int fd, const struct layout *expected)
{
	struct layout after;

	return !inspect_gpt(fd, &after) &&
		!memcmp(after.digest, expected->digest, DIGEST_SIZE);
}

static int hide_supers(int fd, uint8_t *buffer)
{
	int failed = 0;

	memset(buffer, 0, SECTOR);
	for (size_t i = 0; i < 2; i++)
		if (write_disk(fd, buffer, SECTOR, supers[i]))
			failed = 1;
	if (fdatasync(fd))
		failed = 1;
	return failed ? -1 : 0;
}

static int stage(int input, int target, uint8_t *data,
		 const uint8_t *const saved[2], uint64_t bytes)
{
	for (uint64_t offset = 0; offset < bytes; offset += CHUNK) {
		size_t size = bytes - offset < CHUNK ? bytes - offset : CHUNK;
		uint8_t kind;

		if (read_link_data(input, &kind, 1))
			return -1;
		if (kind == 0)
			memset(data, 0, size);
		else if (kind != 1 || read_link_data(input, data, size))
			return -1;
		for (size_t i = 0; i < 2; i++) {
			if (supers[i] < offset || supers[i] >= offset + size)
				continue;
			if (memcmp(data + supers[i] - offset, saved[i], SECTOR))
				return -1;
			memset(data + supers[i] - offset, 0, SECTOR);
		}
		if (write_disk(target, data, size, offset))
			return -1;
	}
	return fdatasync(target);
}

static int readback(int target, uint8_t *data, const uint8_t *const saved[2],
		    uint64_t bytes, const uint8_t expected[DIGEST_SIZE])
{
	uint8_t digest[DIGEST_SIZE];
	static const uint8_t zeros[SECTOR];
	int hash = new_hash(), result = -1;

	if (hash < 0)
		return -1;
	for (uint64_t offset = 0; offset < bytes; offset += CHUNK) {
		size_t size = bytes - offset < CHUNK ? bytes - offset : CHUNK;

		if (read_disk(target, data, size, offset))
			goto end;
		for (size_t i = 0; i < 2; i++) {
			uint8_t *position;

			if (supers[i] < offset || supers[i] >= offset + size)
				continue;
			position = data + supers[i] - offset;
			if (memcmp(position, zeros, SECTOR))
				goto end;
			memcpy(position, saved[i], SECTOR);
		}
		if (hash_data(hash, data, size))
			goto end;
	}
	if (!hash_final(hash, digest) && !memcmp(digest, expected, DIGEST_SIZE))
		result = 0;
end:
	close(hash);
	return result;
}

int receive_image(int input, int disk, int target, const struct layout *layout,
		  uint64_t bytes, const uint8_t digest[DIGEST_SIZE])
{
	uint8_t *buffer, end[4];
	const uint8_t *saved[2];
	int result = -1;

	if (bytes < IMAGE_MIN || bytes > layout->bytes || bytes % SECTOR ||
	    posix_memalign((void **)&buffer, SECTOR, CHUNK + 2 * SECTOR))
		return -1;
	saved[0] = buffer + CHUNK;
	saved[1] = buffer + CHUNK + SECTOR;
	puts("HEADERS");
	if (read_link_data(input, buffer + CHUNK, 2 * SECTOR) ||
	    !valid_super(saved[0], supers[0], bytes) ||
	    !valid_super(saved[1], supers[1], bytes) ||
	    memcmp(saved[0] + 0x20, saved[1] + 0x20, 16) ||
	    !same_layout(disk, layout))
		goto end;

	if (hide_supers(target, buffer))
		goto incomplete;
	puts("READY");
	if (stage(input, target, buffer, saved, bytes) ||
	    read_link_data(input, end, sizeof(end)) || memcmp(end, "END!", sizeof(end)))
		goto incomplete;
	puts("VERIFY");
	if (readback(target, buffer, saved, bytes, digest) || !same_layout(disk, layout))
		goto incomplete;
	/* Either new copy can only become visible after all body bytes are durable. */
	for (size_t i = 2; i-- > 0;) {
		if (write_disk(target, saved[i], SECTOR, supers[i]) || fdatasync(target) ||
		    read_disk(target, buffer, SECTOR, supers[i]) ||
		    memcmp(buffer, saved[i], SECTOR))
			goto incomplete;
	}
	if (!same_layout(disk, layout))
		goto incomplete;
	result = 0;
	goto end;
incomplete:
	if (hide_supers(target, buffer))
		puts("ERROR unable to invalidate system superblocks; keep Recovery active");
	else
		puts("ERROR incomplete system; retry the full install from Recovery");
end:
	free(buffer);
	return result;
}
