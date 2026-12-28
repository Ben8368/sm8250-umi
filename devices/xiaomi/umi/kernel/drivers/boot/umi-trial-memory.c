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
#include <linux/sizes.h>
#include <linux/uaccess.h>
#include <asm/barrier.h>

#define UMI_TRIAL_COMPATIBLE "xiaomi,umi-trial"
#define UMI_TRIAL_ADDRESS 0xb03fe000ULL
#define UMI_TRIAL_PAGE_SIZE SZ_4K
#define UMI_TRIAL_REQUEST_SIZE 40
/* Invalidate U-Boot's previous diagnostic before publishing a fresh request. */
#define UMI_TRACE_OFFSET 64
#define UMI_TRACE_MAGIC_SIZE 8

static const u8 request_magic[8] = { 'U', 'M', 'I', 'T', 'R', 'Y', '0', '1' };
static void *request_page;
static DEFINE_MUTEX(request_lock);

static void persist_request_range(size_t length)
{
	arch_wb_cache_pmem(request_page, length);
	dsb(sy);
}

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

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (*position || count != sizeof(request))
		return -EINVAL;
	if (copy_from_user(request, buffer, sizeof(request)))
		return -EFAULT;
	if (memcmp(request, request_magic, sizeof(request_magic)))
		return -EINVAL;

	mutex_lock(&request_lock);
	if (!memcmp(request_page, request_magic, sizeof(request_magic))) {
		result = -EBUSY;
		goto out;
	}
	/* Publish the digest first and the commit marker last. */
	memset(request_page + UMI_TRACE_OFFSET, 0, UMI_TRACE_MAGIC_SIZE);
	memset(request_page, 0, sizeof(request_magic));
	memcpy(request_page + sizeof(request_magic),
	       request + sizeof(request_magic),
	       sizeof(request) - sizeof(request_magic));
	persist_request_range(UMI_TRACE_OFFSET + UMI_TRACE_MAGIC_SIZE);
	memcpy(request_page, request_magic, sizeof(request_magic));
	persist_request_range(sizeof(request_magic));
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
