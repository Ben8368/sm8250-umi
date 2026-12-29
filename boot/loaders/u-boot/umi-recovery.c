// SPDX-License-Identifier: GPL-2.0-only
/* Read a pinned Recovery payload from the independent recovery GPT partition. */
#include <blk.h>
#include <command.h>
#include <env.h>
#include <mapmem.h>
#include <part.h>
#include <linux/sizes.h>
#include <u-boot/sha256.h>

struct recovery_blob {
	u32 offset;
	u32 size;
	u8 sha256[SHA256_SUM_LEN];
};

static const struct recovery_blob blobs[] = {
#include "umi-recovery-data.h"
};

static int recovery_partition(struct blk_desc *desc)
{
	static const char label[] = "recovery";
	gpt_entry entry;
	int i, ret, found = 0;
	size_t j;

	for (i = 1; i <= GPT_ENTRY_NUMBERS; i++) {
		ret = part_get_gpt_pte(desc, i, &entry);
		if (ret == -EPERM)
			continue;
		if (ret)
			return -1;
		for (j = 0; j < sizeof(label); j++)
			if (le16_to_cpu(entry.partition_name[j]) != label[j])
				break;
		if (j != sizeof(label))
			continue;
		if (found)
			return -1;
		found = i;
	}
	return found;
}

static int do_umi_recovery(struct cmd_tbl *cmdtp, int flag, int argc,
			   char *const argv[])
{
	static const char *const addresses[] = {"kernel_addr_r", "ramdisk_addr_r", "fdt_addr_r"};
	static const u32 limits[] = {SZ_128M, SZ_128M, SZ_2M};
	struct blk_desc *desc;
	struct disk_partition info;
	ulong addr[3], length[3];
	u8 digest[SHA256_SUM_LEN];
	int part, i, j;

	if (argc != 1 || ARRAY_SIZE(blobs) != ARRAY_SIZE(addresses))
		return CMD_RET_USAGE;
	if (blk_get_device_by_str("scsi", "0", &desc) < 0 ||
	    (desc->blksz != 512 && desc->blksz != 4096)) {
		puts("Umi Recovery: unsupported or unavailable system LUN\n");
		return CMD_RET_FAILURE;
	}
	part = recovery_partition(desc);
	if (part <= 0 || part_get_info(desc, part, &info)) {
		puts("Umi Recovery: could not resolve a unique recovery GPT partition\n");
		return CMD_RET_FAILURE;
	}
	for (i = 0; i < ARRAY_SIZE(blobs); i++) {
		const struct recovery_blob *b = &blobs[i];
		lbaint_t start = b->offset / desc->blksz;
		lbaint_t count = DIV_ROUND_UP(b->size, desc->blksz);

		addr[i] = env_get_hex(addresses[i], 0);
		length[i] = count * desc->blksz;
		if (!b->size || b->size > limits[i] || b->offset % 4096 ||
		    start > info.size || count > info.size - start ||
		    !addr[i] || addr[i] % 4096 || addr[i] > ~0UL - length[i]) {
			printf("Umi Recovery: payload %d outside disk or RAM bounds\n", i);
			return CMD_RET_FAILURE;
		}
		for (j = 0; j < i; j++)
			if (addr[i] < addr[j] + length[j] && addr[j] < addr[i] + length[i]) {
				printf("Umi Recovery: RAM buffers %d and %d overlap\n", j, i);
				return CMD_RET_FAILURE;
			}
	}
	for (i = 0; i < ARRAY_SIZE(blobs); i++) {
		const struct recovery_blob *b = &blobs[i];
		lbaint_t start = info.start + b->offset / desc->blksz;
		lbaint_t count = length[i] / desc->blksz;
		void *buffer = map_sysmem(addr[i], length[i]);
		bool valid;

		if (blk_dread(desc, start, count, buffer) != count) {
			unmap_sysmem(buffer);
			printf("Umi Recovery: payload %d read failed\n", i);
			return CMD_RET_FAILURE;
		}
		sha256_csum_wd(buffer, b->size, digest, CHUNKSZ_SHA256);
		valid = !memcmp(digest, b->sha256, sizeof(digest));
		unmap_sysmem(buffer);
		if (!valid) {
			printf("Umi Recovery: payload %d digest mismatch\n", i);
			return CMD_RET_FAILURE;
		}
	}
	if (env_set_hex("umi_recovery_image_size", blobs[0].size) ||
	    env_set_hex("umi_recovery_initrd_size", blobs[1].size))
		return CMD_RET_FAILURE;
	printf("Umi Recovery: verified three payloads from scsi 0:%x\n", part);
	return CMD_RET_SUCCESS;
}

U_BOOT_CMD(umi_recovery, 1, 0, do_umi_recovery,
	   "read and verify the independent Recovery payload", "");
