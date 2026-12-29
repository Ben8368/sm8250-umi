// SPDX-License-Identifier: GPL-2.0-only
/* Publish a one-shot U-Boot request through the reserved warm-reset page. */
#include <linux/capability.h>
#include <linux/fs.h>
#include <linux/io.h>
#include <linux/libnvdimm.h>
#include <linux/memremap.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/reboot.h>
#include <linux/sizes.h>
#include <linux/uaccess.h>
#include <linux/workqueue.h>
#include <asm/barrier.h>

#define UMI_TRIAL_COMPATIBLE "xiaomi,umi-trial"
#define UMI_TRIAL_ADDRESS 0xb03fe000ULL
#define UMI_TRIAL_PAGE_SIZE SZ_4K
#define UMI_TRIAL_REQUEST_SIZE 40
/* Invalidate U-Boot's previous diagnostic before publishing a fresh request. */
#define UMI_TRACE_OFFSET 64
#define UMI_TRACE_MAGIC_SIZE 8

static const u8 request_magic[8] = { 'U', 'M', 'I', 'T', 'R', 'Y', '0', '1' };
static const u8 replicated_magic[8] = { 'U', 'M', 'I', 'T', 'R', 'Y', '0', '2' };
#define UMI_STRIDE 128
#define UMI_COPIES 31
static void *request_page;
static DEFINE_MUTEX(request_lock);

static void persist_request_range(size_t length)
{
	arch_wb_cache_pmem(request_page, length);
	dsb(sy);
}

/* Only a trial initramfs with the matching U-Boot handoff may arm this
 * deadline. It survives switch_root and a stalled PID 1. Leave time for
 * graceful shutdown before the 300 s hardware watchdog takeover window.
 */
static u8 guard_digest[32];
static bool armed, expired, committing;
static void guard_timeout(struct work_struct *work);
static DECLARE_DELAYED_WORK(guard_work, guard_timeout);

static void guard_timeout(struct work_struct *work)
{
	bool force;

	mutex_lock(&request_lock);
	if (!armed) {
		mutex_unlock(&request_lock);
		return;
	}
	force = expired;
	expired = true;
	mutex_unlock(&request_lock);
	if (force) {
		pr_emerg("Umi trial: orderly reboot timed out\n");
		emergency_restart();
		return;
	}
	pr_err("Umi trial: no health confirmation, requesting rollback\n");
	schedule_delayed_work(&guard_work, 30 * HZ);
	orderly_reboot();
}

static ssize_t guard_show(struct device *dev, struct device_attribute *attr, char *buf)
{
	ssize_t n;

	mutex_lock(&request_lock);
	if (armed && !expired)
		n = sysfs_emit(buf, "%*phN\n", (int)sizeof(guard_digest), guard_digest);
	else
		n = sysfs_emit(buf, "%s\n", expired ? "expired" : "idle");
	mutex_unlock(&request_lock);
	return n;
}

static ssize_t guard_store(struct device *dev, struct device_attribute *attr,
			   const char *buf, size_t count)
{
	u8 digest[32], *trace = request_page + UMI_TRACE_OFFSET;
	bool enable, release = false;
	ssize_t ret = count;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (count != 67 || buf[1] != ' ' || buf[66] != '\n' ||
	    (buf[0] != '+' && buf[0] != '-' && buf[0] != '!') || hex2bin(digest, buf + 2, sizeof(digest)))
		return -EINVAL;
	enable = buf[0] == '+';
	mutex_lock(&request_lock);
	if (expired || enable == armed) {
		ret = -EBUSY;
	} else if (enable) {
		if (memcmp(trace, "UMIDIA01", 8) || trace[40] != 'H' ||
		    memcmp(trace + 8, digest, sizeof(digest)) ||
		    !memcmp(request_page, request_magic, sizeof(request_magic)) ||
		    !memcmp(request_page, replicated_magic, sizeof(replicated_magic)) ||
		    !try_module_get(THIS_MODULE)) {
			ret = -EINVAL;
		} else {
			memcpy(guard_digest, digest, sizeof(digest));
			armed = true;
			schedule_delayed_work(&guard_work, 240 * HZ);
		}
	} else if (memcmp(guard_digest, digest, sizeof(digest))) {
		ret = -EINVAL;
	} else if (buf[0] == '!') {
		/* Never wait for a worker taking request_lock. If it already
		 * started, reject promotion. A retry cannot extend this window.
		 */
		if (committing || !cancel_delayed_work(&guard_work)) {
			ret = -EBUSY;
		} else {
			committing = true;
			schedule_delayed_work(&guard_work, 30 * HZ);
		}
	} else {
		armed = false;
		committing = false;
		memset(trace, 0, UMI_TRACE_MAGIC_SIZE);
		persist_request_range(UMI_TRACE_OFFSET + UMI_TRACE_MAGIC_SIZE);
		release = true;
	}
	mutex_unlock(&request_lock);
	if (release) {
		cancel_delayed_work_sync(&guard_work);
		module_put(THIS_MODULE);
	}
	return ret;
}
static DEVICE_ATTR_RW(guard);

static struct attribute *umi_trial_attrs[] = { &dev_attr_guard.attr, NULL };
ATTRIBUTE_GROUPS(umi_trial);

static ssize_t umi_trial_read(struct file *file, char __user *buffer,
			      size_t count, loff_t *position)
{
	ssize_t result;

	if (*position < 0 || *position >= UMI_TRIAL_REQUEST_SIZE)
		return 0;
	count = min_t(size_t, count, UMI_TRIAL_REQUEST_SIZE - *position);
	if (!count)
		return 0;

	mutex_lock(&request_lock);
	if (!memcmp(request_page, replicated_magic, sizeof(replicated_magic))) {
		int i;

		for (i = 1; i <= UMI_COPIES; i++)
			if (memcmp(request_page, request_page + i * UMI_STRIDE,
				   UMI_TRIAL_REQUEST_SIZE)) {
				mutex_unlock(&request_lock);
				return -EIO;
			}
	}
	result = copy_to_user(buffer, request_page + *position, count) ?
		-EFAULT : count;
	mutex_unlock(&request_lock);
	if (result > 0)
		*position += result;
	return result;
}

static ssize_t umi_trial_write(struct file *file, const char __user *buffer,
			       size_t count, loff_t *position)
{
	u8 request[UMI_TRIAL_REQUEST_SIZE];
	ssize_t result = count;
	bool replicate;
	int i;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (*position || count != sizeof(request))
		return -EINVAL;
	if (copy_from_user(request, buffer, sizeof(request)))
		return -EFAULT;
	replicate = !memcmp(request, replicated_magic, sizeof(replicated_magic));
	if (!replicate && memcmp(request, request_magic, sizeof(request_magic)))
		return -EINVAL;

	mutex_lock(&request_lock);
	if (armed || !memcmp(request_page, request_magic, sizeof(request_magic)) ||
	    !memcmp(request_page, replicated_magic, sizeof(replicated_magic))) {
		result = -EBUSY;
		goto out;
	}
	/* Publish the digest first and the commit marker last. */
	memset(request_page, 0, UMI_TRIAL_PAGE_SIZE);
	persist_request_range(UMI_TRIAL_PAGE_SIZE);
	for (i = 0; i <= (replicate ? UMI_COPIES : 0); i++)
		memcpy(request_page + i * UMI_STRIDE + 8, request + 8, sizeof(request) - 8);
	persist_request_range(UMI_TRIAL_PAGE_SIZE);
	for (i = 0; i <= (replicate ? UMI_COPIES : 0); i++)
		memcpy(request_page + i * UMI_STRIDE, request, 8);
	persist_request_range(UMI_TRIAL_PAGE_SIZE);
out:
	mutex_unlock(&request_lock);
	return result;
}

static const struct file_operations umi_trial_fops = {
	.owner = THIS_MODULE,
	.read = umi_trial_read,
	.write = umi_trial_write,
};

static struct miscdevice umi_trial_device = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "umi-trial-request",
	.fops = &umi_trial_fops,
	.mode = 0600,
	.groups = umi_trial_groups,
};

static const struct of_device_id umi_trial_match[] = {
	{ .compatible = UMI_TRIAL_COMPATIBLE },
	{}
};
MODULE_DEVICE_TABLE(of, umi_trial_match);

static int __init umi_trial_init(void)
{
	struct device_node *node;
	struct resource resource;
	int error;

	node = of_find_node_by_path("/reserved-memory/umi-trial@b03fe000");
	if (!node)
		return -ENODEV;
	if (!of_property_read_bool(node, "no-map") ||
	    of_address_to_resource(node, 0, &resource) ||
	    resource.start != UMI_TRIAL_ADDRESS ||
	    resource_size(&resource) != UMI_TRIAL_PAGE_SIZE) {
		of_node_put(node);
		return -EINVAL;
	}
	of_node_put(node);

	request_page = memremap(resource.start, resource_size(&resource),
				MEMREMAP_WB);
	if (!request_page)
		return -ENOMEM;

	error = misc_register(&umi_trial_device);
	if (error) {
		memunmap(request_page);
		request_page = NULL;
		return error;
	}
	return 0;
}

static void __exit umi_trial_exit(void)
{
	misc_deregister(&umi_trial_device);
	memunmap(request_page);
}

module_init(umi_trial_init);
module_exit(umi_trial_exit);

MODULE_DESCRIPTION("Umi one-shot U-Boot trial request memory interface");
MODULE_LICENSE("GPL");
