/* SPDX-License-Identifier: GPL-2.0 */
/*
 * The /dev/ion interface of the stock 4.14 kernel: drivers/staging/android/uapi/ion.h and
 * drivers/staging/android/ion/mtk/ion_drv.h, only the parts that programs can reach. The
 * compat_ structures are the layouts of 32-bit programs.
 */
#ifndef _A31_ION_ABI_H_
#define _A31_ION_ABI_H_

#include <linux/compat.h>
#include <linux/ioctl.h>
#include <linux/types.h>

#define ION_FLAG_CACHED		1

#define ION_HEAP_SYSTEM		0
#define ION_HEAP_RBIN		5
#define ION_HEAP_MULTIMEDIA	10
#define ION_HEAP_CAMERA		12

struct ion_allocation_data {
	size_t len;
	size_t align;
	unsigned int heap_id_mask;
	unsigned int flags;
	int handle;
};

struct compat_ion_allocation_data {
	compat_size_t len;
	compat_size_t align;
	compat_uint_t heap_id_mask;
	compat_uint_t flags;
	compat_int_t handle;
};

struct ion_fd_data {
	int handle;
	int fd;
};

struct ion_handle_data {
	int handle;
};

struct ion_custom_data {
	unsigned int cmd;
	unsigned long arg;
};

struct compat_ion_custom_data {
	compat_uint_t cmd;
	compat_ulong_t arg;
};

struct ion_heap_data {
	char name[32];
	__u32 type;
	__u32 heap_id;
	__u32 reserved[3];
};

struct ion_heap_query {
	__u32 cnt;
	__u32 reserved0;
	__u64 heaps;
	__u32 reserved1;
	__u32 reserved2;
};

#define ION_IOC_ALLOC		_IOWR('I', 0, struct ion_allocation_data)
#define ION_IOC_FREE		_IOWR('I', 1, struct ion_handle_data)
#define ION_IOC_MAP		_IOWR('I', 2, struct ion_fd_data)
#define ION_IOC_SHARE		_IOWR('I', 4, struct ion_fd_data)
#define ION_IOC_IMPORT		_IOWR('I', 5, struct ion_fd_data)
#define ION_IOC_CUSTOM		_IOWR('I', 6, struct ion_custom_data)
#define ION_IOC_SYNC		_IOWR('I', 7, struct ion_fd_data)
#define ION_IOC_HEAP_QUERY	_IOWR('I', 8, struct ion_heap_query)
#define COMPAT_ION_IOC_ALLOC	_IOWR('I', 0, struct compat_ion_allocation_data)
#define COMPAT_ION_IOC_CUSTOM	_IOWR('I', 6, struct compat_ion_custom_data)

/* ion_custom_data.cmd */
#define ION_CMD_SYSTEM		0
#define ION_CMD_MULTIMEDIA	1

enum ion_sys_cmd {
	ION_SYS_CACHE_SYNC,
	ION_SYS_GET_PHYS,
	ION_SYS_GET_CLIENT,
	ION_SYS_SET_HANDLE_BACKTRACE,
	ION_SYS_SET_CLIENT_NAME,
	ION_SYS_DMA_OP,
	ION_SYS_GET_IOVA,
};

enum ion_mm_cmd {
	ION_MM_CONFIG_BUFFER,
	ION_MM_SET_DEBUG_INFO,
	ION_MM_GET_DEBUG_INFO,
	ION_MM_SET_SF_BUF_INFO,
	ION_MM_GET_SF_BUF_INFO,
	ION_MM_CONFIG_BUFFER_EXT,
	ION_MM_ACQ_CACHE_POOL,
	ION_MM_QRY_CACHE_POOL,
	ION_MM_GET_IOVA,
	ION_MM_GET_IOVA_EXT,
};

/* The stock structures hold the handle in a union with a kernel pointer. */
#define ION_HANDLE union { int handle; __u64 unused; }

struct ion_sys_data {
	__u32 sys_cmd;
	union {
		struct {
			ION_HANDLE;
			__u64 va;
			__u32 size;
			__u32 sync_type;
			__u64 iova;
		} cache_sync;
		struct {
			ION_HANDLE;
			__u64 phy_addr;
			__u64 len;
		} phys;
		char client_name[48];
	};
};

struct compat_ion_sys_data {
	compat_uint_t sys_cmd;
	union {
		struct {
			compat_int_t handle;
			compat_uptr_t va;
			compat_size_t size;
			compat_uint_t sync_type;
			compat_u64 iova;
		} cache_sync;
		struct {
			compat_int_t handle;
			compat_uint_t phy_addr;
			compat_size_t len;
		} phys;
		char client_name[48];
	};
};

struct ion_debug_info {
	char name[48];
	__u32 value[4];
};

struct ion_mm_config {
	__s32 module_id;
	__u32 security;
	__u32 coherent;
	__u32 iova_start;
	__u32 iova_end;
};

struct ion_mm_data {
	__u32 mm_cmd;
	union {
		struct {
			ION_HANDLE;
			struct ion_mm_config config;
			__u64 phy_addr;
			__u64 len;
		} iova;
		struct {
			ION_HANDLE;
			struct ion_debug_info info;
		} debug;
		struct {
			__u64 len;
			__u64 align;
			__u32 heap_id_mask;
			__u32 flags;
			__u32 ret;
		} pool;
	};
};

struct compat_ion_mm_data {
	compat_uint_t mm_cmd;
	union {
		struct {
			compat_int_t handle;
			struct ion_mm_config config;
			compat_u64 phy_addr;
			compat_size_t len;
		} iova;
		struct {
			compat_int_t handle;
			struct ion_debug_info info;
		} debug;
		struct {
			compat_size_t len;
			compat_size_t align;
			compat_uint_t heap_id_mask;
			compat_uint_t flags;
			compat_uint_t ret;
		} pool;
	};
};

/* Sizes and offsets of the stock structures. */
static_assert(sizeof(struct ion_allocation_data) == 32);
static_assert(sizeof(struct compat_ion_allocation_data) == 20);
static_assert(offsetof(struct ion_sys_data, cache_sync.size) == 24);
static_assert(offsetof(struct ion_sys_data, cache_sync.iova) == 32);
static_assert(offsetof(struct ion_sys_data, phys.len) == 24);
static_assert(offsetof(struct ion_mm_data, iova.config) == 16);
static_assert(offsetof(struct ion_mm_data, iova.phy_addr) == 40);
static_assert(offsetof(struct ion_mm_data, debug.info.value) == 64);
static_assert(sizeof(struct ion_mm_data) == 80);

#endif
