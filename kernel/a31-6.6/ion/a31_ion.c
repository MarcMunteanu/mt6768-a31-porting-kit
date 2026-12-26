// SPDX-License-Identifier: GPL-2.0
/*
 * The /dev/ion of the stock 4.14 kernel for the graphics libraries of the Galaxy A31.
 *
 * Linux 6.6 has no ION. This driver keeps the old interface with its handles, and gets the
 * memory from the DMA-BUF system heaps. There is no IOMMU driver for the MediaTek blocks
 * yet, so no block except the GPU can read these buffers.
 */
#define pr_fmt(fmt) "A31 ION: " fmt

#include <linux/dma-buf.h>
#include <linux/dma-heap.h>
#include <linux/dma-mapping.h>
#include <linux/fs.h>
#include <linux/idr.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/platform_device.h>
#include <linux/slab.h>
#include <linux/uaccess.h>

#include "a31_ion_abi.h"

#define NORMAL_HEAPS (BIT(ION_HEAP_SYSTEM) | BIT(ION_HEAP_RBIN) | \
		      BIT(ION_HEAP_MULTIMEDIA) | BIT(ION_HEAP_CAMERA))

struct a31_ion_client {
	struct mutex lock;	/* the table and its entries */
	struct idr handles;
};

struct a31_ion_handle {
	struct dma_buf *buffer;
	unsigned int users;
	struct ion_debug_info debug;
};

/* The device for cache maintenance. */
static struct platform_device *a31_ion_device;

/* Returns the buffer of a handle with a reference. */
static struct dma_buf *a31_ion_buffer(struct a31_ion_client *client, int id)
{
	struct dma_buf *buffer = ERR_PTR(-EINVAL);
	struct a31_ion_handle *handle;

	mutex_lock(&client->lock);
	handle = idr_find(&client->handles, id);
	if (handle) {
		buffer = handle->buffer;
		get_dma_buf(buffer);
	}
	mutex_unlock(&client->lock);
	return buffer;
}

/* Takes over the caller's reference to the buffer. One buffer has one handle per client. */
static int a31_ion_add(struct a31_ion_client *client, struct dma_buf *buffer)
{
	struct a31_ion_handle *handle;
	int id;

	mutex_lock(&client->lock);
	idr_for_each_entry(&client->handles, handle, id) {
		if (handle->buffer != buffer)
			continue;
		if (handle->users == INT_MAX)
			id = -EOVERFLOW;
		else
			handle->users++;
		mutex_unlock(&client->lock);
		dma_buf_put(buffer);
		return id;
	}
	handle = kzalloc(sizeof(*handle), GFP_KERNEL);
	id = -ENOMEM;
	if (handle) {
		handle->buffer = buffer;
		handle->users = 1;
		id = idr_alloc(&client->handles, handle, 1, 0, GFP_KERNEL);
	}
	mutex_unlock(&client->lock);
	if (id < 0) {
		kfree(handle);
		dma_buf_put(buffer);
	}
	return id;
}

static int a31_ion_free(struct a31_ion_client *client, int id)
{
	struct a31_ion_handle *handle;

	mutex_lock(&client->lock);
	handle = idr_find(&client->handles, id);
	if (handle && --handle->users) {
		mutex_unlock(&client->lock);
		return 0;
	}
	if (handle)
		idr_remove(&client->handles, id);
	mutex_unlock(&client->lock);
	if (!handle)
		return -EINVAL;
	dma_buf_put(handle->buffer);
	kfree(handle);
	return 0;
}

static int a31_ion_alloc(struct a31_ion_client *client, size_t len, unsigned int heaps,
			 unsigned int flags)
{
	const char *name = flags & ION_FLAG_CACHED ? "system" : "system-uncached";
	struct dma_heap *heap;
	struct dma_buf *buffer;

	/* The other heaps are secure memory and small reserved areas. */
	if (!(heaps & NORMAL_HEAPS))
		return -ENODEV;
	if (!len)
		return -EINVAL;
	heap = dma_heap_find(name);
	if (!heap)
		return -ENODEV;
	buffer = dma_heap_buffer_alloc(heap, len, O_RDWR | O_CLOEXEC, 0);
	dma_heap_put(heap);
	if (IS_ERR(buffer))
		return PTR_ERR(buffer);
	return a31_ion_add(client, buffer);
}

static int a31_ion_share(struct a31_ion_client *client, int id)
{
	struct dma_buf *buffer = a31_ion_buffer(client, id);
	int fd;

	if (IS_ERR(buffer))
		return PTR_ERR(buffer);
	fd = dma_buf_fd(buffer, O_CLOEXEC);
	if (fd < 0)
		dma_buf_put(buffer);
	return fd;
}

static int a31_ion_import(struct a31_ion_client *client, int fd)
{
	struct dma_buf *buffer = dma_buf_get(fd);

	return IS_ERR(buffer) ? PTR_ERR(buffer) : a31_ion_add(client, buffer);
}

/*
 * Cleans and invalidates the caches for the whole buffer. A map writes the CPU caches to
 * memory and the unmap drops them, which covers every type of sync.
 */
static int a31_ion_sync(struct dma_buf *buffer)
{
	struct dma_buf_attachment *attachment;
	struct sg_table *table;
	int ret = 0;

	attachment = dma_buf_attach(buffer, &a31_ion_device->dev);
	if (IS_ERR(attachment))
		return PTR_ERR(attachment);
	table = dma_buf_map_attachment_unlocked(attachment, DMA_BIDIRECTIONAL);
	if (IS_ERR(table))
		ret = PTR_ERR(table);
	else
		dma_buf_unmap_attachment_unlocked(attachment, table, DMA_BIDIRECTIONAL);
	dma_buf_detach(buffer, attachment);
	return ret;
}

static int a31_ion_sync_put(struct dma_buf *buffer)
{
	int ret;

	if (IS_ERR(buffer))
		return PTR_ERR(buffer);
	ret = a31_ion_sync(buffer);
	dma_buf_put(buffer);
	return ret;
}

/*
 * The stock kernel returns an address of the MediaTek IOMMU here. No block uses it on 6.6,
 * so programs get a number that identifies the handle and is not an address of memory.
 */
static int a31_ion_address(struct a31_ion_client *client, int id, u64 *address, u64 *len)
{
	struct dma_buf *buffer = a31_ion_buffer(client, id);

	if (IS_ERR(buffer))
		return PTR_ERR(buffer);
	*address = (u32)id << PAGE_SHIFT;
	*len = buffer->size;
	dma_buf_put(buffer);
	return 0;
}

static int a31_ion_debug(struct a31_ion_client *client, struct ion_mm_data *data)
{
	struct a31_ion_handle *handle;

	mutex_lock(&client->lock);
	handle = idr_find(&client->handles, data->debug.handle);
	if (handle && data->mm_cmd == ION_MM_SET_DEBUG_INFO)
		handle->debug = data->debug.info;
	else if (handle)
		data->debug.info = handle->debug;
	mutex_unlock(&client->lock);
	return handle ? 0 : -EINVAL;
}

static int a31_ion_system(struct a31_ion_client *client, struct ion_sys_data *data)
{
	switch (data->sys_cmd) {
	case ION_SYS_CACHE_SYNC:
		return a31_ion_sync_put(a31_ion_buffer(client, data->cache_sync.handle));
	case ION_SYS_GET_PHYS:
		return a31_ion_address(client, data->phys.handle, &data->phys.phy_addr,
				       &data->phys.len);
	case ION_SYS_SET_CLIENT_NAME:
		return 0;
	default:
		/* The stock kernel also refuses the rest with this error. */
		return -EFAULT;
	}
}

static int a31_ion_multimedia(struct a31_ion_client *client, struct ion_mm_data *data)
{
	struct dma_buf *buffer;

	switch (data->mm_cmd) {
	case ION_MM_CONFIG_BUFFER:
	case ION_MM_CONFIG_BUFFER_EXT:
		buffer = a31_ion_buffer(client, data->iova.handle);
		if (IS_ERR(buffer))
			return PTR_ERR(buffer);
		dma_buf_put(buffer);
		return 0;
	case ION_MM_GET_IOVA:
	case ION_MM_GET_IOVA_EXT:
		return a31_ion_address(client, data->iova.handle, &data->iova.phy_addr,
				       &data->iova.len);
	case ION_MM_SET_DEBUG_INFO:
	case ION_MM_GET_DEBUG_INFO:
		return a31_ion_debug(client, data);
	case ION_MM_ACQ_CACHE_POOL:
		return 0;
	case ION_MM_QRY_CACHE_POOL:
		data->pool.ret = 0;
		return 0;
	default:
		return -EFAULT;
	}
}

static long a31_ion_custom(struct a31_ion_client *client, unsigned int cmd, void __user *arg)
{
	union {
		struct ion_sys_data sys;
		struct ion_mm_data mm;
	} data;
	size_t size = cmd == ION_CMD_SYSTEM ? sizeof(data.sys) : sizeof(data.mm);
	int ret;

	/* The stock kernel ignores the rest. */
	if (cmd != ION_CMD_SYSTEM && cmd != ION_CMD_MULTIMEDIA)
		return 0;
	if (copy_from_user(&data, arg, size))
		return -EFAULT;
	ret = cmd == ION_CMD_SYSTEM ? a31_ion_system(client, &data.sys) :
				      a31_ion_multimedia(client, &data.mm);
	if (!ret && copy_to_user(arg, &data, size))
		return -EFAULT;
	return ret;
}

static long a31_ion_query(struct ion_heap_query __user *arg)
{
	static const struct ion_heap_data heaps[] = {
		{ .name = "ion_system_heap", .type = ION_HEAP_SYSTEM, .heap_id = ION_HEAP_SYSTEM },
		{ .name = "ion_mm_heap", .type = ION_HEAP_MULTIMEDIA,
		  .heap_id = ION_HEAP_MULTIMEDIA },
		{ .name = "ion_mm_heap_for_camera", .type = ION_HEAP_MULTIMEDIA,
		  .heap_id = ION_HEAP_CAMERA },
	};
	struct ion_heap_query query;

	if (copy_from_user(&query, arg, sizeof(query)))
		return -EFAULT;
	if (query.reserved0 || query.reserved1 || query.reserved2)
		return -EINVAL;
	if (query.heaps) {
		if (!query.cnt)
			return -EINVAL;
		query.cnt = min_t(u32, query.cnt, ARRAY_SIZE(heaps));
		if (copy_to_user(u64_to_user_ptr(query.heaps), heaps,
				 query.cnt * sizeof(heaps[0])))
			return -EFAULT;
	} else {
		query.cnt = ARRAY_SIZE(heaps);
	}
	return copy_to_user(arg, &query, sizeof(query)) ? -EFAULT : 0;
}

static long a31_ion_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct a31_ion_client *client = file->private_data;
	void __user *user = (void __user *)arg;
	struct ion_allocation_data alloc;
	struct ion_custom_data custom;
	struct ion_fd_data fd;
	int ret;

	switch (cmd) {
	case ION_IOC_ALLOC:
		if (copy_from_user(&alloc, user, sizeof(alloc)))
			return -EFAULT;
		ret = a31_ion_alloc(client, alloc.len, alloc.heap_id_mask, alloc.flags);
		if (ret < 0)
			return ret;
		alloc.handle = ret;
		if (!copy_to_user(user, &alloc, sizeof(alloc)))
			return 0;
		a31_ion_free(client, ret);
		return -EFAULT;
	case ION_IOC_FREE:
		if (get_user(ret, (int __user *)user))
			return -EFAULT;
		return a31_ion_free(client, ret);
	case ION_IOC_CUSTOM:
		if (copy_from_user(&custom, user, sizeof(custom)))
			return -EFAULT;
		return a31_ion_custom(client, custom.cmd, (void __user *)custom.arg);
	case ION_IOC_HEAP_QUERY:
		return a31_ion_query(user);
	}

	if (cmd != ION_IOC_SHARE && cmd != ION_IOC_MAP && cmd != ION_IOC_IMPORT &&
	    cmd != ION_IOC_SYNC)
		return -ENOTTY;
	if (copy_from_user(&fd, user, sizeof(fd)))
		return -EFAULT;
	if (cmd == ION_IOC_SYNC)
		return a31_ion_sync_put(dma_buf_get(fd.fd));
	ret = cmd == ION_IOC_IMPORT ? a31_ion_import(client, fd.fd) :
				      a31_ion_share(client, fd.handle);
	if (ret < 0)
		return ret;
	if (cmd == ION_IOC_IMPORT)
		fd.handle = ret;
	else
		fd.fd = ret;
	return copy_to_user(user, &fd, sizeof(fd)) ? -EFAULT : 0;
}

#ifdef CONFIG_COMPAT
static long a31_ion_compat_system(struct a31_ion_client *client, void __user *user)
{
	struct compat_ion_sys_data data32;
	struct ion_sys_data data = {};
	int ret;

	if (copy_from_user(&data32, user, sizeof(data32)))
		return -EFAULT;
	data.sys_cmd = data32.sys_cmd;
	/* The handle is the first member in every structure that has one. */
	data.phys.handle = data32.phys.handle;
	ret = a31_ion_system(client, &data);
	if (ret || data.sys_cmd != ION_SYS_GET_PHYS)
		return ret;
	data32.phys.phy_addr = data.phys.phy_addr;
	data32.phys.len = data.phys.len;
	return copy_to_user(user, &data32, sizeof(data32)) ? -EFAULT : 0;
}

static long a31_ion_compat_multimedia(struct a31_ion_client *client, void __user *user)
{
	struct compat_ion_mm_data data32;
	struct ion_mm_data data = {};
	int ret;

	if (copy_from_user(&data32, user, sizeof(data32)))
		return -EFAULT;
	data.mm_cmd = data32.mm_cmd;
	data.iova.handle = data32.iova.handle;
	if (data.mm_cmd == ION_MM_SET_DEBUG_INFO)
		data.debug.info = data32.debug.info;
	ret = a31_ion_multimedia(client, &data);
	if (ret)
		return ret;
	switch (data.mm_cmd) {
	case ION_MM_GET_IOVA:
	case ION_MM_GET_IOVA_EXT:
		data32.iova.phy_addr = data.iova.phy_addr;
		data32.iova.len = data.iova.len;
		break;
	case ION_MM_GET_DEBUG_INFO:
		data32.debug.info = data.debug.info;
		break;
	case ION_MM_QRY_CACHE_POOL:
		data32.pool.ret = data.pool.ret;
		break;
	default:
		return 0;
	}
	return copy_to_user(user, &data32, sizeof(data32)) ? -EFAULT : 0;
}

static long a31_ion_compat_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct a31_ion_client *client = file->private_data;
	void __user *user = compat_ptr(arg);
	struct compat_ion_allocation_data alloc;
	struct compat_ion_custom_data custom;
	int ret;

	switch (cmd) {
	case COMPAT_ION_IOC_ALLOC:
		if (copy_from_user(&alloc, user, sizeof(alloc)))
			return -EFAULT;
		ret = a31_ion_alloc(client, alloc.len, alloc.heap_id_mask, alloc.flags);
		if (ret < 0)
			return ret;
		alloc.handle = ret;
		if (!copy_to_user(user, &alloc, sizeof(alloc)))
			return 0;
		a31_ion_free(client, ret);
		return -EFAULT;
	case COMPAT_ION_IOC_CUSTOM:
		if (copy_from_user(&custom, user, sizeof(custom)))
			return -EFAULT;
		if (custom.cmd == ION_CMD_SYSTEM)
			return a31_ion_compat_system(client, compat_ptr(custom.arg));
		if (custom.cmd == ION_CMD_MULTIMEDIA)
			return a31_ion_compat_multimedia(client, compat_ptr(custom.arg));
		return 0;
	case ION_IOC_ALLOC:
	case ION_IOC_CUSTOM:
		return -ENOTTY;
	default:
		return a31_ion_ioctl(file, cmd, (unsigned long)user);
	}
}
#endif

static int a31_ion_open(struct inode *inode, struct file *file)
{
	struct a31_ion_client *client = kzalloc(sizeof(*client), GFP_KERNEL);

	if (!client)
		return -ENOMEM;
	mutex_init(&client->lock);
	idr_init(&client->handles);
	file->private_data = client;
	return 0;
}

static int a31_ion_release(struct inode *inode, struct file *file)
{
	struct a31_ion_client *client = file->private_data;
	struct a31_ion_handle *handle;
	int id;

	idr_for_each_entry(&client->handles, handle, id) {
		dma_buf_put(handle->buffer);
		kfree(handle);
	}
	idr_destroy(&client->handles);
	kfree(client);
	return 0;
}

static const struct file_operations a31_ion_fops = {
	.owner = THIS_MODULE,
	.open = a31_ion_open,
	.release = a31_ion_release,
	.unlocked_ioctl = a31_ion_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = a31_ion_compat_ioctl,
#endif
};

static struct miscdevice a31_ion_misc = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "ion",
	.fops = &a31_ion_fops,
};

static int __init a31_ion_init(void)
{
	int ret;

	a31_ion_device = platform_device_register_simple("a31-ion", PLATFORM_DEVID_NONE, NULL, 0);
	if (IS_ERR(a31_ion_device))
		return PTR_ERR(a31_ion_device);
	ret = dma_coerce_mask_and_coherent(&a31_ion_device->dev, DMA_BIT_MASK(64));
	if (!ret)
		ret = misc_register(&a31_ion_misc);
	if (ret)
		platform_device_unregister(a31_ion_device);
	else
		pr_info("/dev/ion is ready\n");
	return ret;
}
device_initcall(a31_ion_init);

MODULE_IMPORT_NS(DMA_BUF);
MODULE_LICENSE("GPL");
