// SPDX-License-Identifier: GPL-2.0
/* Native MT6768 MM switch compile fixture, derived from MediaTek clock data.
 * No platform registration, clock registration, module init or default guard.
 * An actual A31 display guard and atomic regmap must be supplied before use.
 */
#include <linux/bitops.h>
#include <linux/clk-provider.h>
#include <linux/err.h>
#include <linux/module.h>
#include <linux/regmap.h>
#include <linux/spinlock.h>
#include "mm_switch.h"
#include "mm_rdma_guard.h"
#include "mm_rdma_mmio.h"

#define A31_MM_CFG 0x40
#define A31_MM_SET 0x44
#define A31_MM_CLR 0x48
#define A31_MM_UPDATE 0x004
#define A31_MM_SHIFT 16
#define A31_MM_MASK GENMASK(18, 16)
#define A31_MM_UPDATE_BIT BIT(2)

struct a31_mm_context {
    struct regmap *map;
    int (*display_guard)(void *);
    void *guard_data;
};

static int a31_mm_read(void *data, unsigned int *parent)
{
    struct a31_mm_context *ctx = data;
    unsigned int val;
    int ret = regmap_read(ctx->map, A31_MM_CFG, &val);

    if (!ret)
        *parent = (val & A31_MM_MASK) >> A31_MM_SHIFT;
    return ret;
}

static int a31_mm_clear(void *data)
{
    struct a31_mm_context *ctx = data;

    return regmap_write(ctx->map, A31_MM_CLR, A31_MM_MASK);
}

static int a31_mm_set(void *data, unsigned int parent)
{
    struct a31_mm_context *ctx = data;

    return regmap_write(ctx->map, A31_MM_SET, parent << A31_MM_SHIFT);
}

static int a31_mm_check(void *data)
{
    struct a31_mm_context *ctx = data;

    return ctx->display_guard(ctx->guard_data);
}

static int a31_mm_latch(void *data)
{
    struct a31_mm_context *ctx = data;

    return regmap_write(ctx->map, A31_MM_UPDATE, A31_MM_UPDATE_BIT);
}

static const struct a31_mm_ops mm_ops = {
    .read_parent = a31_mm_read,
    .clear_parent = a31_mm_clear,
    .set_parent = a31_mm_set,
    .check_display = a31_mm_check,
    .latch_update = a31_mm_latch,
};

/* Compile-only entry point. The eventual caller must establish that both
 * regmap and display_guard are atomic-safe, and share the TOPCKGEN lock.
 */
static int __used a31_mm_fixture_set_parent(struct a31_mm_state *state,
                                            struct regmap *map,
                                            spinlock_t *lock,
                                            int (*display_guard)(void *),
                                            void *guard_data,
                                            unsigned int parent)
{
    struct a31_mm_context ctx = { map, display_guard, guard_data };
    unsigned long flags;
    int ret;

    if (!state || IS_ERR_OR_NULL(map) || !lock || !display_guard)
        return -EINVAL;
    spin_lock_irqsave(lock, flags);
    ret = a31_mm_switch(state, &mm_ops, &ctx, parent);
    spin_unlock_irqrestore(lock, flags);
    return ret;
}
/* Compile the real guard policy with the switch, still without a device
 * binding. The caller must supply validated live display callbacks.
 */
static int __used a31_mm_fixture_guarded_set_parent(struct a31_mm_state *state,
                                                    struct regmap *map,
                                                    spinlock_t *lock,
                                                    struct a31_rdma_guard *guard,
                                                    unsigned int parent)
{
    if (!guard || !guard->ops)
        return -EINVAL;
    return a31_mm_fixture_set_parent(state, map, lock, a31_rdma_check,
                                     guard, parent);
}
/* Compile-only connection to a caller-owned RDMA0 mapping. */
static int __used a31_mm_fixture_mmio_set_parent(struct a31_mm_state *state,
                                                 struct regmap *map,
                                                 spinlock_t *lock,
                                                 struct a31_rdma_mmio *rdma,
                                                 unsigned int parent)
{
    struct a31_rdma_guard guard = { &a31_rdma_mmio_ops, rdma };

    if (!rdma)
        return -EINVAL;
    return a31_mm_fixture_guarded_set_parent(state, map, lock, &guard, parent);
}
MODULE_LICENSE("GPL");
