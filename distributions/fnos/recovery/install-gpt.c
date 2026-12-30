/* SPDX-License-Identifier: GPL-2.0-only */
#include "install.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define MAX_ENTRIES 128
#define ENTRY_SIZE 128
#define LAST_LBA (UFS_BYTES / SECTOR - 1)

struct copy {
	uint8_t header[SECTOR];
	uint8_t entries[MAX_ENTRIES * ENTRY_SIZE];
	uint64_t table, first, last;
	uint32_t count, length;
};

static uint32_t crc32(const uint8_t *data, size_t size)
{
	uint32_t crc = UINT32_MAX;

	while (size--) {
		crc ^= *data++;
		for (unsigned int bit = 0; bit < 8; bit++)
			crc = (crc >> 1) ^ (crc & 1 ? 0xedb88320U : 0);
	}
	return ~crc;
}

static int protective_mbr(const uint8_t *mbr)
{
	unsigned int found = 0;

	if (mbr[510] != 0x55 || mbr[511] != 0xaa)
		return -1;
	for (unsigned int i = 0; i < 4; i++) {
		const uint8_t *part = mbr + 446 + i * 16;

		if (!part[4])
			continue;
		if (part[4] != 0xee || le32(part + 8) != 1 ||
		    le32(part + 12) != LAST_LBA)
			return -1;
		found++;
	}
	return found == 1 ? 0 : -1;
}

static int load_copy(int fd, struct copy *g, uint64_t lba, uint64_t other)
{
	uint8_t checked[SECTOR];
	const uint8_t *header = g->header;
	uint32_t size, sectors;

	if (read_disk(fd, g->header, SECTOR, lba * SECTOR))
		return -1;
	size = le32(header + 12);
	if (memcmp(header, "EFI PART", 8) || le32(header + 8) != 0x10000 ||
	    size < 92 || size > SECTOR || le32(header + 20) ||
	    le64(header + 24) != lba || le64(header + 32) != other ||
	    !memcmp(header + 56, (uint8_t[16]){0}, 16))
		return -1;
	memcpy(checked, header, size);
	memset(checked + 16, 0, 4);
	if (crc32(checked, size) != le32(header + 16))
		return -1;

	g->first = le64(header + 40);
	g->last = le64(header + 48);
	g->table = le64(header + 72);
	g->count = le32(header + 80);
	if (!g->count || g->count > MAX_ENTRIES || le32(header + 84) != ENTRY_SIZE ||
	    g->first > g->last || g->table < 2 || g->table >= LAST_LBA)
		return -1;
	sectors = (g->count * ENTRY_SIZE + SECTOR - 1) / SECTOR;
	if ((lba == 1 && (g->table + sectors > g->first || g->last >= LAST_LBA)) ||
	    (lba != 1 && (g->last >= g->table || g->table + sectors > lba)))
		return -1;
	g->length = sectors * SECTOR;
	if (read_disk(fd, g->entries, g->length, g->table * SECTOR))
		return -1;
	return crc32(g->entries, g->count * ENTRY_SIZE) == le32(header + 88) ? 0 : -1;
}

static int inspect_entries(const struct copy *g, struct layout *result, int first_install)
{
	static const uint8_t empty[16];
	static const uint8_t userdata[] = "u\0s\0e\0r\0d\0a\0t\0a\0\0";

	for (unsigned int i = 0; i < g->count; i++) {
		const uint8_t *entry = g->entries + i * ENTRY_SIZE;
		uint64_t start = le64(entry + 32), end = le64(entry + 40);

		if (!memcmp(entry, empty, sizeof(empty)))
			continue;
		if (!memcmp(entry + 16, empty, sizeof(empty)) ||
		    start < g->first || end < start || end > g->last)
			return -1;
		for (unsigned int j = 0; j < i; j++) {
			const uint8_t *prior = g->entries + j * ENTRY_SIZE;

			if (!memcmp(prior, empty, sizeof(empty)))
				continue;
			if (!memcmp(entry + 16, prior + 16, 16) ||
			    (start <= le64(prior + 40) && end >= le64(prior + 32)))
				return -1;
		}
		if (memcmp(entry + 56, userdata, sizeof(userdata)))
			continue;
		if (i + 1 != SYSTEM_NUMBER || result->number || start != SYSTEM_START)
			return -1;
		result->number = i + 1;
		result->start = start * SECTOR;
		result->bytes = (end - start + 1) * SECTOR;
		if (first_install ? (end != g->last || result->bytes <= SYSTEM_BYTES) :
				    result->bytes != SYSTEM_BYTES)
			return -1;
		memcpy(result->partuuid, entry + 16, 16);
	}
	return result->number ? 0 : -1;
}

static int inspect_layout(int fd, struct layout *result, int first_install)
{
	uint8_t mbr[SECTOR];
	struct copy primary, backup;
	int hash, status = -1;

	memset(result, 0, sizeof(*result));
	if (read_disk(fd, mbr, SECTOR, 0) || protective_mbr(mbr) ||
	    load_copy(fd, &primary, 1, LAST_LBA) || load_copy(fd, &backup, LAST_LBA, 1) ||
	    primary.first != backup.first || primary.last != backup.last ||
	    primary.count != backup.count ||
	    memcmp(primary.header + 56, backup.header + 56, 16) ||
	    memcmp(primary.entries, backup.entries, primary.count * ENTRY_SIZE) ||
	    inspect_entries(&primary, result, first_install))
		return -1;
	hash = new_hash();
	if (hash < 0)
		return -1;
	if (!hash_data(hash, mbr, sizeof(mbr)) &&
	    !hash_data(hash, primary.header, SECTOR) &&
	    !hash_data(hash, primary.entries, primary.length) &&
	    !hash_data(hash, backup.entries, backup.length) &&
	    !hash_data(hash, backup.header, SECTOR))
		status = hash_final(hash, result->digest);
	close(hash);
	return status;
}

int inspect_gpt(int fd, struct layout *result)
{
	return inspect_layout(fd, result, 0);
}

int inspect_first_install_gpt(int fd, struct layout *result)
{
	return inspect_layout(fd, result, 1);
}

void format_uuid(const uint8_t u[16], char result[37])
{
	snprintf(result, 37,
		 "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
		 u[3], u[2], u[1], u[0], u[5], u[4], u[7], u[6],
		 u[8], u[9], u[10], u[11], u[12], u[13], u[14], u[15]);
}
