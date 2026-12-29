/* SPDX-License-Identifier: GPL-2.0-only */
#include "install.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/if_alg.h>
#include <sys/socket.h>
#include <unistd.h>

uint32_t le32(const uint8_t *p)
{
	return (uint32_t)p[0] | (uint32_t)p[1] << 8 |
		(uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

uint64_t le64(const uint8_t *p)
{
	return le32(p) | (uint64_t)le32(p + 4) << 32;
}

int read_disk(int fd, void *buf, size_t size, uint64_t offset)
{
	ssize_t got;

	do {
		got = pread(fd, buf, size, offset);
	} while (got < 0 && errno == EINTR);
	return got == (ssize_t)size ? 0 : -1;
}

int new_hash(void)
{
	const struct sockaddr_alg address = {
		.salg_family = AF_ALG, .salg_type = "hash", .salg_name = "sha256",
	};
	int root = socket(AF_ALG, SOCK_SEQPACKET | SOCK_CLOEXEC, 0), data = -1;

	if (root < 0)
		return -1;
	if (!bind(root, (const struct sockaddr *)&address, sizeof(address)))
		data = accept4(root, NULL, NULL, SOCK_CLOEXEC);
	close(root);
	return data;
}

int hash_data(int fd, const void *buf, size_t size)
{
	const char *p = buf;

	while (size) {
		ssize_t count = send(fd, p, size, MSG_MORE | MSG_NOSIGNAL);

		if (count < 0 && errno == EINTR)
			continue;
		if (count <= 0)
			return -1;
		p += count;
		size -= count;
	}
	return 0;
}

int hash_final(int fd, uint8_t digest[DIGEST_SIZE])
{
	return read(fd, digest, DIGEST_SIZE) == DIGEST_SIZE ? 0 : -1;
}
