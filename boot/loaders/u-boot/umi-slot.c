// SPDX-License-Identifier: GPL-2.0+
/* Read a fixed-size, data-only slot record. Never import an environment. */
#include <command.h>
#include <env.h>
#include <fs.h>
#include <btrfs.h>
#include <hexdump.h>
#include <mapmem.h>
#include <part.h>
#include <asm/unaligned.h>
#include <linux/libfdt.h>
#include <linux/sizes.h>
#include <u-boot/sha256.h>
#ifdef UMI_TRIAL
#include <cpu_func.h>
#include <asm/global_data.h>

DECLARE_GLOBAL_DATA_PTR;

/* A lost warm-reset request must select current. Never write a UFS block. */
static int take_request(u8 *wanted)
{
	const char *path = "/reserved-memory/umi-trial@b03fe000";
	const fdt32_t *reg;
	const ulong addr = 0xb03fe000;
	int node, len;
	u8 *page;

	node = fdt_path_offset(gd->fdt_blob, path);
	if (node < 0 || fdt_node_check_compatible(gd->fdt_blob, node, "xiaomi,umi-trial"))
		return -1;
	reg = fdt_getprop(gd->fdt_blob, node, "reg", &len);
	if (!reg || len != 16 || reg[0] || fdt32_to_cpu(reg[1]) != addr ||
	    reg[2] || fdt32_to_cpu(reg[3]) != SZ_4K)
		return -1;
	page = map_sysmem(addr, SZ_4K);
	if (memcmp(page, "UMITRY01", 8)) {
		unmap_sysmem(page);
		return -1;
	}
	memcpy(wanted, page + 8, SHA256_SUM_LEN);
	memset(page, 0, 8 + SHA256_SUM_LEN);
	flush_dcache_range(addr, addr + SZ_4K);
	unmap_sysmem(page);
	return 0;
}
#endif

#ifdef CONFIG_SANDBOX
#define UMI_IFACE "host"
#else
#define UMI_IFACE "scsi"
#endif

/* magic + lowercase Btrfs UUID + three (big-endian size, SHA-256) pairs */
#define BODY_LEN (8 + 36 + 3 * (4 + SHA256_SUM_LEN))

/* A first-match lookup could silently select a different root for both slots. */
static int userdata_partition(struct blk_desc *desc)
{
	static const char label[] = "userdata";
	gpt_entry entry;
	int i, ret, found = 0;
	size_t j;

	for (i = 1; i <= GPT_ENTRY_NUMBERS; i++) {
		ret = part_get_gpt_pte(desc, i, &entry);
		/* The pinned GPT driver returns -EPERM for unused entries. */
		if (ret == -EPERM)
			continue;
		if (ret)
			return -1;
		for (j = 0; j < sizeof(label); j++)
			if (le16_to_cpu(entry.partition_name[j]) != label[j])
				break;
		if (j != sizeof(label))
			continue;
		if (found) {
			puts("Umi: ambiguous userdata partition\n");
			return -1;
		}
		found = i;
	}
	return found;
}

static int read_slot(const char *name, u8 *data, char *uuid, char *dev)
{
	struct blk_desc *desc;
	char path[48];
	loff_t size, got;
	int part, ret = -1;

	if (blk_get_device_by_str(UMI_IFACE, "0", &desc) < 0)
		return -1;
	part = userdata_partition(desc);
	if (part <= 0)
		return -1;
	snprintf(dev, 16, "0:%x", part);
	snprintf(path, sizeof(path), "/.umi-boot/%s.bin", name);
	if (fs_set_blk_dev(UMI_IFACE, dev, FS_TYPE_BTRFS))
		return -1;
	if (!btrfs_uuid(uuid) && !btrfs_size(path, &size) &&
	    size == BODY_LEN + SHA256_SUM_LEN &&
	    !btrfs_read(path, data, 0, size, &got) && got == size)
		ret = 0;
	fs_close();
	return ret;
}

static int slot_args_allowed(char *args)
{
	static const char *const keys[] = {"loglevel=", "consoleblank=", "rootdelay="};
	static const size_t max_digits[] = {1, 5, 2};
	unsigned int seen = 0;
	char *token;

	while ((token = strsep(&args, " "))) {
		const char *value;
		size_t i, digits;

		for (i = 0; i < ARRAY_SIZE(keys); i++)
			if (!strncmp(token, keys[i], strlen(keys[i])))
				break;
		if (i == ARRAY_SIZE(keys) || (seen & BIT(i)))
			return -1;
		value = token + strlen(keys[i]);
		digits = strlen(value);
		if (!digits || digits > max_digits[i] || strspn(value, "0123456789") != digits ||
		    (i == 0 && value[0] > '8'))
			return -1;
		seen |= BIT(i);
	}
	return 0;
}

/* The boot policy invokes this only after checking the selected DTB's hash. */
static int load_slot_args(void)
{
	ulong address = env_get_hex("umi_dtb_addr", 0);
	ulong size = env_get_hex("umi_dtb_size", 0);
	char validated[64];
	const char *args;
	const void *fdt;
	int node, len, ret = CMD_RET_FAILURE;

	if (env_set("umi_slot_args", NULL) || !address || size < sizeof(struct fdt_header))
		return CMD_RET_FAILURE;
	fdt = map_sysmem(address, size);
	if (fdt_check_header(fdt) || fdt_totalsize(fdt) > size)
		goto done;
	node = fdt_path_offset(fdt, "/chosen");
	if (node == -FDT_ERR_NOTFOUND) {
		ret = CMD_RET_SUCCESS;
		goto done;
	}
	if (node < 0)
		goto done;
	args = fdt_getprop(fdt, node, "xiaomi,umi-bootargs", &len);
	if (!args && len == -FDT_ERR_NOTFOUND) {
		ret = CMD_RET_SUCCESS;
		goto done;
	}
	if (!args || len < 2 || len > (int)sizeof(validated) ||
	    memchr(args, '\0', len) != args + len - 1)
		goto done;
	memcpy(validated, args, len);
	if (!slot_args_allowed(validated) && !env_set("umi_slot_args", args))
		ret = CMD_RET_SUCCESS;
done:
	unmap_sysmem(fdt);
	if (ret)
		puts("Umi: invalid slot boot arguments\n");
	return ret;
}

static int do_umi_slot(struct cmd_tbl *cmdtp, int flag, int argc,
		       char *const argv[])
{
	static const char *const names[] = {"image", "initrd", "dtb"};
	static const u32 limits[] = {SZ_128M, SZ_128M, SZ_2M};
	u8 data[BODY_LEN + SHA256_SUM_LEN], digest[SHA256_SUM_LEN];
	char dev[16], uuid[37] = {}, slot[80] = "kernels/", key[24], hex[65];
	u32 sizes[3];
	int i;

	bool trial = false;
	if (argc == 2 && !strcmp(argv[1], "args"))
		return load_slot_args();
#ifdef UMI_TRIAL
	u8 wanted[SHA256_SUM_LEN];

	trial = argc == 2 && !strcmp(argv[1], "trial");
	if (trial && take_request(wanted))
		return CMD_RET_FAILURE;
#endif
	if (argc != 2 || (!trial && strcmp(argv[1], "current") && strcmp(argv[1], "previous")))
		return CMD_RET_USAGE;
	if (env_set("umi_slot", NULL) || read_slot(argv[1], data, uuid, dev)) {
		printf("Umi: cannot read %s on userdata\n", argv[1]);
		return CMD_RET_FAILURE;
	}
	sha256_csum_wd(data, BODY_LEN, digest, CHUNKSZ_SHA256);
#ifdef UMI_TRIAL
	if (trial && memcmp(wanted, digest, sizeof(wanted)))
		return CMD_RET_FAILURE;
#endif
	if (memcmp(data, "UMISLOT1", 8) || strlen(uuid) != 36 ||
	    memcmp(data + 8, uuid, 36) ||
	    memcmp(data + BODY_LEN, digest, SHA256_SUM_LEN)) {
		puts("Umi: invalid slot or root UUID\n");
		return CMD_RET_FAILURE;
	}
	for (i = 0; i < 3; i++) {
		sizes[i] = get_unaligned_be32(data + 44 + 36 * i);
		if (!sizes[i] || sizes[i] > limits[i])
			return CMD_RET_FAILURE;
	}

	*bin2hex(slot + 8, digest, SHA256_SUM_LEN) = '\0';
#ifdef UMI_TRIAL
	if (env_set("umi_digest", slot + 8))
		return CMD_RET_FAILURE;
#endif
	for (i = 0; i < 3; i++) {
		snprintf(key, sizeof(key), "umi_%s_size", names[i]);
		if (env_set_hex(key, sizes[i]))
			return CMD_RET_FAILURE;
		snprintf(key, sizeof(key), "umi_%s_sha", names[i]);
		*bin2hex(hex, data + 48 + 36 * i, SHA256_SUM_LEN) = '\0';
		if (env_set(key, hex))
			return CMD_RET_FAILURE;
	}
	if (env_set("umi_dev", dev) || env_set("umi_uuid", uuid) ||
	    env_set("umi_slot", slot))
		return CMD_RET_FAILURE;
	printf("Umi: %s %s on %s %s\n", argv[1], slot, UMI_IFACE, dev);
	return CMD_RET_SUCCESS;
}

U_BOOT_CMD(umi_slot, 2, 0, do_umi_slot, "read a Umi Btrfs slot", "current|previous|args");
