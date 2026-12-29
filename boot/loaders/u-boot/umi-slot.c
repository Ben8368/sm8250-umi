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

#define UMI_TRIAL_ADDR 0xb03fe000UL
/* Separate from the 40-byte request. The Linux writer clears this on re-arm. */
#define UMI_TRACE_OFFSET 64
#define UMI_TRACE_LEN (8 + SHA256_SUM_LEN + 1)
#define UMI_TRACE_MAGIC "UMIDIA01"

static u8 trial_digest[SHA256_SUM_LEN];
static bool have_trial_digest;

static void trial_diagnostic(const char *phase, bool log)
{
	char value[112];
	int len;

	len = snprintf(value, sizeof(value), "umi.bootdiag=%s", phase);
	if (have_trial_digest) {
		value[len++] = '.';
		*bin2hex(value + len, trial_digest, sizeof(trial_digest)) = '\0';
	}
	if (log)
		printf("Umi: %s\n", value);
	env_set("umi_trial_diag", value);
}

static u8 *trial_page(void)
{
	const char *path = "/reserved-memory/umi-trial@b03fe000";
	const fdt32_t *reg;
	int node, len;

	node = fdt_path_offset(gd->fdt_blob, path);
	if (node < 0 || fdt_node_check_compatible(gd->fdt_blob, node, "xiaomi,umi-trial"))
		return NULL;
	reg = fdt_getprop(gd->fdt_blob, node, "reg", &len);
	if (!reg || len != 16 || reg[0] || fdt32_to_cpu(reg[1]) != UMI_TRIAL_ADDR ||
	    reg[2] || fdt32_to_cpu(reg[3]) != SZ_4K)
		return NULL;
	return map_sysmem(UMI_TRIAL_ADDR, SZ_4K);
}

static void sync_trial_page(void)
{
	flush_dcache_range(UMI_TRIAL_ADDR, UMI_TRIAL_ADDR + SZ_4K);
}

/* The 31 independent record locations start beyond the legacy request and
 * diagnostic. Reject uncertain bits; the entire resulting ID still has to
 * equal the digest of the actual trial manifest. Never repair the manifest.
 */
static bool take_replicas(u8 *page, u8 *digest)
{
	u8 record[40] = {};
	bool certain = true;
	int i, bit, copy;

	for (i = 0; i < sizeof(record); ++i) {
		for (bit = 0; bit < 8; ++bit) {
			int ones = 0;

			for (copy = 1; copy <= 31; ++copy)
				ones += (page[128 * copy + i] >> bit) & 1;
			if (ones >= 20)
				record[i] |= 1U << bit;
			else if (ones > 11)
				certain = false;
		}
	}
	memset(page + 128, 0, SZ_4K - 128);
	if (!certain || memcmp(record, "UMITRY02", 8))
		return false;
	memcpy(digest, record + 8, 32);
	return true;
}

/* Diagnostics never authorize a boot. Only the one-shot request does. */
static int take_request(void)
{
	u8 *page = trial_page(), *trace;
	char event;

	have_trial_digest = false;
	if (!page) {
		trial_diagnostic("request-page-unavailable", true);
		return -1;
	}
	trace = page + UMI_TRACE_OFFSET;
	if (!memcmp(page, "UMITRY01", 8)) {
		memcpy(trial_digest, page + 8, sizeof(trial_digest));
		memset(page + 128, 0, SZ_4K - 128);
	} else if (!take_replicas(page, trial_digest)) {
		memset(page, 0, 8 + SHA256_SUM_LEN);
		sync_trial_page();
		event = trace[UMI_TRACE_LEN - 1];
		if (!memcmp(trace, UMI_TRACE_MAGIC, 8) && (event == 'H' || event == 'R')) {
			memcpy(trial_digest, trace + 8, sizeof(trial_digest));
			have_trial_digest = true;
			memset(trace, 0, UMI_TRACE_LEN);
			sync_trial_page();
			trial_diagnostic(event == 'H' ? "handoff-started" : "efi-returned", true);
		} else {
			trial_diagnostic("request-missing", true);
		}
		unmap_sysmem(page);
		return -1;
	}
	have_trial_digest = true;
	memset(page, 0, 8 + SHA256_SUM_LEN);
	memset(trace, 0, UMI_TRACE_LEN);
	sync_trial_page();
	unmap_sysmem(page);
	return 0;
}

static int note_trial(const char *phase)
{
	u8 *page, *trace;

	if (!have_trial_digest)
		return CMD_RET_FAILURE;
	if (!strcmp(phase, "payload-rejected") || !strcmp(phase, "watchdog-rejected")) {
		trial_diagnostic(phase, true);
		return CMD_RET_SUCCESS;
	}
	if (strcmp(phase, "handoff-started") && strcmp(phase, "efi-returned"))
		return CMD_RET_USAGE;
	trial_diagnostic(phase, true);
	page = trial_page();
	if (!page)
		return CMD_RET_FAILURE;
	trace = page + UMI_TRACE_OFFSET;
	/* EFI return only changes a single byte in the committed record. */
	if (!strcmp(phase, "efi-returned")) {
		if (!memcmp(trace, UMI_TRACE_MAGIC, 8) &&
		    !memcmp(trace + 8, trial_digest, sizeof(trial_digest)))
			trace[UMI_TRACE_LEN - 1] = 'R';
	} else {
		memset(trace, 0, 8);
		memcpy(trace + 8, trial_digest, sizeof(trial_digest));
		trace[UMI_TRACE_LEN - 1] = 'H';
		sync_trial_page();
		memcpy(trace, UMI_TRACE_MAGIC, 8);
	}
	sync_trial_page();
	unmap_sysmem(page);
	return CMD_RET_SUCCESS;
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
	if (argc == 3 && !strcmp(argv[1], "note"))
		return note_trial(argv[2]);
	trial = argc == 2 && !strcmp(argv[1], "trial");
	if (trial) {
		if (take_request())
			return CMD_RET_FAILURE;
		trial_diagnostic("slot-rejected", false);
	}
#endif
	if (argc != 2 || (!trial && strcmp(argv[1], "current") && strcmp(argv[1], "previous")))
		return CMD_RET_USAGE;
	if (env_set("umi_slot", NULL) || read_slot(argv[1], data, uuid, dev)) {
		printf("Umi: cannot read %s on userdata\n", argv[1]);
		return CMD_RET_FAILURE;
	}
	sha256_csum_wd(data, BODY_LEN, digest, CHUNKSZ_SHA256);
#ifdef UMI_TRIAL
	if (trial && memcmp(trial_digest, digest, sizeof(trial_digest)))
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
#ifdef UMI_TRIAL
	if (trial)
		env_set("umi_trial_diag", NULL);
#endif
	printf("Umi: %s %s on %s %s\n", argv[1], slot, UMI_IFACE, dev);
	return CMD_RET_SUCCESS;
}

U_BOOT_CMD(umi_slot, 3, 0, do_umi_slot, "read a Umi Btrfs slot", "current|previous|args");
