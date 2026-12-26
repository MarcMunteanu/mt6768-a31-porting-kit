#!/usr/bin/env python3
"""Add a boot option that refuses every write to the internal storage (eMMC).

  configure KERNEL | verify KERNEL

With mmc_block.a31_readonly=1 the MMC block driver rejects writes, discards, erases and raw
commands (including RPMB) for the eMMC. All its partitions share this path. User space cannot
turn it off. The option is off by default. SD cards are not affected.
Root can also turn it on later through /sys/module/mmc_block/parameters/a31_readonly. Requests
that the driver already accepted are not stopped, so run sync first.
"""
import argparse
from pathlib import Path
if __package__:
    from .a31_66_rtc_dedup import check
else:
    from a31_66_rtc_dedup import check

OPTION = "mmc_block.a31_readonly"

QUEUE = (("static inline bool mmc_cqe_dcmd_busy(struct mmc_queue *mq)\n", """\
static bool a31_readonly;

/* User space may turn this on, never off: only a reboot does that. */
static int a31_readonly_set(const char *val, const struct kernel_param *kp)
{
	bool on;
	int ret = kstrtobool(val, &on);

	if (ret)
		return ret;
	if (!on)
		return READ_ONCE(a31_readonly) ? -EPERM : 0;
	WRITE_ONCE(a31_readonly, true);
	pr_info("A31 storage: write block is on until reboot\\n");
	return 0;
}

static const struct kernel_param_ops a31_readonly_ops = {
	.set = a31_readonly_set,
	.get = param_get_bool,
};
module_param_cb(a31_readonly, &a31_readonly_ops, &a31_readonly, 0644);
MODULE_PARM_DESC(a31_readonly, "Refuse every write to the internal storage");

bool mmc_a31_readonly(struct mmc_card *card)
{
	return READ_ONCE(a31_readonly) && mmc_card_mmc(card);
}

"""), ("\tissue_type = mmc_issue_type(mq, req);\n\n\tspin_lock_irq(&mq->lock);\n\n\tif (mq->recovery_needed", """\
	/* Writes, discards and erases. Driver commands are checked in block.c. */
	if (!blk_rq_is_passthrough(req) && op_is_write(req_op(req)) &&
	    mmc_a31_readonly(card)) {
		pr_warn_ratelimited("A31 storage: refused operation %u at sector %llu\\n",
				    (__force u32)req_op(req), (u64)blk_rq_pos(req));
		req->rq_flags |= RQF_QUIET;
		return BLK_STS_IOERR;
	}

"""))
BLOCK = (("\tswitch (mq_rq->drv_op) {\n\tcase MMC_DRV_OP_IOCTL:\n", """\
	/* A raw command could write or erase, so allow only the two status reads. */
	if (mq_rq->drv_op != MMC_DRV_OP_GET_CARD_STATUS &&
	    mq_rq->drv_op != MMC_DRV_OP_GET_EXT_CSD && mmc_a31_readonly(card)) {
		mq_rq->drv_op_result = -EPERM;
		blk_mq_end_request(req, BLK_STS_IOERR);
		return;
	}

"""), ("\tset_disk_ro(md->disk, md->read_only || default_ro);\n", """\
	if (mmc_a31_readonly(card)) {
		default_ro = true;
		pr_info("A31 storage: writes to %s are blocked until reboot\\n",
			mmc_hostname(card->host));
	}
"""))
HEADER = (("struct work_struct;\n", """\
struct mmc_card;

bool mmc_a31_readonly(struct mmc_card *card);

"""),)
FILES = {"queue.c": QUEUE, "block.c": BLOCK, "block.h": HEADER}


def transform(source, edits):
    check("a31_readonly" not in source, "storage guard is already applied")
    for anchor, new in edits:
        check(source.count(anchor) == 1, "expected one anchor: " + anchor.strip().splitlines()[0])
        source = source.replace(anchor, new + anchor)
    return source


def configure(kernel):
    folder = kernel / "drivers/mmc/core"
    results = {name: transform((folder / name).read_text(), edits) for name, edits in FILES.items()}
    for name, text in results.items():
        (folder / name).write_text(text)


def verify(kernel):
    names = {line.split()[-1] for line in (kernel / "System.map").read_text().splitlines()}
    check("mmc_a31_readonly" in names, "storage guard is not linked")
    check(OPTION.encode() in (kernel / "arch/arm64/boot/Image").read_bytes(), "storage guard option is missing")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("configure", "verify"))
    parser.add_argument("kernel", type=Path)
    args = parser.parse_args()
    (configure if args.action == "configure" else verify)(args.kernel)


if __name__ == "__main__":
    main()
