// SPDX-License-Identifier: GPL-2.0
/*
 * A31 bring-up display: reuse the pipeline that the bootloader (LK) left on.
 *
 * The EA8076 is a command mode panel: it keeps its last image and needs one DSI
 * transfer per frame. LK has already set up the panel, DSI, mutex and overlay,
 * so this driver only copies pixels into LK's framebuffer and starts a frame,
 * with the register sequence of ddp_dsi_trigger() in Samsung's 4.14 tree.
 *
 * LK reserves room for more than one image. Android draws into the one that the panel is
 * not reading, so the copy does not have to wait for the transfer: together they took
 * 18 to 19 ms, too long for 60 frames per second. DRM (TWRP) updates parts of an image
 * and always uses the first one.
 *
 * The only panel settings that it changes are the brightness and the high
 * brightness mode, which stays off. It never powers or resets the panel. If the
 * hardware is not in the expected state it only logs that state. No TE sync or
 * sleep.
 */
#define pr_fmt(fmt) "A31 display: " fmt

#include <linux/backlight.h>
#include <linux/clk.h>
#include <linux/iopoll.h>
#include <linux/ktime.h>
#include <linux/math64.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/platform_device.h>
#include <linux/regulator/consumer.h>

#include <drm/drm_atomic.h>
#include <drm/drm_atomic_helper.h>
#include <drm/drm_atomic_state_helper.h>
#include <drm/drm_connector.h>
#include <drm/drm_crtc_helper.h>
#include <drm/drm_damage_helper.h>
#include <drm/drm_drv.h>
#include <drm/drm_format_helper.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_framebuffer.h>
#include <drm/drm_gem_atomic_helper.h>
#include <drm/drm_gem_framebuffer_helper.h>
#include <drm/drm_gem_shmem_helper.h>
#include <drm/drm_managed.h>
#include <drm/drm_modeset_helper_vtables.h>
#include <drm/drm_plane_helper.h>
#include <drm/drm_probe_helper.h>
#include <drm/drm_rect.h>

#include "a31_brightness.h"
#include "a31_display.h"

#define PWR_STATUS		0x180
#define PWR_STATUS_2ND		0x184
#define PWR_DISP		BIT(5)

#define MMSYS_MISC		0x0f0
#define MMSYS_CG_CON0		0x100
#define MMSYS_CG_CON1		0x110

#define MUTEX_COUNT		8
#define MUTEX_EN(n)		(0x20 + 0x20 * (n))
#define MUTEX_SOF(n)		(0x2c + 0x20 * (n))
#define MUTEX_MOD(n)		(0x30 + 0x20 * (n))

#define OVL_STA			0x000
#define OVL_INTSTA		0x008
#define OVL_EN			0x00c
#define OVL_ROI_SIZE		0x020
#define OVL_SRC_CON		0x02c
#define OVL_CON(n)		(0x030 + 0x20 * (n))
#define OVL_SRC_SIZE(n)		(0x038 + 0x20 * (n))
#define OVL_OFFSET(n)		(0x03c + 0x20 * (n))
#define OVL_PITCH(n)		(0x044 + 0x20 * (n))
#define OVL_RDMA_CTRL(n)	(0x0c0 + 0x20 * (n))
#define OVL_ADDR(n)		(0xf40 + 0x20 * (n))
#define OVL_LAYERS		GENMASK(3, 0)
#define OVL_CON_RGBA8888	(2 << 12)
#define OVL_CON_ARGB8888	(3 << 12)
#define OVL_CON_BYTE_SWAP	BIT(24)
#define OVL_CONST_BLEND		BIT(28)

#define DSI_START		0x000
#define DSI_INTSTA		0x00c
#define DSI_BUSY		BIT(31)
#define DSI_MODE_CTRL		0x014
#define DSI_MODE_MASK		GENMASK(1, 0)
#define DSI_CMDQ_SIZE		0x060
#define DSI_PHY_LCCON		0x104
#define LC_HS_TX_EN		BIT(0)
#define LC_ULPM_EN		BIT(1)
#define DSI_RX_DATA0		0x074
#define DSI_RACK		0x084
#define DSI_RD_RDY		(1U << 0)
#define DSI_CMD_DONE		(1U << 1)
#define DSI_CMDQ0		0x200
#define DSI_CMDQ1		0x204
#define DSI_LONG_WRITE_3	0x00033902	/* DCS long write of 3 bytes in DSI_CMDQ1 */
#define EA8076_UNLOCK		0x5a5af0
#define EA8076_LOCK		0xa5a5f0
#define EA8076_HBM_OFF		0x28531500	/* DCS short write: 0x53 = 0x28 */
#define DSI_WRITE_MEMORY	0x002c3909	/* DCS 0x2c with pixel data */

#define FRAME_TIMEOUT_US	100000
#define LOGGED_FRAMES		3
#define IMAGES			2
#define TIMED_FRAMES		600

/* Order of the reg entries in a31-lk-display.dts. */
enum { MMSYS, MUTEX, OVL0, OVL0_2L, RDMA0, DSI0, SPM, REG_COUNT };

/*
 * TWRP asks for DRM_FORMAT_BGRA8888 but draws bytes in B, G, R, A order, which
 * DRM calls ARGB8888.
 */
static bool panel_readback;
module_param(panel_readback, bool, 0400);
MODULE_PARM_DESC(panel_readback, "Opt-in stock MT6768 DCS power-mode diagnostic");

static bool bgra_is_argb = true;
module_param(bgra_is_argb, bool, 0644);
MODULE_PARM_DESC(bgra_is_argb, "Show BGRA8888 buffers as ARGB8888");

struct a31_display {
	struct drm_device drm;
	struct drm_plane plane;
	struct drm_crtc crtc;
	struct drm_encoder encoder;
	struct drm_connector connector;
	struct drm_display_mode mode;
	struct mutex dsi_lock;	/* one frame or command at a time */
	void __iomem *regs[REG_COUNT];
	struct iosys_map screen;
	phys_addr_t base;
	size_t image_size;
	unsigned int images;	/* 1 if LK reserved less than expected */
	unsigned int shown;	/* the image that the panel reads */
	unsigned int timed;	/* images copied since the last report */
	u64 copy_ns, copy_max_ns;
	unsigned int pitch;
	unsigned int ovl;
	unsigned int layer;
	unsigned int mutex;
	unsigned int frames;
	bool stuck;
};

/* Set at the end of a successful probe. */
static struct a31_display *a31_registered;

static struct a31_display *to_a31(struct drm_device *drm)
{
	return container_of(drm, struct a31_display, drm);
}

static u32 rd(struct a31_display *a31, unsigned int block, unsigned int offset)
{
	return readl(a31->regs[block] + offset);
}

static void wr(struct a31_display *a31, unsigned int block, unsigned int offset, u32 value)
{
	writel(value, a31->regs[block] + offset);
}

static void a31_log_range(struct a31_display *a31, const char *name, unsigned int block,
			  unsigned int start, unsigned int count)
{
	unsigned int i;

	for (i = 0; i < count; i += 4, start += 16)
		pr_info("%s+%03x: %08x %08x %08x %08x\n", name, start,
			rd(a31, block, start), rd(a31, block, start + 4),
			rd(a31, block, start + 8), rd(a31, block, start + 12));
}

static void a31_log_state(struct a31_display *a31, const char *when)
{
	unsigned int i, n;

	pr_info("state %s\n", when);
	pr_info("mmsys misc %08x cg %08x %08x\n", rd(a31, MMSYS, MMSYS_MISC),
		rd(a31, MMSYS, MMSYS_CG_CON0), rd(a31, MMSYS, MMSYS_CG_CON1));
	for (n = 0; n < MUTEX_COUNT; n++)
		if (rd(a31, MUTEX, MUTEX_MOD(n)))
			pr_info("mutex%u en %x sof %x mod %08x\n", n, rd(a31, MUTEX, MUTEX_EN(n)),
				rd(a31, MUTEX, MUTEX_SOF(n)), rd(a31, MUTEX, MUTEX_MOD(n)));
	for (i = OVL0; i <= OVL0_2L; i++) {
		u32 src = rd(a31, i, OVL_SRC_CON);

		pr_info("ovl%u sta %x int %x en %x roi %08x src %x\n", i - OVL0,
			rd(a31, i, OVL_STA), rd(a31, i, OVL_INTSTA), rd(a31, i, OVL_EN),
			rd(a31, i, OVL_ROI_SIZE), src);
		for (n = 0; n < 4; n++)
			if (src & BIT(n))
				pr_info("ovl%u.%u con %08x size %08x off %08x pitch %08x addr %08x\n",
					i - OVL0, n, rd(a31, i, OVL_CON(n)),
					rd(a31, i, OVL_SRC_SIZE(n)), rd(a31, i, OVL_OFFSET(n)),
					rd(a31, i, OVL_PITCH(n)), rd(a31, i, OVL_ADDR(n)));
	}
	a31_log_range(a31, "rdma", RDMA0, 0x00, 12);
	a31_log_range(a31, "dsi", DSI0, 0x00, 16);
	a31_log_range(a31, "dsi", DSI0, 0x60, 4);
	a31_log_range(a31, "dsi", DSI0, 0x100, 4);
	a31_log_range(a31, "dsi", DSI0, 0x148, 8);
}

static int a31_wait_idle(struct a31_display *a31)
{
	u32 value;

	return readl_poll_timeout(a31->regs[DSI0] + DSI_INTSTA, value, !(value & DSI_BUSY),
				  100, FRAME_TIMEOUT_US);
}

/*
 * Stock SM-A315F ddp_dsi.c DSI_dcs_read_lcm_reg_v2:
 * maximum return size, BTA DCS read, RD_RDY, RX, RACK, BUSY clear.
 * Probe-only, before DRM registration. Never reset the live LK host.
 */
static int a31_read_power_mode(struct a31_display *a31)
{
	u32 q0, q1, size, status, rx = 0;
	int ret;

	if (a31_wait_idle(a31))
		return -ETIMEDOUT;
	q0 = rd(a31, DSI0, DSI_CMDQ0);
	q1 = rd(a31, DSI0, DSI_CMDQ1);
	size = rd(a31, DSI0, DSI_CMDQ_SIZE);
	wr(a31, DSI0, DSI_INTSTA, ~(DSI_RD_RDY | DSI_CMD_DONE));
	wr(a31, DSI0, DSI_CMDQ0, 0x00013700);
	wr(a31, DSI0, DSI_CMDQ1, 0x000a0604);
	wr(a31, DSI0, DSI_CMDQ_SIZE, 2);
	wr(a31, DSI0, DSI_START, 0);
	wr(a31, DSI0, DSI_START, 1);
	ret = readl_poll_timeout(a31->regs[DSI0] + DSI_INTSTA, status,
				 status & DSI_RD_RDY, 100, FRAME_TIMEOUT_US);
	if (!ret) {
		wr(a31, DSI0, DSI_INTSTA, ~DSI_RD_RDY);
		rx = rd(a31, DSI0, DSI_RX_DATA0);
	}
	wr(a31, DSI0, DSI_RACK, rd(a31, DSI0, DSI_RACK) | BIT(0));
	if (a31_wait_idle(a31))
		return -ETIMEDOUT;
	wr(a31, DSI0, DSI_START, 0);
	wr(a31, DSI0, DSI_CMDQ0, q0);
	wr(a31, DSI0, DSI_CMDQ1, q1);
	wr(a31, DSI0, DSI_CMDQ_SIZE, size);
	if (ret)
		return ret;
	pr_info("DCS 0a raw response %08x\n", rx);
	if ((rx & 0x3f) != 0x21)
		return -EPROTO;
	pr_info("panel power mode %02x\n", (rx >> 8) & 0xff);
	return 0;
}

/* Send one packet, like DSI_set_cmdq_V3() in the 4.14 tree. */
static int a31_send_command(struct a31_display *a31, u32 header, u32 payload)
{
	u32 status;

	if (a31_wait_idle(a31))
		return -ETIMEDOUT;
	wr(a31, DSI0, DSI_INTSTA, ~DSI_CMD_DONE);
	wr(a31, DSI0, DSI_CMDQ0, header);
	if (payload)
		wr(a31, DSI0, DSI_CMDQ1, payload);
	wr(a31, DSI0, DSI_CMDQ_SIZE, payload ? 2 : 1);
	wr(a31, DSI0, DSI_START, 0);
	wr(a31, DSI0, DSI_START, 1);
	return readl_poll_timeout(a31->regs[DSI0] + DSI_INTSTA, status,
				  status & DSI_CMD_DONE && !(status & DSI_BUSY),
				  100, FRAME_TIMEOUT_US);
}

/*
 * Between the levels 0 and 255 the stock driver changes only register 0x51: the
 * ELVSS voltage, ACL and high brightness settings are the same for all of them.
 * High brightness is kept off, because the bootloader setting is not known.
 */
static int a31_backlight_update(struct backlight_device *bd)
{
	struct a31_display *a31 = bl_get_data(bd);
	unsigned int level = clamp(bd->props.brightness, 0, A31_BRIGHTNESS_MAX);
	unsigned int value = a31_brightness[level];
	int ret, lock;

	mutex_lock(&a31->dsi_lock);
	if (a31->stuck) {
		mutex_unlock(&a31->dsi_lock);
		return -EIO;
	}
	ret = a31_send_command(a31, DSI_LONG_WRITE_3, EA8076_UNLOCK);
	if (!ret)
		ret = a31_send_command(a31, EA8076_HBM_OFF, 0);
	if (!ret)
		ret = a31_send_command(a31, DSI_LONG_WRITE_3,
				       (value & 0xff) << 16 | value >> 8 << 8 | 0x51);
	/* Close the register lock also after an error. */
	lock = a31_send_command(a31, DSI_LONG_WRITE_3, EA8076_LOCK);
	mutex_unlock(&a31->dsi_lock);
	ret = ret ?: lock;
	if (ret)
		pr_err_ratelimited("brightness %u failed: %d\n", level, ret);
	else
		pr_info_ratelimited("brightness %u (%u)\n", level, value);
	return ret;
}

static const struct backlight_ops a31_backlight_ops = {
	.update_status = a31_backlight_update,
};

/* The bootloader level stays until user space sets one. TWRP looks for "panel". */
static void a31_register_backlight(struct device *dev, struct a31_display *a31)
{
	const struct backlight_properties props = {
		.type = BACKLIGHT_RAW,
		.scale = BACKLIGHT_SCALE_LINEAR,
		.max_brightness = A31_BRIGHTNESS_MAX,
		.brightness = A31_BRIGHTNESS_DEFAULT,
	};
	struct backlight_device *bd;

	bd = devm_backlight_device_register(dev, "panel", dev, a31, &a31_backlight_ops, &props);
	if (IS_ERR(bd))
		pr_err("no brightness control: %ld\n", PTR_ERR(bd));
}

static u32 a31_layer_format(u32 fourcc)
{
	switch (fourcc) {
	case DRM_FORMAT_RGBX8888:
	case DRM_FORMAT_RGBA8888:
		return OVL_CON_ARGB8888;
	case DRM_FORMAT_BGRX8888:
	case DRM_FORMAT_BGRA8888:
		return bgra_is_argb ? OVL_CON_RGBA8888 : OVL_CON_ARGB8888 | OVL_CON_BYTE_SWAP;
	case DRM_FORMAT_XBGR8888:
	case DRM_FORMAT_ABGR8888:
		return OVL_CON_RGBA8888 | OVL_CON_BYTE_SWAP;
	default:
		return OVL_CON_RGBA8888;
	}
}

/* Show only our layer: opaque, full screen, with one image of LK's framebuffer. */
static void a31_set_layer(struct a31_display *a31, u32 fourcc)
{
	unsigned int block, n;

	for (block = OVL0; block <= OVL0_2L; block++) {
		u32 src = rd(a31, block, OVL_SRC_CON);
		u32 keep = block == a31->ovl ? BIT(a31->layer) : 0;

		for (n = 0; n < 4; n++)
			if (src & BIT(n) & ~keep)
				wr(a31, block, OVL_RDMA_CTRL(n), 0);
		wr(a31, block, OVL_SRC_CON, (src & ~OVL_LAYERS) | keep);
	}
	n = a31->layer;
	wr(a31, a31->ovl, OVL_CON(n), a31_layer_format(fourcc));
	wr(a31, a31->ovl, OVL_SRC_SIZE(n), a31->mode.vdisplay << 16 | a31->mode.hdisplay);
	wr(a31, a31->ovl, OVL_OFFSET(n), 0);
	wr(a31, a31->ovl, OVL_PITCH(n), OVL_CONST_BLEND | a31->pitch);
	wr(a31, a31->ovl, OVL_ADDR(n), a31->base + a31->shown * a31->image_size);
	wr(a31, a31->ovl, OVL_RDMA_CTRL(n), 1);
}

static void a31_send_frame(struct a31_display *a31, u32 fourcc)
{
	bool log = a31->frames < LOGGED_FRAMES;

	a31_set_layer(a31, fourcc);
	wr(a31, MMSYS, MMSYS_MISC, 0x14);
	wr(a31, DSI0, DSI_CMDQ0, DSI_WRITE_MEMORY);
	wr(a31, DSI0, DSI_CMDQ_SIZE, 1);
	wr(a31, MUTEX, MUTEX_EN(a31->mutex), 1);
	wr(a31, DSI0, DSI_START, 0);
	wr(a31, DSI0, DSI_START, 1);
	a31->frames++;
	if (!log)
		return;
	if (a31_wait_idle(a31))
		a31->stuck = true;
	pr_info("frame %u %p4cc %s\n", a31->frames, &fourcc, a31->stuck ? "timed out" : "sent");
	a31_log_state(a31, "after frame");
}

/* What the copy costs, now and then: the panel could read the buffer of the GPU instead. */
static void a31_count_copy(struct a31_display *a31, u64 ns)
{
	a31->copy_ns += ns;
	a31->copy_max_ns = max(a31->copy_max_ns, ns);
	if (++a31->timed < TIMED_FRAMES)
		return;
	pr_info("copy of an image: %llu us, longest %llu us\n",
		div_u64(a31->copy_ns, TIMED_FRAMES * NSEC_PER_USEC),
		div_u64(a31->copy_max_ns, NSEC_PER_USEC));
	a31->timed = 0;
	a31->copy_ns = 0;
	a31->copy_max_ns = 0;
}

/* The previous frame must end before the framebuffer or the layer changes. */
static bool a31_ready(struct a31_display *a31)
{
	if (!a31->stuck && a31_wait_idle(a31)) {
		a31->stuck = true;
		pr_err("frame %u timed out, no more updates\n", a31->frames);
		a31_log_state(a31, "at timeout");
	}
	return !a31->stuck;
}

int a31_display_present(u32 fourcc, a31_draw_fn draw, const void *data)
{
	struct a31_display *a31 = smp_load_acquire(&a31_registered);
	unsigned int next;
	int ret = -EIO;

	if (!a31)
		return -ENODEV;
	mutex_lock(&a31->dsi_lock);
	next = (a31->shown + 1) % a31->images;
	/* The panel may still read the other image. With only one, wait before drawing. */
	if (next == a31->shown ? a31_ready(a31) : !a31->stuck) {
		u64 start = ktime_get_ns();

		draw(a31->screen.vaddr + next * a31->image_size, a31->pitch, data);
		a31_count_copy(a31, ktime_get_ns() - start);
		if (a31_ready(a31)) {
			a31->shown = next;
			a31_send_frame(a31, fourcc);
			ret = 0;
		}
	}
	mutex_unlock(&a31->dsi_lock);
	return ret;
}

static void a31_plane_update(struct drm_plane *plane, struct drm_atomic_state *state)
{
	struct drm_plane_state *new = drm_atomic_get_new_plane_state(state, plane);
	struct drm_plane_state *old = drm_atomic_get_old_plane_state(state, plane);
	struct drm_shadow_plane_state *shadow = to_drm_shadow_plane_state(new);
	struct a31_display *a31 = to_a31(plane->dev);
	struct drm_framebuffer *fb = new->fb;
	struct iosys_map dst = a31->screen;
	struct drm_rect damage;

	if (!fb || !drm_atomic_helper_damage_merged(old, new, &damage))
		return;
	if (damage.x1 < 0 || damage.y1 < 0 ||
	    damage.x2 > a31->mode.hdisplay || damage.y2 > a31->mode.vdisplay ||
	    damage.x2 > fb->width || damage.y2 > fb->height ||
	    !drm_rect_visible(&damage)) {
		pr_err_ratelimited("invalid scanout damage rectangle\n");
		return;
	}
	mutex_lock(&a31->dsi_lock);
	if (!a31_ready(a31) || drm_gem_fb_begin_cpu_access(fb, DMA_FROM_DEVICE))
		goto unlock;
	iosys_map_incr(&dst, drm_fb_clip_offset(a31->pitch, fb->format, &damage));
	drm_fb_memcpy(&dst, &a31->pitch, shadow->data, fb, &damage);
	drm_gem_fb_end_cpu_access(fb, DMA_FROM_DEVICE);
	a31->shown = 0;
	a31_send_frame(a31, fb->format->format);
unlock:
	mutex_unlock(&a31->dsi_lock);
}

static void a31_plane_disable(struct drm_plane *plane, struct drm_atomic_state *state)
{
	struct a31_display *a31 = to_a31(plane->dev);

	mutex_lock(&a31->dsi_lock);
	if (a31_ready(a31)) {
		iosys_map_memset(&a31->screen, 0, 0, a31->image_size);
		a31->shown = 0;
		a31_send_frame(a31, DRM_FORMAT_XRGB8888);
	}
	mutex_unlock(&a31->dsi_lock);
}

/* The LK scanout has no scaler or destination offset support. */
static int a31_plane_check(struct drm_plane *plane, struct drm_atomic_state *state)
{
	struct drm_plane_state *new = drm_atomic_get_new_plane_state(state, plane);
	struct drm_crtc_state *crtc;

	if (!new->crtc)
		return 0;
	crtc = drm_atomic_get_new_crtc_state(state, new->crtc);
	if (!crtc)
		return -EINVAL;
	return drm_atomic_helper_check_plane_state(new, crtc,
			DRM_PLANE_NO_SCALING, DRM_PLANE_NO_SCALING, false, true);
}

static const struct drm_plane_helper_funcs a31_plane_helper_funcs = {
	DRM_GEM_SHADOW_PLANE_HELPER_FUNCS,
	.atomic_check = a31_plane_check,
	.atomic_update = a31_plane_update,
	.atomic_disable = a31_plane_disable,
};

static const struct drm_plane_funcs a31_plane_funcs = {
	.update_plane = drm_atomic_helper_update_plane,
	.disable_plane = drm_atomic_helper_disable_plane,
	.destroy = drm_plane_cleanup,
	DRM_GEM_SHADOW_PLANE_FUNCS,
};

static enum drm_mode_status a31_crtc_mode_valid(struct drm_crtc *crtc,
						const struct drm_display_mode *mode)
{
	return drm_crtc_helper_mode_valid_fixed(crtc, mode, &to_a31(crtc->dev)->mode);
}

static const struct drm_crtc_helper_funcs a31_crtc_helper_funcs = {
	.mode_valid = a31_crtc_mode_valid,
	.atomic_check = drm_crtc_helper_atomic_check,
};

static const struct drm_crtc_funcs a31_crtc_funcs = {
	.reset = drm_atomic_helper_crtc_reset,
	.destroy = drm_crtc_cleanup,
	.set_config = drm_atomic_helper_set_config,
	.page_flip = drm_atomic_helper_page_flip,
	.atomic_duplicate_state = drm_atomic_helper_crtc_duplicate_state,
	.atomic_destroy_state = drm_atomic_helper_crtc_destroy_state,
};

static const struct drm_encoder_funcs a31_encoder_funcs = {
	.destroy = drm_encoder_cleanup,
};

static int a31_connector_get_modes(struct drm_connector *connector)
{
	return drm_connector_helper_get_modes_fixed(connector, &to_a31(connector->dev)->mode);
}

static const struct drm_connector_helper_funcs a31_connector_helper_funcs = {
	.get_modes = a31_connector_get_modes,
};

static const struct drm_connector_funcs a31_connector_funcs = {
	.reset = drm_atomic_helper_connector_reset,
	.fill_modes = drm_helper_probe_single_connector_modes,
	.destroy = drm_connector_cleanup,
	.atomic_duplicate_state = drm_atomic_helper_connector_duplicate_state,
	.atomic_destroy_state = drm_atomic_helper_connector_destroy_state,
};

static const struct drm_mode_config_funcs a31_mode_config_funcs = {
	.fb_create = drm_gem_fb_create_with_dirty,
	.atomic_check = drm_atomic_helper_check,
	.atomic_commit = drm_atomic_helper_commit,
};

static const u32 a31_formats[] = {
	DRM_FORMAT_XRGB8888, DRM_FORMAT_ARGB8888, DRM_FORMAT_XBGR8888, DRM_FORMAT_ABGR8888,
	DRM_FORMAT_BGRX8888, DRM_FORMAT_BGRA8888, DRM_FORMAT_RGBX8888, DRM_FORMAT_RGBA8888,
};

/* The stock overlay that LK merges defines these supplies, so look them up by name. */
static const char * const a31_supply_names[] = {
	"gpio_lcd_1p8_en", "gpio_lcd_3p0_en", "gpio_lcd_rst",
};

static int a31_get_supplies(struct device *dev, struct regulator **supplies)
{
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(a31_supply_names); i++) {
		int ret;

		supplies[i] = devm_regulator_get_optional(dev, a31_supply_names[i]);
		if (!IS_ERR(supplies[i]))
			continue;
		ret = PTR_ERR(supplies[i]);
		/* The fixed regulators may register later than this driver. */
		if (ret == -ENODEV)
			ret = -EPROBE_DEFER;
		return dev_err_probe(dev, ret, "no supply %s\n", a31_supply_names[i]);
	}
	return 0;
}

/* LK turned these on. Holding them stops the 30 s cleanup of unused regulators. */
static int a31_hold_supplies(struct device *dev, struct regulator **supplies)
{
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(a31_supply_names); i++) {
		int ret = regulator_enable(supplies[i]);

		if (ret)
			return dev_err_probe(dev, ret, "cannot hold %s\n", a31_supply_names[i]);
	}
	return 0;
}

static int a31_map(struct platform_device *pdev, struct a31_display *a31)
{
	struct device *dev = &pdev->dev;
	unsigned int i;

	for (i = 0; i < REG_COUNT; i++) {
		struct resource *res = platform_get_resource(pdev, IORESOURCE_MEM, i);

		/* Clock drivers map some of these blocks too, so do not request them. */
		if (!res)
			return -EINVAL;
		a31->regs[i] = devm_ioremap(dev, res->start, resource_size(res));
		if (!a31->regs[i])
			return -ENOMEM;
	}
	return 0;
}

/* Find the LK layer and check every assumption before anything is written. */
static int a31_check_hardware(struct device *dev, struct a31_display *a31)
{
	struct device_node *node;
	struct resource fb;
	unsigned int block, n;
	void *screen;
	u32 value;
	int ret;

	node = of_find_compatible_node(NULL, NULL, "mediatek,framebuffer");
	if (!node)
		return dev_err_probe(dev, -ENODEV, "LK reserved no framebuffer\n");
	ret = of_address_to_resource(node, 0, &fb);
	of_node_put(node);
	if (ret)
		return ret;

	a31_log_state(a31, "from LK");
	value = rd(a31, DSI0, DSI_PHY_LCCON);
	if (rd(a31, DSI0, DSI_MODE_CTRL) & DSI_MODE_MASK || value & LC_ULPM_EN)
		return dev_err_probe(dev, -ENODEV, "DSI is asleep or in video mode\n");
	if (a31_wait_idle(a31))
		return dev_err_probe(dev, -ENODEV, "DSI is busy\n");
	for (n = 0; n < MUTEX_COUNT; n++)
		if (rd(a31, MUTEX, MUTEX_MOD(n)))
			break;
	if (n == MUTEX_COUNT || rd(a31, MUTEX, MUTEX_SOF(n)))
		return dev_err_probe(dev, -ENODEV, "no command mode mutex\n");
	a31->mutex = n;

	for (block = OVL0; block <= OVL0_2L; block++) {
		u32 enabled = rd(a31, block, OVL_SRC_CON);

		for (n = 0; n < 4; n++) {
			u32 addr = rd(a31, block, OVL_ADDR(n));

			if (enabled & BIT(n) && addr >= fb.start && addr <= fb.end) {
				a31->ovl = block;
				a31->layer = n;
				value = rd(a31, block, OVL_ROI_SIZE);
			}
		}
	}
	if (!a31->ovl)
		return dev_err_probe(dev, -ENODEV, "no layer shows the LK framebuffer\n");

	a31->mode = (struct drm_display_mode){
		DRM_MODE_INIT(60, value & 0xffff, value >> 16, 67, 148)
	};
	a31->base = fb.start;
	a31->pitch = ALIGN(a31->mode.hdisplay, 32) * 4;
	a31->image_size = (size_t)a31->pitch * a31->mode.vdisplay;
	if (a31->mode.hdisplay != A31_WIDTH || a31->mode.vdisplay != A31_HEIGHT ||
	    resource_size(&fb) < a31->image_size)
		return dev_err_probe(dev, -ENODEV, "unexpected size %ux%u in %pR\n",
				     a31->mode.hdisplay, a31->mode.vdisplay, &fb);

	a31->images = min_t(size_t, resource_size(&fb) / a31->image_size, IMAGES);
	screen = devm_memremap(dev, a31->base, a31->images * a31->image_size, MEMREMAP_WC);
	if (IS_ERR_OR_NULL(screen))
		return screen ? PTR_ERR(screen) : -ENOMEM;
	iosys_map_set_vaddr(&a31->screen, screen);
	/* The stock driver keeps the DSI clock lane in high speed mode in command mode. */
	wr(a31, DSI0, DSI_PHY_LCCON, rd(a31, DSI0, DSI_PHY_LCCON) | LC_HS_TX_EN);
	pr_info("using ovl%u.%u mutex%u, %u images in framebuffer %pR\n", a31->ovl - OVL0,
		a31->layer, a31->mutex, a31->images, &fb);
	return 0;
}

static int a31_modeset_init(struct a31_display *a31)
{
	struct drm_device *drm = &a31->drm;
	int ret;

	ret = drmm_mode_config_init(drm);
	if (ret)
		return ret;
	drm->mode_config.min_width = a31->mode.hdisplay;
	drm->mode_config.max_width = a31->mode.hdisplay;
	drm->mode_config.min_height = a31->mode.vdisplay;
	drm->mode_config.max_height = a31->mode.vdisplay;
	drm->mode_config.preferred_depth = 24;
	drm->mode_config.funcs = &a31_mode_config_funcs;

	ret = drm_universal_plane_init(drm, &a31->plane, 0, &a31_plane_funcs, a31_formats,
				       ARRAY_SIZE(a31_formats), NULL, DRM_PLANE_TYPE_PRIMARY, NULL);
	if (ret)
		return ret;
	drm_plane_helper_add(&a31->plane, &a31_plane_helper_funcs);
	drm_plane_enable_fb_damage_clips(&a31->plane);

	ret = drm_crtc_init_with_planes(drm, &a31->crtc, &a31->plane, NULL, &a31_crtc_funcs, NULL);
	if (ret)
		return ret;
	drm_crtc_helper_add(&a31->crtc, &a31_crtc_helper_funcs);

	ret = drm_encoder_init(drm, &a31->encoder, &a31_encoder_funcs, DRM_MODE_ENCODER_DSI, NULL);
	if (ret)
		return ret;
	a31->encoder.possible_crtcs = drm_crtc_mask(&a31->crtc);

	ret = drm_connector_init(drm, &a31->connector, &a31_connector_funcs,
				 DRM_MODE_CONNECTOR_DSI);
	if (ret)
		return ret;
	drm_connector_helper_add(&a31->connector, &a31_connector_helper_funcs);
	ret = drm_connector_attach_encoder(&a31->connector, &a31->encoder);
	if (ret)
		return ret;
	drm_mode_config_reset(drm);
	return 0;
}

DEFINE_DRM_GEM_FOPS(a31_fops);

static const struct drm_driver a31_drm_driver = {
	DRM_GEM_SHMEM_DRIVER_OPS,
	.name = "a31-lk-display",
	.desc = "Galaxy A31 display set up by the bootloader",
	.date = "20261226",
	.major = 1,
	.driver_features = DRIVER_ATOMIC | DRIVER_GEM | DRIVER_MODESET,
	.fops = &a31_fops,
};

static int a31_display_probe(struct platform_device *pdev)
{
	struct regulator *supplies[ARRAY_SIZE(a31_supply_names)];
	struct device *dev = &pdev->dev;
	struct clk_bulk_data *clocks;
	struct a31_display *a31;
	int ret, count;

	a31 = devm_drm_dev_alloc(dev, &a31_drm_driver, struct a31_display, drm);
	if (IS_ERR(a31))
		return PTR_ERR(a31);
	mutex_init(&a31->dsi_lock);
	ret = a31_map(pdev, a31);
	if (ret)
		return ret;
	/* Reading an unpowered or unclocked display block would hang the bus. */
	if (!(rd(a31, SPM, PWR_STATUS) & rd(a31, SPM, PWR_STATUS_2ND) & PWR_DISP))
		return dev_err_probe(dev, -ENODEV, "display power domain is off\n");
	count = devm_clk_bulk_get_all(dev, &clocks);
	if (count <= 0)
		return dev_err_probe(dev, count ?: -EINVAL, "no clocks\n");
	ret = a31_get_supplies(dev, supplies);
	if (ret)
		return ret;
	ret = clk_bulk_prepare_enable(count, clocks);
	if (ret)
		return ret;
	/* From here on the clocks stay on, also after an error: the panel is live. */
	ret = a31_check_hardware(dev, a31);
	if (ret)
		return ret;
	if (panel_readback) {
		ret = a31_read_power_mode(a31);
		if (ret)
			return dev_err_probe(dev, ret, "panel readback failed\n");
	}
	ret = a31_modeset_init(a31);
	if (ret)
		return ret;
	ret = a31_hold_supplies(dev, supplies);
	if (ret)
		return ret;
	ret = drm_dev_register(&a31->drm, 0);
	if (ret)
		return ret;
	pr_info("registered %ux%u\n", a31->mode.hdisplay, a31->mode.vdisplay);
	a31_register_backlight(dev, a31);
	smp_store_release(&a31_registered, a31);
	return 0;
}

static const struct of_device_id a31_display_match[] = {
	{ .compatible = "luxury,a31-lk-display" },
	{ }
};

static struct platform_driver a31_display_driver = {
	.probe = a31_display_probe,
	.driver = {
		.name = "a31-lk-display",
		.of_match_table = a31_display_match,
		.suppress_bind_attrs = true,
	},
};
builtin_platform_driver(a31_display_driver);
