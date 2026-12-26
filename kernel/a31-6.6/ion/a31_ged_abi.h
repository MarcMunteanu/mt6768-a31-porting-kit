/* SPDX-License-Identifier: GPL-2.0 */
/* The interface of /proc/ged in the stock 4.14 kernel, as far as a31_ged.c uses it. */
#ifndef _A31_GED_ABI_H_
#define _A31_GED_ABI_H_

#include <linux/build_bug.h>
#include <linux/types.h>

#define GED_MAGIC		'g'
#define GED_OK			0
#define GED_ERROR_FAIL		1
#define GE_ALLOC_STRUCT_NUM	18

#define GED_BRIDGE_COMMAND_LOG_BUF_GET                  0
#define GED_BRIDGE_COMMAND_LOG_BUF_WRITE                1
#define GED_BRIDGE_COMMAND_LOG_BUF_RESET                2
#define GED_BRIDGE_COMMAND_BOOST_GPU_FREQ               3
#define GED_BRIDGE_COMMAND_MONITOR_3D_FENCE             4
#define GED_BRIDGE_COMMAND_QUERY_INFO                   5
#define GED_BRIDGE_COMMAND_NOTIFY_VSYNC                 6
#define GED_BRIDGE_COMMAND_DVFS_PROBE                   7
#define GED_BRIDGE_COMMAND_DVFS_UM_RETURN               8
#define GED_BRIDGE_COMMAND_EVENT_NOTIFY                 9
#define GED_BRIDGE_COMMAND_WAIT_HW_VSYNC                10
#define GED_BRIDGE_COMMAND_QUERY_TARGET_FPS             11
#define GED_BRIDGE_COMMAND_VSYNC_WAIT                   12
#define GED_BRIDGE_COMMAND_GPU_HINT_TO_CPU              13
#define GED_BRIDGE_COMMAND_HINT_FORCE_MDP               14
#define GED_BRIDGE_COMMAND_QUERY_DVFS_FREQ_PRED         15
#define GED_BRIDGE_COMMAND_QUERY_GPU_DVFS_INFO          16
#define GED_BRIDGE_COMMAND_GE_ALLOC                     100
#define GED_BRIDGE_COMMAND_GE_GET                       101
#define GED_BRIDGE_COMMAND_GE_SET                       102
#define GED_BRIDGE_COMMAND_GPU_TIMESTAMP                103
#define GED_BRIDGE_COMMAND_TARGET_FPS                   104
#define GED_BRIDGE_COMMAND_GE_INFO                      105
#define GED_BRIDGE_COMMAND_GPU_TUNER_STATUS             106

struct ged_package {
	u32 command;
	s32 size;
	u64 in;
	s32 in_size;
	u64 out;
	s32 out_size;
};
static_assert(sizeof(struct ged_package) == 40);

struct ged_package_32 {
	u32 command;
	s32 size;
	u32 in;
	s32 in_size;
	u32 out;
	s32 out_size;
};
static_assert(sizeof(struct ged_package_32) == 24);

/* One command, after the 32-bit and 64-bit packages are read. */
struct ged_call {
	void __user *in;
	void __user *out;
	s32 in_size;
	s32 out_size;
};

struct ged_alloc_out {
	s32 fd;
	s32 error;
};

/* GE_GET answers with the error and then the data. GE_SET has the data after this. */
struct ged_access_in {
	s32 fd;
	u32 region;
	u32 offset;
	u32 size;
};

struct ged_info_out {
	u64 id;
	s32 error;
};
static_assert(sizeof(struct ged_info_out) == 16);

#endif
