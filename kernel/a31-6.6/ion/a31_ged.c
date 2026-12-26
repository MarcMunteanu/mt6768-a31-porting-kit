// SPDX-License-Identifier: GPL-2.0
/*
 * The part of the stock 4.14 /proc/ged that the graphics libraries of the Galaxy A31 need.
 *
 * gralloc keeps a file for each image, with facts about the image that every process with the
 * image can read. The commands about GPU speed get an answer that means "nothing to do",
 * because the GPU has one fixed speed here.
 */
#define pr_fmt(fmt) "A31 GED: " fmt

#include <linux/anon_inodes.h>
#include <linux/atomic.h>
#include <linux/compat.h>
#include <linux/file.h>
#include <linux/fs.h>
#include <linux/init.h>
#include <linux/minmax.h>
#include <linux/mm.h>
#include <linux/mutex.h>
#include <linux/proc_fs.h>
#include <linux/slab.h>
#include <linux/uaccess.h>

#include "a31_ged_abi.h"

#define REGION_LIMIT	SZ_64K

struct a31_ged_data {
	struct mutex lock;	/* the bytes */
	u64 id;
	u32 start[GE_ALLOC_STRUCT_NUM + 1];
	u8 bytes[];
};

static int a31_ged_data_release(struct inode *inode, struct file *file)
{
	kvfree(file->private_data);
	return 0;
}

static const struct file_operations a31_ged_data_fops = {
	.owner = THIS_MODULE,
	.release = a31_ged_data_release,
};

static struct file *a31_ged_file(int fd)
{
	struct file *file = fget(fd);

	if (file && file->f_op != &a31_ged_data_fops) {
		fput(file);
		file = NULL;
	}
	return file;
}

static long a31_ged_alloc(const struct ged_call *call)
{
	static atomic64_t last_id;
	u32 sizes[GE_ALLOC_STRUCT_NUM] = {};
	u32 start[GE_ALLOC_STRUCT_NUM + 1] = {};
	struct ged_alloc_out out = {};
	struct a31_ged_data *data;
	struct file *file;
	unsigned int i;
	size_t given;

	if (call->in_size < sizeof(u32) || call->out_size < sizeof(out))
		return -EFAULT;
	/* The first number is how many sizes follow. The stock kernel does not use it either. */
	given = min_t(size_t, call->in_size - sizeof(u32), sizeof(sizes));
	if (copy_from_user(sizes, call->in + sizeof(u32), given))
		return -EFAULT;
	for (i = 0; i < GE_ALLOC_STRUCT_NUM; i++) {
		if (sizes[i] > REGION_LIMIT)
			return -EINVAL;
		start[i + 1] = start[i] + ALIGN(sizes[i], sizeof(u32));
	}
	data = kvzalloc(struct_size(data, bytes, start[GE_ALLOC_STRUCT_NUM]), GFP_KERNEL_ACCOUNT);
	if (!data)
		return -ENOMEM;
	mutex_init(&data->lock);
	data->id = atomic64_inc_return(&last_id);
	memcpy(data->start, start, sizeof(start));

	out.fd = get_unused_fd_flags(O_CLOEXEC);
	if (out.fd < 0) {
		kvfree(data);
		return out.fd;
	}
	file = anon_inode_getfile("gralloc_extra", &a31_ged_data_fops, data, 0);
	if (IS_ERR(file)) {
		put_unused_fd(out.fd);
		kvfree(data);
		return PTR_ERR(file);
	}
	if (copy_to_user(call->out, &out, sizeof(out))) {
		put_unused_fd(out.fd);
		fput(file);
		return -EFAULT;
	}
	fd_install(out.fd, file);
	return 0;
}

/* Reads or writes a part of one region. Offset and size count in units of 4 bytes. */
static long a31_ged_access(const struct ged_call *call, bool write)
{
	struct ged_access_in in;
	struct a31_ged_data *data;
	s32 error = GED_OK;
	struct file *file;
	u64 offset, size;
	long ret = 0;
	u8 *bytes;

	if (call->in_size < sizeof(in) || call->out_size < sizeof(error) ||
	    copy_from_user(&in, call->in, sizeof(in)))
		return -EFAULT;
	offset = in.offset * 4ULL;
	size = in.size * 4ULL;
	if (size != (write ? call->in_size - sizeof(in) : call->out_size - sizeof(error)))
		return -EFAULT;
	file = a31_ged_file(in.fd);
	if (!file)
		goto bad_request;
	data = file->private_data;
	if (in.region >= GE_ALLOC_STRUCT_NUM ||
	    offset + size > data->start[in.region + 1] - data->start[in.region]) {
		fput(file);
		goto bad_request;
	}
	bytes = data->bytes + data->start[in.region] + offset;
	mutex_lock(&data->lock);
	if (write)
		ret = copy_from_user(bytes, call->in + sizeof(in), size);
	else
		ret = copy_to_user(call->out + sizeof(error), bytes, size);
	mutex_unlock(&data->lock);
	fput(file);
	if (ret)
		return -EFAULT;
	return copy_to_user(call->out, &error, sizeof(error)) ? -EFAULT : 0;

bad_request:
	/* As in the stock kernel: the command works and its answer has the error. */
	error = -EFAULT;
	return copy_to_user(call->out, &error, sizeof(error)) ? -EFAULT : 0;
}

static long a31_ged_info(const struct ged_call *call)
{
	struct ged_info_out out = {};
	struct file *file;
	s32 fd;

	if (call->in_size < sizeof(fd) || call->out_size < sizeof(out) ||
	    copy_from_user(&fd, call->in, sizeof(fd)))
		return -EFAULT;
	file = a31_ged_file(fd);
	if (!file)
		return -EFAULT;
	out.id = ((struct a31_ged_data *)file->private_data)->id;
	fput(file);
	return copy_to_user(call->out, &out, sizeof(out)) ? -EFAULT : 0;
}

static long a31_ged_dispatch(unsigned int command, const struct ged_call *call)
{
	const s32 failed = GED_ERROR_FAIL;

	if (call->in_size <= 0 || call->out_size <= 0)
		return -EFAULT;
	switch (command) {
	case GED_BRIDGE_COMMAND_GE_ALLOC:
		return a31_ged_alloc(call);
	case GED_BRIDGE_COMMAND_GE_GET:
		return a31_ged_access(call, false);
	case GED_BRIDGE_COMMAND_GE_SET:
		return a31_ged_access(call, true);
	case GED_BRIDGE_COMMAND_GE_INFO:
		return a31_ged_info(call);
	case GED_BRIDGE_COMMAND_LOG_BUF_GET:
	case GED_BRIDGE_COMMAND_QUERY_DVFS_FREQ_PRED:
	case GED_BRIDGE_COMMAND_QUERY_GPU_DVFS_INFO:
		/* There is no such log and no speed control. The error is the first number. */
		if (call->out_size > PAGE_SIZE || clear_user(call->out, call->out_size) ||
		    (call->out_size >= sizeof(failed) &&
		     copy_to_user(call->out, &failed, sizeof(failed))))
			return -EFAULT;
		return 0;
	case GED_BRIDGE_COMMAND_LOG_BUF_WRITE:
	case GED_BRIDGE_COMMAND_LOG_BUF_RESET:
	case GED_BRIDGE_COMMAND_BOOST_GPU_FREQ:
	case GED_BRIDGE_COMMAND_MONITOR_3D_FENCE:
	case GED_BRIDGE_COMMAND_QUERY_INFO:
	case GED_BRIDGE_COMMAND_NOTIFY_VSYNC:
	case GED_BRIDGE_COMMAND_DVFS_PROBE:
	case GED_BRIDGE_COMMAND_DVFS_UM_RETURN:
	case GED_BRIDGE_COMMAND_EVENT_NOTIFY:
	case GED_BRIDGE_COMMAND_GPU_HINT_TO_CPU:
	case GED_BRIDGE_COMMAND_HINT_FORCE_MDP:
	case GED_BRIDGE_COMMAND_GPU_TIMESTAMP:
	case GED_BRIDGE_COMMAND_GPU_TUNER_STATUS:
		/* All zero means: no error, nothing to do. */
		if (call->out_size > PAGE_SIZE || clear_user(call->out, call->out_size))
			return -EFAULT;
		return 0;
	default:
		pr_info_ratelimited("command %u from %s is not supported\n", command,
				    current->comm);
		return -EFAULT;
	}
}

static long a31_ged_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct ged_package package;
	struct ged_call call;

	if (_IOC_TYPE(cmd) != GED_MAGIC ||
	    copy_from_user(&package, (void __user *)arg, sizeof(package)))
		return -EFAULT;
	call.in = u64_to_user_ptr(package.in);
	call.in_size = package.in_size;
	call.out = u64_to_user_ptr(package.out);
	call.out_size = package.out_size;
	return a31_ged_dispatch(_IOC_NR(cmd), &call);
}

static long a31_ged_compat_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct ged_package_32 package;
	struct ged_call call;

	if (_IOC_TYPE(cmd) != GED_MAGIC ||
	    copy_from_user(&package, compat_ptr(arg), sizeof(package)))
		return -EFAULT;
	call.in = compat_ptr(package.in);
	call.in_size = package.in_size;
	call.out = compat_ptr(package.out);
	call.out_size = package.out_size;
	return a31_ged_dispatch(_IOC_NR(cmd), &call);
}

static const struct proc_ops a31_ged_ops = {
	.proc_ioctl = a31_ged_ioctl,
	.proc_compat_ioctl = a31_ged_compat_ioctl,
};

static int __init a31_ged_init(void)
{
	return proc_create("ged", 0644, NULL, &a31_ged_ops) ? 0 : -ENOMEM;
}
device_initcall(a31_ged_init);
