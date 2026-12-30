/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef UMI_RECOVERY_INSTALL_H
#define UMI_RECOVERY_INSTALL_H

#include <stdint.h>
#include <stddef.h>

#define SECTOR 4096U
#define CHUNK (1024U * 1024)
#define SYSTEM_START 2883584U
#define SYSTEM_BYTES (64ULL << 30)
#define UFS_BYTES (62201856ULL * SECTOR)
#define SYSTEM_NUMBER 34U
#define DIGEST_SIZE 32
#define SUPER_PRIMARY (64U << 10)
#define SUPER_BACKUP (64U << 20)
#define IMAGE_MIN (128U << 20)

struct layout {
	unsigned int number;
	uint8_t partuuid[16];
	uint64_t start, bytes;
	uint8_t digest[DIGEST_SIZE];
};

uint32_t le32(const uint8_t *p);
uint64_t le64(const uint8_t *p);
int read_disk(int fd, void *buf, size_t size, uint64_t offset);
int new_hash(void);
int hash_data(int fd, const void *buf, size_t size);
int hash_final(int fd, uint8_t digest[DIGEST_SIZE]);
int read_link_data(int fd, void *data, size_t size);
int inspect_gpt(int fd, struct layout *result);
int inspect_first_install_gpt(int fd, struct layout *result);
void format_uuid(const uint8_t uuid[16], char out[37]);
int receive_image(int input, int disk, int target, const struct layout *layout,
		  uint64_t bytes, const uint8_t digest[DIGEST_SIZE]);

#endif
