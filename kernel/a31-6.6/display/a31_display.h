/* SPDX-License-Identifier: GPL-2.0 */
/* What the display manager for Android uses of the display driver. */
#ifndef _A31_DISPLAY_H_
#define _A31_DISPLAY_H_

#include <linux/types.h>

#define A31_WIDTH	1080
#define A31_HEIGHT	2400

/* Draws into the framebuffer, which has 4 bytes per pixel and pitch bytes per row. */
typedef void (*a31_draw_fn)(void *screen, unsigned int pitch, const void *data);

/* Draw one frame and start to send it to the panel. */
int a31_display_present(u32 fourcc, a31_draw_fn draw, const void *data);

#endif
