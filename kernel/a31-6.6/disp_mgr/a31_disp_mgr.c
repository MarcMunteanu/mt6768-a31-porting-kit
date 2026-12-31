// SPDX-License-Identifier: GPL-2.0
/*
 * The /dev/mtk_disp_mgr and /dev/graphics/fb0 of the stock 4.14 kernel, for the hardware
 * composer library of the Galaxy A31.
 *
 * This driver has one layer. It tells the library that the GPU must compose everything, and
 * copies the finished image to the framebuffer of a31_lk_display.c. There is no vsync signal
 * from the panel, so a 60 Hz timer replaces it.
 *
 * It is off unless a31_disp_mgr.enable=1 is on the command line, because TWRP draws through
 * DRM. disp_session.h is copied from the stock source.
 */
#define pr_fmt(fmt) "A31 disp_mgr: " fmt

#include <linux/cdev.h>
#include <linux/device.h>
#include <linux/dma-buf.h>
#include <linux/dma-fence.h>
#include <linux/dma-mapping.h>
#include <linux/fb.h>
#include <linux/file.h>
#include <linux/fs.h>
#include <linux/hrtimer.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/platform_device.h>
#include <linux/scatterlist.h>
#include <linux/slab.h>
#include <linux/sync_file.h>
#include <linux/uaccess.h>

#include <drm/drm_fourcc.h>

#include "a31_display.h"
#include "disp_session.h"

/* mtkfb.h of the stock kernel */
#define MTKFB_SET_AOD_POWER_MODE	_IOW('O', 28, unsigned int)

#define LAYERS		4	/* DISP_HW_MAX_LAYER of the stock kernel */
#define QUERY_LAYERS	0x300	/* limit of the stock kernel */
#define FRAME_NS	(NSEC_PER_SEC / 60)
#define LOGGED_FRAMES	5

/* A buffer that the library prepared. Its fence tells the library when it is free again. */
struct a31_buffer {
	struct dma_fence fence;	/* must be the first member, see dma_fence_free() */
	struct list_head list;
	struct dma_buf *dmabuf;	/* NULL if the library gave none */
	u32 frame;		/* the last present fence before this buffer */
};

struct a31_timeline {
	struct list_head buffers;	/* ordered by number */
	u64 context;
	u32 last;
};

struct a31_image {
	struct sg_table *table;
	size_t start;		/* of the first pixel */
	size_t pitch;
	unsigned int x, y, width, height;
};

static bool enable;
module_param(enable, bool, 0400);
MODULE_PARM_DESC(enable, "Create the display devices of the stock kernel");

static DEFINE_MUTEX(a31_lock);		/* everything below */
static struct a31_timeline a31_layers[LAYERS];
static struct a31_timeline a31_present;
static bool a31_blank;
static unsigned int a31_frames;

static DEFINE_SPINLOCK(a31_fence_lock);
static struct platform_device *a31_dma_device;

static const char *a31_driver_name(struct dma_fence *fence)
{
	return "a31_disp_mgr";
}

static const char *a31_timeline_name(struct dma_fence *fence)
{
	return "a31";
}

static const struct dma_fence_ops a31_fence_ops = {
	.get_driver_name = a31_driver_name,
	.get_timeline_name = a31_timeline_name,
};

static bool a31_primary(unsigned int session)
{
	return DISP_SESSION_TYPE(session) == DISP_SESSION_PRIMARY;
}

/*
 * Adds a buffer to the timeline. Returns the number of a new file descriptor for its fence
 * and stores the file. The caller installs it. Takes over the reference to the dmabuf.
 */
static int a31_add(struct a31_timeline *timeline, struct dma_buf *dmabuf, struct file **file)
{
	struct a31_buffer *buffer = kzalloc(sizeof(*buffer), GFP_KERNEL);
	struct sync_file *sync;
	int fd = -ENOMEM;

	if (!buffer)
		goto put_dmabuf;
	fd = get_unused_fd_flags(O_CLOEXEC);
	if (fd < 0)
		goto free_buffer;
	dma_fence_init(&buffer->fence, &a31_fence_ops, &a31_fence_lock, timeline->context,
		       timeline->last + 1);
	sync = sync_file_create(&buffer->fence);
	if (!sync) {
		put_unused_fd(fd);
		dma_fence_put(&buffer->fence);
		fd = -ENOMEM;
		goto put_dmabuf;
	}
	timeline->last++;
	buffer->dmabuf = dmabuf;
	buffer->frame = a31_present.last;
	list_add_tail(&buffer->list, &timeline->buffers);
	*file = sync->file;
	return fd;

free_buffer:
	kfree(buffer);
put_dmabuf:
	if (dmabuf)
		dma_buf_put(dmabuf);
	return fd;
}

/*
 * SurfaceFlinger learns the rhythm of the screen from the times of the present fences. They must
 * lie on the same 60 Hz grid as a31_wait_vsync(), or it keeps losing the rhythm and shows images
 * late. The other fences keep the real time.
 */
static ktime_t a31_signal_time(const struct dma_fence *fence)
{
	u64 now = ktime_get_ns();

	if (fence->context != a31_present.context)
		return ns_to_ktime(now);
	return ns_to_ktime(div64_u64(now, FRAME_NS) * FRAME_NS);
}

static void a31_release(struct a31_buffer *buffer)
{
	list_del(&buffer->list);
	if (buffer->dmabuf)
		dma_buf_put(buffer->dmabuf);
	dma_fence_signal_timestamp(&buffer->fence, a31_signal_time(&buffer->fence));
	dma_fence_put(&buffer->fence);
}

/* Releases the buffers before this number. */
static void a31_release_before(struct a31_timeline *timeline, u32 number)
{
	struct a31_buffer *buffer, *next;

	list_for_each_entry_safe(buffer, next, &timeline->buffers, list)
		if ((s32)((u32)buffer->fence.seqno - number) < 0)
			a31_release(buffer);
}

/* Releases the buffers that belong to this frame or an older one. */
static void a31_release_frame(struct a31_timeline *timeline, u32 frame)
{
	struct a31_buffer *buffer, *next;

	list_for_each_entry_safe(buffer, next, &timeline->buffers, list)
		if ((s32)(buffer->frame - frame) < 0)
			a31_release(buffer);
}

static void a31_release_all(void)
{
	unsigned int i;

	for (i = 0; i < LAYERS; i++)
		a31_release_before(&a31_layers[i], a31_layers[i].last + 1);
	a31_release_before(&a31_present, a31_present.last + 1);
}

static struct a31_buffer *a31_find(struct a31_timeline *timeline, u32 number)
{
	struct a31_buffer *buffer;

	list_for_each_entry(buffer, &timeline->buffers, list)
		if ((u32)buffer->fence.seqno == number)
			return buffer;
	return NULL;
}

static void a31_draw_image(void *screen, unsigned int pitch, const void *data)
{
	const struct a31_image *image = data;
	struct scatterlist *sg = image->table->sgl;
	size_t sg_start = 0;
	unsigned int row;

	if (image->width != A31_WIDTH || image->height != A31_HEIGHT)
		memset(screen, 0, (size_t)pitch * A31_HEIGHT);
	screen += image->y * pitch + image->x * 4;
	for (row = 0; row < image->height; row++, screen += pitch) {
		size_t from = image->start + row * image->pitch;
		size_t left = image->width * 4;
		void *to = screen;

		while (left) {
			size_t offset, part;

			while (from >= sg_start + sg->length) {
				sg_start += sg->length;
				sg = sg_next(sg);
			}
			offset = from - sg_start;
			part = min_t(size_t, left, sg->length - offset);
			memcpy(to, sg_virt(sg) + offset, part);
			to += part;
			from += part;
			left -= part;
		}
	}
}

static void a31_draw_black(void *screen, unsigned int pitch, const void *data)
{
	memset(screen, 0, (size_t)pitch * A31_HEIGHT);
}

static u32 a31_fourcc(enum DISP_FORMAT format)
{
	/* The stock names give the order in memory, the DRM names the order in a register. */
	switch (format) {
	case DISP_FORMAT_RGBA8888:
	case DISP_FORMAT_RGBX8888:
	case DISP_FORMAT_PRGBA8888:
		return DRM_FORMAT_XBGR8888;
	case DISP_FORMAT_BGRA8888:
	case DISP_FORMAT_BGRX8888:
	case DISP_FORMAT_PBGRA8888:
		return DRM_FORMAT_XRGB8888;
	default:
		return 0;
	}
}

/* Checks the numbers from the library, so that no pixel is outside the buffer or the screen. */
static int a31_place(const struct disp_input_config *layer, size_t size, struct a31_image *image)
{
	size_t end;

	if (layer->tgt_offset_x >= A31_WIDTH || layer->tgt_offset_y >= A31_HEIGHT)
		return -EINVAL;
	image->x = layer->tgt_offset_x;
	image->y = layer->tgt_offset_y;
	image->width = min_t(unsigned int, layer->src_width, A31_WIDTH - image->x);
	image->height = min_t(unsigned int, layer->src_height, A31_HEIGHT - image->y);
	image->pitch = layer->src_pitch * 4UL;
	image->start = layer->src_offset_y * image->pitch + layer->src_offset_x * 4UL;
	if (!image->width || !image->height ||
	    layer->src_offset_x + image->width > layer->src_pitch)
		return -EINVAL;
	end = image->start + (image->height - 1) * image->pitch + image->width * 4UL;
	return end > size ? -EINVAL : 0;
}

/*
 * The GPU writes to memory without the CPU caches. Reading an uncached mapping would take most
 * of the frame time, so this drops old cache lines and reads through the cached linear map.
 */
static int a31_show(const struct disp_input_config *layer, struct dma_buf *dmabuf)
{
	struct device *dev = &a31_dma_device->dev;
	struct dma_buf_attachment *attachment;
	u32 fourcc = a31_fourcc(layer->src_fmt);
	struct a31_image image;
	int ret;

	if (!fourcc || layer->compress)
		return -EOPNOTSUPP;
	ret = a31_place(layer, dmabuf->size, &image);
	if (ret)
		return ret;
	attachment = dma_buf_attach(dmabuf, dev);
	if (IS_ERR(attachment))
		return PTR_ERR(attachment);
	attachment->dma_map_attrs |= DMA_ATTR_SKIP_CPU_SYNC;
	image.table = dma_buf_map_attachment_unlocked(attachment, DMA_BIDIRECTIONAL);
	if (IS_ERR(image.table)) {
		ret = PTR_ERR(image.table);
		goto detach;
	}
	dma_sync_sgtable_for_device(dev, image.table, DMA_TO_DEVICE);
	dma_sync_sgtable_for_cpu(dev, image.table, DMA_FROM_DEVICE);
	ret = a31_display_present(fourcc, a31_draw_image, &image);
	dma_buf_unmap_attachment_unlocked(attachment, image.table, DMA_BIDIRECTIONAL);
detach:
	dma_buf_detach(dmabuf, attachment);
	return ret;
}

static void a31_wait_fence(int fd)
{
	struct dma_fence *fence = fd < 0 ? NULL : sync_file_get_fence(fd);

	if (!fence)
		return;
	if (dma_fence_wait_timeout(fence, false, HZ) <= 0)
		pr_err_ratelimited("the image was not finished after 1 s\n");
	dma_fence_put(fence);
}

static int a31_frame_config(void __user *user)
{
	struct disp_input_config *shown = NULL;
	struct disp_frame_cfg_t *config;
	struct dma_buf *dmabuf = NULL;
	struct a31_buffer *buffer;
	unsigned int i, enabled = 0;
	u64 start;
	int ret = 0;

	config = memdup_user(user, sizeof(*config));
	if (IS_ERR(config))
		return PTR_ERR(config);
	if (!a31_primary(config->session_id) || config->input_layer_num > LAYERS) {
		ret = -EINVAL;
		goto free;
	}
	for (i = 0; i < config->input_layer_num; i++) {
		struct disp_input_config *layer = &config->input_cfg[i];

		if (layer->layer_id >= LAYERS) {
			ret = -EINVAL;
			goto free;
		}
		if (!layer->layer_enable)
			continue;
		enabled |= BIT(layer->layer_id);
		if (layer->buffer_source == DISP_BUFFER_ION && !shown)
			shown = layer;
		else
			pr_warn_ratelimited("layer %u is not shown: source %d format %x\n",
					    layer->layer_id, layer->buffer_source, layer->src_fmt);
	}

	/* Wait without the lock, so that the library can prepare the next frame. */
	if (shown)
		a31_wait_fence(shown->src_fence_fd);
	mutex_lock(&a31_lock);
	if (shown) {
		buffer = a31_find(&a31_layers[shown->layer_id], shown->next_buff_idx);
		if (buffer && buffer->dmabuf) {
			dmabuf = buffer->dmabuf;
			get_dma_buf(dmabuf);
		}
	}
	start = ktime_get_ns();
	if (dmabuf && !a31_blank) {
		ret = a31_show(shown, dmabuf);
		if (ret || a31_frames < LOGGED_FRAMES)
			pr_info_ratelimited("frame %u: %ux%u pitch %u format %x: %d, %llu us\n",
					    a31_frames, shown->src_width, shown->src_height,
					    shown->src_pitch, shown->src_fmt, ret,
					    div_u64(ktime_get_ns() - start, NSEC_PER_USEC));
		a31_frames++;
	} else if (!a31_blank) {
		pr_info_ratelimited("frame without an image, %u layers\n",
				    config->input_layer_num);
	}

	/* A buffer stays taken until its layer shows a newer one or is turned off. */
	for (i = 0; i < config->input_layer_num; i++)
		if (config->input_cfg[i].layer_enable)
			a31_release_before(&a31_layers[config->input_cfg[i].layer_id],
					   config->input_cfg[i].next_buff_idx);
	for (i = 0; i < LAYERS; i++)
		if (!(enabled & BIT(i)))
			a31_release_frame(&a31_layers[i],
					  config->present_fence_idx ?: a31_present.last + 1);
	if (config->present_fence_idx)
		a31_release_before(&a31_present, config->present_fence_idx + 1);
	mutex_unlock(&a31_lock);
	if (dmabuf)
		dma_buf_put(dmabuf);
	/* The stock kernel does not report a frame that it could not show. */
	ret = 0;
free:
	kfree(config);
	return ret;
}

static int a31_prepare_buffer(struct file *owner, void __user *user)
{
	struct disp_buffer_info info;
	struct dma_buf *dmabuf = NULL;
	struct file *file = NULL;
	int fd = -1;

	if (copy_from_user(&info, user, sizeof(info)))
		return -EFAULT;
	info.index = 0;
	info.fence_fd = -1;
	info.interface_index = 0;
	info.interface_fence_fd = -1;
	mutex_lock(&a31_lock);
	if (a31_primary(info.session_id) && info.layer_en && info.layer_id < LAYERS) {
		if (info.ion_fd >= 0 && info.ion_fd != DISP_NO_ION_FD)
			dmabuf = dma_buf_get(info.ion_fd);
		if (IS_ERR(dmabuf)) {
			pr_err_ratelimited("layer %u: fd %d is not a buffer\n", info.layer_id,
					   info.ion_fd);
			dmabuf = NULL;
		}
		fd = a31_add(&a31_layers[info.layer_id], dmabuf, &file);
		if (fd >= 0) {
			info.fence_fd = fd;
			info.index = a31_layers[info.layer_id].last;
			owner->private_data = owner;
		}
	}
	mutex_unlock(&a31_lock);
	if (copy_to_user(user, &info, sizeof(info))) {
		if (file) {
			put_unused_fd(fd);
			fput(file);
		}
		return -EFAULT;
	}
	if (file)
		fd_install(fd, file);
	return 0;
}

static int a31_present_fence(struct file *owner, void __user *user)
{
	struct disp_present_fence info;
	struct file *file = NULL;
	int fd = -1;

	if (copy_from_user(&info, user, sizeof(info)))
		return -EFAULT;
	info.present_fence_fd = -1;
	info.present_fence_index = 0;
	if (a31_primary(info.session_id)) {
		mutex_lock(&a31_lock);
		fd = a31_add(&a31_present, NULL, &file);
		if (fd >= 0) {
			info.present_fence_fd = fd;
			info.present_fence_index = a31_present.last;
			owner->private_data = owner;
		}
		mutex_unlock(&a31_lock);
		if (fd < 0)
			return fd;
	}
	if (copy_to_user(user, &info, sizeof(info))) {
		if (file) {
			put_unused_fd(fd);
			fput(file);
		}
		return -EFAULT;
	}
	if (file)
		fd_install(fd, file);
	return 0;
}

/* Every layer goes to the GPU. The library then shows one image, in hardware layer 0. */
static int a31_query_layers(void __user *user)
{
	struct disp_layer_info info;
	unsigned int display;
	int i;

	if (copy_from_user(&info, user, sizeof(info)))
		return -EFAULT;
	for (display = 0; display < 2; display++) {
		struct layer_config __user *layers = (void __user *)info.input_config[display];

		if (info.layer_num[display] < 0 || info.layer_num[display] > QUERY_LAYERS)
			return -EINVAL;
		if (!info.layer_num[display])
			continue;
		for (i = 0; i < info.layer_num[display]; i++)
			if (put_user(0, &layers[i].ovl_id) ||
			    put_user(-1, &layers[i].ext_sel_layer))
				return -EFAULT;
		info.gles_head[display] = 0;
		info.gles_tail[display] = info.layer_num[display] - 1;
	}
	info.hrt_num = 0;
	return copy_to_user(user, &info, sizeof(info)) ? -EFAULT : 0;
}

static int a31_session(void __user *user, bool create)
{
	struct disp_session_config config;

	if (copy_from_user(&config, user, sizeof(config)))
		return -EFAULT;
	if (!create)
		return a31_primary(config.session_id) ? 0 : -EINVAL;
	if (config.type != DISP_SESSION_PRIMARY)
		return -EINVAL;
	config.session_id = MAKE_DISP_SESSION(config.type, config.device_id);
	return copy_to_user(user, &config, sizeof(config)) ? -EFAULT : 0;
}

static int a31_session_info(void __user *user)
{
	struct disp_session_info info;
	unsigned int session;

	if (copy_from_user(&info, user, sizeof(info)))
		return -EFAULT;
	session = info.session_id;
	if (!a31_primary(session))
		return -EINVAL;
	info = (struct disp_session_info){
		.session_id = session,
		.maxLayerNum = LAYERS,
		.isHwVsyncAvailable = 1,
		.displayType = DISP_IF_TYPE_DSI0,
		.displayWidth = A31_WIDTH,
		.displayHeight = A31_HEIGHT,
		.displayFormat = DISP_IF_FORMAT_RGB888,
		.displayMode = DISP_IF_MODE_COMMAND,
		.vsyncFPS = 6000,
		.physicalWidth = 67,
		.physicalHeight = 148,
		.physicalWidthUm = 67000,
		.physicalHeightUm = 148000,
		.isConnected = 1,
		.updateFPS = 6000,
		.is_updateFPS_stable = 1,
	};
	return copy_to_user(user, &info, sizeof(info)) ? -EFAULT : 0;
}

static int a31_caps(void __user *user)
{
	/* With DISP_FEATURE_HRT the library asks a31_query_layers() before each frame. */
	const struct disp_caps_info caps = {
		.output_mode = DISP_OUTPUT_CAP_DIRECT_LINK,
		.output_pass = DISP_OUTPUT_CAP_SINGLE_PASS,
		.max_layer_num = LAYERS,
		.disp_feature = DISP_FEATURE_HRT,
		.is_support_frame_cfg_ioctl = 1,
	};

	return copy_to_user(user, &caps, sizeof(caps)) ? -EFAULT : 0;
}

static int a31_wait_vsync(void __user *user)
{
	struct disp_session_vsync_config config;
	u64 next = (div64_u64(ktime_get_ns(), FRAME_NS) + 1) * FRAME_NS;
	ktime_t time = ns_to_ktime(next);

	if (copy_from_user(&config, user, sizeof(config)))
		return -EFAULT;
	set_current_state(TASK_INTERRUPTIBLE);
	if (schedule_hrtimeout_range(&time, 100 * NSEC_PER_USEC, HRTIMER_MODE_ABS))
		return -EINTR;
	config.vsync_ts = next;
	config.vsync_cnt++;
	config.lcm_fps = 60;
	return copy_to_user(user, &config, sizeof(config)) ? -EFAULT : 0;
}

static long a31_mgr_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	void __user *user = (void __user *)arg;

	switch (cmd) {
	case DISP_IOCTL_CREATE_SESSION:
		return a31_session(user, true);
	case DISP_IOCTL_DESTROY_SESSION:
		return a31_session(user, false);
	case DISP_IOCTL_GET_SESSION_INFO:
		return a31_session_info(user);
	case DISP_IOCTL_GET_DISPLAY_CAPS:
		return a31_caps(user);
	case DISP_IOCTL_QUERY_VALID_LAYER:
		return a31_query_layers(user);
	case DISP_IOCTL_PREPARE_INPUT_BUFFER:
		return a31_prepare_buffer(file, user);
	case DISP_IOCTL_GET_PRESENT_FENCE:
		return a31_present_fence(file, user);
	case DISP_IOCTL_FRAME_CONFIG:
		return a31_frame_config(user);
	case DISP_IOCTL_WAIT_FOR_VSYNC:
		return a31_wait_vsync(user);
	case DISP_IOCTL_GET_VSYNC_FPS:
		return put_user(60, (int __user *)user);
	case DISP_IOCTL_SET_SESSION_MODE:
	case DISP_IOCTL_SET_SCENARIO:
	case DISP_IOCTL_WAIT_ALL_JOBS_DONE:
		/* There is one mode, and FRAME_CONFIG returns when its work is done. */
		return 0;
	default:
		pr_info_ratelimited("command %u from %s is not supported\n", _IOC_NR(cmd),
				    current->comm);
		return -ENOTTY;
	}
}

static int a31_mgr_open(struct inode *inode, struct file *file)
{
	/* Set when this file prepares a buffer. */
	file->private_data = NULL;
	return 0;
}

/* Do not leave other programs waiting for the fences of a library that ended. */
static int a31_mgr_release(struct inode *inode, struct file *file)
{
	if (!file->private_data)
		return 0;
	mutex_lock(&a31_lock);
	a31_release_all();
	mutex_unlock(&a31_lock);
	return 0;
}

static const struct file_operations a31_mgr_fops = {
	.owner = THIS_MODULE,
	.open = a31_mgr_open,
	.release = a31_mgr_release,
	.unlocked_ioctl = a31_mgr_ioctl,
};

static struct miscdevice a31_mgr = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = DISP_SESSION_DEVICE,
	.fops = &a31_mgr_fops,
};

/* The panel stays on. Black pixels of this panel give no light. */
static int a31_set_blank(unsigned long mode)
{
	int ret = 0;

	if (mode > FB_BLANK_POWERDOWN)
		return -EINVAL;
	mutex_lock(&a31_lock);
	a31_blank = mode == FB_BLANK_POWERDOWN;
	if (a31_blank)
		ret = a31_display_present(DRM_FORMAT_XRGB8888, a31_draw_black, NULL);
	mutex_unlock(&a31_lock);
	pr_info("screen %s: %d\n", mode == FB_BLANK_POWERDOWN ? "off" : "on", ret);
	return ret;
}

static long a31_fb_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	switch (cmd) {
	case FBIOBLANK:
		return a31_set_blank(arg);
	case MTKFB_SET_AOD_POWER_MODE:
		return 0;
	default:
		pr_info_ratelimited("fb0 command %x from %s is not supported\n", cmd,
				    current->comm);
		return -ENOTTY;
	}
}

static const struct file_operations a31_fb_fops = {
	.owner = THIS_MODULE,
	.unlocked_ioctl = a31_fb_ioctl,
};

/* Android puts the devices of the class "graphics" in /dev/graphics. */
static int a31_add_fb(void)
{
	static struct cdev cdev;
	struct class *class;
	struct device *dev;
	dev_t number;
	int ret;

	class = class_create("graphics");
	if (IS_ERR(class))
		return PTR_ERR(class);
	ret = alloc_chrdev_region(&number, 0, 1, "fb");
	if (ret)
		goto destroy_class;
	cdev_init(&cdev, &a31_fb_fops);
	ret = cdev_add(&cdev, number, 1);
	if (ret)
		goto unregister;
	dev = device_create(class, NULL, number, NULL, "fb0");
	if (!IS_ERR(dev))
		return 0;
	ret = PTR_ERR(dev);
	cdev_del(&cdev);
unregister:
	unregister_chrdev_region(number, 1);
destroy_class:
	class_destroy(class);
	return ret;
}

static int __init a31_mgr_init(void)
{
	unsigned int i;
	int ret;

	if (!enable)
		return 0;
	for (i = 0; i < LAYERS; i++) {
		INIT_LIST_HEAD(&a31_layers[i].buffers);
		a31_layers[i].context = dma_fence_context_alloc(1);
	}
	INIT_LIST_HEAD(&a31_present.buffers);
	a31_present.context = dma_fence_context_alloc(1);

	a31_dma_device = platform_device_register_simple("a31-disp-mgr", PLATFORM_DEVID_NONE,
							 NULL, 0);
	if (IS_ERR(a31_dma_device))
		return PTR_ERR(a31_dma_device);
	ret = dma_coerce_mask_and_coherent(&a31_dma_device->dev, DMA_BIT_MASK(64));
	if (!ret)
		ret = misc_register(&a31_mgr);
	if (ret) {
		platform_device_unregister(a31_dma_device);
		return ret;
	}
	ret = a31_add_fb();
	pr_info("/dev/%s is ready, fb0: %d\n", DISP_SESSION_DEVICE, ret);
	return 0;
}
late_initcall(a31_mgr_init);

MODULE_IMPORT_NS(DMA_BUF);
MODULE_LICENSE("GPL");
