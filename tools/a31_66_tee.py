#!/usr/bin/env python3
"""Port the stock Trustonic 410 kernel driver to Linux 6.6.

  configure KERNEL A31_STOCK | verify KERNEL

The secure world of the A31 speaks MCI 1.7. The drivers of the 6.6 vendor tree need MCI 1.8 or later,
so the stock 4.14 driver is the only one that matches. Every edit below must match the pinned stock
source exactly. A successful build says nothing about the secure world on a phone.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

SOURCE = "drivers/misc/mediatek/gud/410/MobiCoreDriver"
TARGET = "drivers/misc/a31_tee"
OBJECTS = "admin client clientlib clock fastcall iwp logging main mcp mmu nq session teeclientapi user".split()

MAKEFILE = f"""# Trustonic 410 driver of the stock A31 kernel, ported by tools/a31_66_tee.py
obj-$(CONFIG_A31_TRUSTONIC_TEE) += a31_tee.o
a31_tee-y := {' '.join(name + '.o' for name in OBJECTS)}
ccflags-y += -DNDEBUG -I$(srctree)/$(src)
"""
KCONFIG = """config A31_TRUSTONIC_TEE
	bool "Galaxy A31 Trustonic secure world driver"
	depends on ARM64 && OF && CRYPTO_SHA1=y && DMA_SHARED_BUFFER

"""

PIN = """static inline long gup_local(struct mm_struct *mm, uintptr_t start,
			     unsigned long nr_pages, int write,
			     struct page **pages)
{
	/* The secure world keeps these pages: long-term pins also move them out of CMA */
	return pin_user_pages_remote(mm, start, nr_pages,
				     FOLL_LONGTERM | (write ? FOLL_WRITE : 0),
				     pages, NULL);
}
"""
SG_PAGES = """			unsigned long first = chunk * PTE_ENTRIES_MAX;
			unsigned long n = 0;

			sg_miter_start(&miter, mmu->sgt->sgl,
				       mmu->sgt->orig_nents,
				       SG_MITER_FROM_SG);
			while (sg_miter_next(&miter)) {
				/* pages[] holds one chunk only */
				if (n >= first && n - first < nr_pages)
					pages[n - first] = miter.page;
				n++;
			}

			sg_miter_stop(&miter);
			if (n < first + nr_pages) {
				ret = -EINVAL;
				goto end;
			}
"""
HWIRQ = """	if (irq_d) {
		/* The secure world needs the number of the GIC, the last parent */
		while (irq_d->parent_data)
			irq_d = irq_d->parent_data;
		l_ctx.mcp_buffer->message.init_values.flags |= MC_IV_FLAG_IRQ;
		l_ctx.mcp_buffer->message.init_values.irq = irq_d->hwirq;
		mc_dev_info("irq_d->hwirq is 0x%lx\\n", irq_d->hwirq);
	}
"""

# (file, old text, new text, number of matches)
EDITS = [
    # The queue has 64 elements. The bounds check of 6.6 stops the kernel at the second one otherwise.
    ("mcinq.h", "struct notification notification[MIN_NQ_ELEM];", "struct notification notification[];", 1),
    ("main.h", "#include <mt-plat/met_drv.h>\n", "", 1),
    ("main.c", "class_create(THIS_MODULE, \"trustonic_tee\")", "class_create(\"trustonic_tee\")", 1),
    ("logging.c", "#include <tee_sanity.h>\n", "#include <linux/ratelimit.h>\n", 1),
    ("user.c", "access_ok(VERIFY_WRITE, uarg", "access_ok(uarg", 1),
    ("user.c", "access_ok(VERIFY_READ, uarg", "access_ok(uarg", 1),
    ("client.c", "vmarea->vm_flags |= VM_IO;", "vm_flags_set(vmarea, VM_IO);", 1),
    ("session.c", "	desc->flags = CRYPTO_TFM_REQ_MAY_SLEEP;\n", "", 1),
    ("session.c", "	path = d_path(&exe_file->f_path, buf, PAGE_SIZE);\n",
     "	path = d_path(&exe_file->f_path, buf, PAGE_SIZE);\n	fput(exe_file);\n", 1),
    ("nq.c", "struct timespec tm;", "struct timespec64 tm;", 1),
    ("nq.c", "getnstimeofday(&tm)", "ktime_get_real_ts64(&tm)", 1),
    ("nq.c", "getrawmonotonic(&tm)", "ktime_get_raw_ts64(&tm)", 1),
    ("nq.c", "	if (!mci)\n		goto err_mci;", "	if (!mci) {\n		ret = -ENOMEM;\n		goto err_mci;\n	}", 1),
    # After a failed start the secure world may still use this memory.
    ("nq.c", "	free_pages((unsigned long)l_ctx.mci, l_ctx.order);\n",
     "	if (!l_ctx.tee_scheduler_run)\n		free_pages((unsigned long)l_ctx.mci, l_ctx.order);\n", 1),
    # 6.6 has a static key here. It only chooses a debug message.
    ("mcp.c", "system_freezing_cnt.counter == 1", "static_branch_unlikely(&freezer_active)", 1),
    # Only the Xen branch, never used here, left it without a value. iwp_close_session does the same.
    ("mcp.c", "	int ret;\n\n	if (is_xen_domu()) {\n#ifdef TRUSTONIC_XEN_DOMU\n		ret = xen_mc_close_session(session);",
     "	int ret = 0;\n\n	if (is_xen_domu()) {\n#ifdef TRUSTONIC_XEN_DOMU\n		ret = xen_mc_close_session(session);", 1),
    ("mmu.c", "#include <asm/pgtable.h>\n", "#include <linux/pgtable.h>\n#include <linux/mm.h>\n", 1),
    ("mmu.c", "		tee_cma_restrict_gfp_mask();\n", "", 1),
    ("mmu.c", "\n		tee_cma_restore_gfp_mask();\n", "", 1),
    ("mmu.c", "if (-EBUSY != ret)", "if (ret != -EBUSY && ret != -EAGAIN)", 1),
    ("mmu.c", "put_page(*page);", "unpin_user_page(*page);", 1),
    ("mmu.c", "put_page(pte_page(pte));", "unpin_user_page(pte_page(pte));", 1),
    ("mmu.c", "release_pages(pages, gup_ret, 0);", "unpin_user_pages(pages, gup_ret);", 1),
    ("mmu.c", "down_read(&mm->mmap_sem);", "mmap_read_lock(mm);", 1),
    ("mmu.c", "up_read(&mm->mmap_sem);", "mmap_read_unlock(mm);", 1),
    ("mmu.c", "dma_buf_unmap_attachment(", "dma_buf_unmap_attachment_unlocked(", 1),
    ("mmu.c", "dma_buf_map_attachment(", "dma_buf_map_attachment_unlocked(", 1),
    ("mmu.c", "			struct page **page_ptr;\n", "", 1),
]
# (file, first text, text after the block, replacement)
BLOCKS = [
    ("mmu.c", "static gfp_t tee_cma_saved_gfp_mask;", "static inline long gup_local(", ""),
    ("mmu.c", "static inline long gup_local(", "\nstatic inline long gup_local_repeat(", PIN),
    ("mmu.c", "\n			page_ptr = &pages[0];\n", "		} else if (mm) {", SG_PAGES),
    ("nq.c", "	if (irq_d) {\n#ifdef CONFIG_MTK_SYSIRQ", "	l_ctx.mcp_buffer->message.init_values.time_ofs =", HWIRQ),
    # The stock hook sent these lines to a MediaTek trace. Print them, but never flood the log.
    ("logging.c", "	if (!mtk_tee_log_tracing(", "	if (log_ctx.prev_source) {",
     "	if (!__ratelimit(&log_limit)) {\n		log_ctx.line[0] = '\\0';\n		log_ctx.line_len = 0;\n		return;\n	}\n\n"),
    ("logging.c", "static inline void log_eol(", "	if (!log_ctx.line_len)",
     "static DEFINE_RATELIMIT_STATE(log_limit, 5 * HZ, 50);\n\n"
     "static inline void log_eol(u16 source, u32 cpuid)\n{\n"),
]


def port(name, text):
    """Return the 6.6 version of one stock file."""
    for file, first, after, new in BLOCKS:
        if file == name:
            start = text.index(first)
            if text.count(first) != 1:
                raise ValueError(f"{name}: block is not unique: {first!r}")
            text = text[:start] + new + text[text.index(after, start + 1):]
    for file, old, new, count in EDITS:
        if file == name:
            if text.count(old) != count:
                raise ValueError(f"{name}: expected {count} of {old!r}, found {text.count(old)}")
            text = text.replace(old, new)
    return text


def configure(kernel, stock):
    source, target = stock / SOURCE, kernel / TARGET
    for path in sorted(source.rglob("*")):
        if path.is_file() and path.name != "Makefile" and not (path.suffix == ".c" and path.stem not in OBJECTS):
            out = target / path.relative_to(source)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(port(path.name, path.read_text()))
    (target / "Makefile").write_text(MAKEFILE)
    misc = kernel / "drivers/misc"
    with (misc / "Makefile").open("a") as makefile:
        makefile.write("\nobj-$(CONFIG_A31_TRUSTONIC_TEE)\t+= a31_tee/\n")
    text = (misc / "Kconfig").read_text()
    if text.count("\nendmenu") != 1:
        raise ValueError("unexpected drivers/misc/Kconfig")
    (misc / "Kconfig").write_text(text.replace("\nendmenu", "\n" + KCONFIG + "endmenu"))
    subprocess.run([str(kernel / "scripts/config"), "--file", str(kernel / ".config"), "-e", "A31_TRUSTONIC_TEE"],
                   check=True)
    make = ["make", "-C", str(kernel), "ARCH=arm64", "LLVM=1"]
    subprocess.run([*make, "olddefconfig"], check=True)
    if "CONFIG_A31_TRUSTONIC_TEE=y" not in (kernel / ".config").read_text().split("\n"):
        raise ValueError("CONFIG_A31_TRUSTONIC_TEE was not accepted")
    # Fail in seconds here instead of at the end of the full build. -k shows every error at once.
    subprocess.run([*make, "-k", f"-j{os.cpu_count()}", TARGET + "/"], check=True)


def verify(kernel):
    symbols = (kernel / "System.map").read_text()
    for name in ("mobicore_probe", "tee_scheduler", "fc_init", "tee_mmu_create"):
        if len(re.findall(rf" [tT] {name}$", symbols, re.M)) != 1:
            raise ValueError("not linked once: " + name)
    if b"trustonic,mobicore\0" not in (kernel / "arch/arm64/boot/Image").read_bytes():
        raise ValueError("the device match is not in the Image")
    print("Trustonic 410 driver is in the Image")


if __name__ == "__main__":
    if sys.argv[1:2] == ["configure"] and len(sys.argv) == 4:
        configure(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif sys.argv[1:2] == ["verify"] and len(sys.argv) == 3:
        verify(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
