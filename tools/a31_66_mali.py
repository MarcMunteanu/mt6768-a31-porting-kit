#!/usr/bin/env python3
"""Port the stock Mali Bifrost r25p0 kernel driver to Linux 6.6.

  configure KERNEL A31_STOCK | dtb DTB | verify KERNEL

The graphics libraries of the A31 are release r26p0-01eac0 and only talk to the kernel driver of the
same release, so the stock driver is ported. Every edit below must match the pinned stock source
exactly. The power supply driver is our own: kernel/a31-6.6/gpu/a31_gpu_power.c.
A successful build does not show that the GPU works on a phone.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "kernel/a31-6.6"
SOURCE = "drivers/misc/mediatek/gpu/gpu_mali/mali_bifrost/mali-r25p0/drivers/gpu/arm/midgard"
TARGET = "drivers/misc/a31_gpu"
SKIP = ("arbiter", "arbitration", "platform", "tests", "csf")

OBJECTS = """
context/mali_kbase_context debug/mali_kbase_debug_ktrace device/mali_kbase_device
mali_kbase_cache_policy mali_kbase_ccswe mali_kbase_mem mali_kbase_mem_pool_group mali_kbase_native_mgm
mali_kbase_ctx_sched mali_kbase_jm mali_kbase_gpuprops mali_kbase_pm mali_kbase_config mali_kbase_vinstr
mali_kbase_hwcnt mali_kbase_hwcnt_backend_jm mali_kbase_hwcnt_gpu mali_kbase_hwcnt_legacy
mali_kbase_hwcnt_types mali_kbase_hwcnt_virtualizer mali_kbase_softjobs mali_kbase_hw mali_kbase_debug
mali_kbase_gpu_memory_debugfs mali_kbase_mem_linux mali_kbase_core_linux mali_kbase_mem_profile_debugfs
mmu/mali_kbase_mmu mmu/mali_kbase_mmu_hw_direct mmu/mali_kbase_mmu_mode_lpae
mmu/mali_kbase_mmu_mode_aarch64 mali_kbase_disjoint_events mali_kbase_gator_api mali_kbase_debug_mem_view
mali_kbase_smc mali_kbase_mem_pool mali_kbase_mem_pool_debugfs mali_kbase_debugfs_helper
mali_kbase_strings mali_kbase_as_fault_debugfs mali_kbase_regs_history_debugfs
mali_power_gpu_frequency_trace thirdparty/mali_kbase_mmap tl/mali_kbase_timeline
tl/mali_kbase_timeline_io tl/mali_kbase_tlstream tl/mali_kbase_tracepoints gpu/mali_kbase_gpu
mali_kbase_trace_gpu_mem mali_kbase_dummy_job_wa mali_kbase_debug_job_fault mali_kbase_event
mali_kbase_jd mali_kbase_jd_debugfs mali_kbase_js mali_kbase_js_ctx_attr mali_kbase_kinstr_jm
debug/backend/mali_kbase_debug_ktrace_jm device/backend/mali_kbase_device_jm
gpu/backend/mali_kbase_gpu_fault_jm tl/backend/mali_kbase_timeline_jm mmu/backend/mali_kbase_mmu_jm
context/backend/mali_kbase_context_jm mali_kbase_sync_file mali_kbase_sync_common mali_kbase_fence
backend/gpu/mali_kbase_cache_policy_backend backend/gpu/mali_kbase_device_hw
backend/gpu/mali_kbase_gpuprops_backend backend/gpu/mali_kbase_irq_linux
backend/gpu/mali_kbase_instr_backend backend/gpu/mali_kbase_js_backend backend/gpu/mali_kbase_pm_backend
backend/gpu/mali_kbase_pm_driver backend/gpu/mali_kbase_pm_metrics backend/gpu/mali_kbase_pm_ca
backend/gpu/mali_kbase_pm_always_on backend/gpu/mali_kbase_pm_coarse_demand
backend/gpu/mali_kbase_pm_policy backend/gpu/mali_kbase_time backend/gpu/mali_kbase_l2_mmu_config
backend/gpu/mali_kbase_clk_rate_trace_mgr backend/gpu/mali_kbase_jm_as
backend/gpu/mali_kbase_debug_job_fault_backend backend/gpu/mali_kbase_jm_hw backend/gpu/mali_kbase_jm_rb
mali_kbase_config_a31
""".split()

# The values of the stock Kbuild. CONFIG_MALI_DEBUG is also on in the stock kernel.
MAKEFILE = f"""# Mali Bifrost r25p0 of the stock A31 kernel, ported by tools/a31_66_mali.py
obj-$(CONFIG_A31_MALI) += a31_gpu_power.o mali/
"""
MALI_MAKEFILE = f"""# Mali Bifrost r25p0 of the stock A31 kernel, ported by tools/a31_66_mali.py
obj-$(CONFIG_A31_MALI) += mali_kbase.o
mali_kbase-y := {' '.join(name + '.o' for name in OBJECTS)}
src-dir := $(srctree)/$(src)
ccflags-y += -I$(src-dir) -I$(src-dir)/include -I$(src-dir)/debug -I$(src-dir)/debug/backend \\
	-I$(src-dir)/backend/gpu
ccflags-y += -DMALI_CUSTOMER_RELEASE=1 -DMALI_USE_CSF=0 -DMALI_KERNEL_TEST_API=0 -DMALI_UNIT_TEST=0 \\
	-DMALI_COVERAGE=0 -DMALI_JIT_PRESSURE_LIMIT_BASE=1 -DMALI_INCREMENTAL_RENDERING=0 \\
	-DMALI_RELEASE_NAME='"r26p0-01eac0"' -DMALI_KBASE_BUILD -DCONFIG_MALI_DEBUG=1
# The kernel checks the type of every indirect call when it runs (CFI).
ccflags-y += -Werror=incompatible-function-pointer-types-strict
"""
KCONFIG = """config A31_MALI
	bool "Galaxy A31 Mali-G52 driver"
	depends on ARM64 && OF && DMA_SHARED_BUFFER && SYNC_FILE && REGULATOR && COMMON_CLK

"""

MMAP_SEARCH = """static unsigned long kbase_unmapped_area_topdown(struct vm_unmapped_area_info
		*info, bool is_shader_code, bool is_same_4gb_page)
{
	struct mm_struct *mm = current->mm;
	unsigned long high = info->high_limit;
	/* Adjust search length to account for worst case alignment overhead */
	unsigned long length = info->length + info->align_mask;

	if (length < info->length)
		return -ENOMEM;

	while (high > info->low_limit) {
		MA_STATE(mas, &mm->mm_mt, 0, 0);
		struct vm_area_struct *prev;
		unsigned long gap_start, gap_end;

		if (mas_empty_area_rev(&mas, info->low_limit, high - 1, length))
			break;
		gap_end = mas.last + 1;
		find_vma_prev(mm, mas.last, &prev);
		gap_start = prev ? prev->vm_end : 0;
		if (align_and_check(&gap_end, gap_start, info,
				is_shader_code, is_same_4gb_page))
			return gap_end;
		/* Go on with the next lower gap */
		high = gap_start;
	}

	return -ENOMEM;
}


"""
IRQS = """	/* 3 IRQ resources */
	for (i = 0; i < 3; i++) {
		static const char * const names[] = {
			[JOB_IRQ_TAG] = "JOB",
			[MMU_IRQ_TAG] = "MMU",
			[GPU_IRQ_TAG] = "GPU",
		};
		int irq = platform_get_irq_byname(pdev, names[i]);

		if (irq < 0)
			return irq;
		kbdev->irqs[i].irq = irq;
		/* The trigger comes from the device tree */
		kbdev->irqs[i].flags = 0;
	}

"""
PROBE = """	err = a31_mali_power_check(pdev);
	if (err) {
		dev_set_drvdata(kbdev->dev, NULL);
		kbase_device_free(kbdev);
		return err;
	}
	/********/
"""
CORE, MEM, LINUX = "mali_kbase_core_linux.c", "mali_kbase_mem.c", "mali_kbase_mem_linux.c"
MMU = "mmu/mali_kbase_mmu.c"
JD, MMAP, METRICS = "mali_kbase_jd.c", "thirdparty/mali_kbase_mmap.c", "backend/gpu/mali_kbase_pm_metrics.c"
HW = "backend/gpu/mali_kbase_device_hw.c"

# file, first line of the block, text after the block, new block
BLOCKS = [
    (CORE, "	/* 3 IRQ resources */\n", "	return 0;\n}\n", IRQS),
    (CORE, "	/* MTK */\n	err |= mtk_common_init(pdev, kbdev);\n", "\n	err = kbase_device_init(kbdev);", PROBE),
    (CORE, "	if (kbdev->nr_regulators > 0) {\n		kbdev->opp_table", "#endif", ""),
    (CORE, "	if (!IS_ERR_OR_NULL(kbdev->opp_table))\n", "#endif", ""),
    (MMAP, "static unsigned long kbase_unmapped_area_topdown(", "/* This function is based on", MMAP_SEARCH),
]

# file, old, new, count
EDITS = [
    (CORE, "	if (mtk_common_deinit(pdev, kbdev))\n		pr_info(\"[MALI] fail to mtk_common_deinit\\n\");\n", "", 1),
    (CORE, "#ifdef CONFIG_PROC_FS\n	proc_mali_register();\n#endif /* CONFIG_PROC_FS */\n", "", 1),
    (HW, "	if (mtk_kbase_gpu_debug_log()) /* Add by MTK to reduce useless log */\n"
         "		dev_dbg(kbdev->dev, \"w: reg %04x val %08x\", offset, value);\n", "", 1),
    (HW, "	if (mtk_kbase_gpu_debug_log()) /* Add by MTK to reduce useless log */\n"
         "		dev_dbg(kbdev->dev, \"r: reg %04x val %08x\", offset, val);\n", "", 1),
    # mmap_sem was replaced by functions in 5.8.
    (JD, "down_read(&current->mm->mmap_sem)", "mmap_read_lock(current->mm)", 2),
    (JD, "up_read(&current->mm->mmap_sem)", "mmap_read_unlock(current->mm)", 2),
    (MEM, "lockdep_assert_held(&current->mm->mmap_sem)", "mmap_assert_locked(current->mm)", 1),
    (LINUX, "down_write(&current->mm->mmap_sem)", "mmap_write_lock(current->mm)", 2),
    (LINUX, "up_write(&current->mm->mmap_sem)", "mmap_write_unlock(current->mm)", 2),
    (LINUX, "down_read(&current->mm->mmap_sem)", "mmap_read_lock(current->mm)", 1),
    (LINUX, "up_read(&current->mm->mmap_sem)", "mmap_read_unlock(current->mm)", 2),
    (LINUX, "downgrade_write(&current->mm->mmap_sem)", "mmap_write_downgrade(current->mm)", 1),
    (LINUX, "down_read(&mm->mmap_sem)", "mmap_read_lock(mm)", 1),
    (LINUX, "up_read(&mm->mmap_sem)", "mmap_read_unlock(mm)", 1),
    # The page functions lost the array of areas in 6.5. Pages are released with put_page(), so take
    # them with the "get" functions as the stock kernel does.
    (MEM, "pin_user_pages_remote(mm, address, alloc->imported.user_buf.nr_pages,\n"
          "            write ? FOLL_WRITE : 0, pages, NULL, NULL);",
     "get_user_pages_remote(mm, address, alloc->imported.user_buf.nr_pages,\n"
     "            write ? FOLL_WRITE : 0, pages, NULL);", 1),
    (LINUX, "			write ? FOLL_WRITE : 0, pages, NULL);\n#endif\n\n",
     "			write ? FOLL_WRITE : 0, pages);\n#endif\n\n", 1),
    # The flags of an area are written through functions since 6.3.
    (LINUX, "	vma->vm_flags |= VM_DONTCOPY | VM_DONTDUMP | VM_DONTEXPAND | VM_IO;",
     "	vm_flags_set(vma, VM_DONTCOPY | VM_DONTDUMP | VM_DONTEXPAND | VM_IO);", 1),
    (LINUX, "vma->vm_flags |= VM_PFNMAP;", "vm_flags_set(vma, VM_PFNMAP);", 1),
    (LINUX, "vma->vm_flags |= VM_MIXEDMAP;", "vm_flags_set(vma, VM_MIXEDMAP);", 1),
    (LINUX, "vma->vm_flags &= ~VM_MAYREAD;", "vm_flags_clear(vma, VM_MAYREAD);", 1),
    (LINUX, "vma->vm_flags &= ~VM_MAYWRITE;", "vm_flags_clear(vma, VM_MAYWRITE);", 1),
    (LINUX, "vma->vm_flags &= ~(VM_READ | VM_MAYREAD | VM_WRITE | VM_MAYWRITE | VM_EXEC | VM_MAYEXEC);",
     "vm_flags_clear(vma, VM_READ | VM_MAYREAD | VM_WRITE | VM_MAYWRITE | VM_EXEC | VM_MAYEXEC);", 1),
    (LINUX, "vma->vm_flags |= VM_DONTCOPY | VM_DONTEXPAND | VM_DONTDUMP | VM_IO;",
     "vm_flags_set(vma, VM_DONTCOPY | VM_DONTEXPAND | VM_DONTDUMP | VM_IO);", 1),
    (LINUX, "register_shrinker(&kctx->reclaim);\n	return 0;",
     "return register_shrinker(&kctx->reclaim, \"mali-evict\");", 1),
    ("mali_kbase_mem_pool.c", "	register_shrinker(&pool->reclaim);\n",
     "	if (register_shrinker(&pool->reclaim, \"mali-pool\"))\n		return -ENOMEM;\n", 1),
    # __GFP_ATOMIC left in 6.3. What matters is whether the caller may sleep.
    (LINUX, "if (sc->gfp_mask & __GFP_ATOMIC)", "if (!gfpflags_allow_blocking(sc->gfp_mask))", 1),
    (LINUX, "atomic_long_add(value, &mm->rss_stat.count[member]);", "add_mm_counter(mm, member, value);", 1),
    # The caller must hold the lock of the buffer since 6.2, or use these functions.
    (LINUX, "dma_buf_unmap_attachment(", "dma_buf_unmap_attachment_unlocked(", 1),
    (LINUX, "sgt = dma_buf_map_attachment(", "sgt = dma_buf_map_attachment_unlocked(", 1),
    (MEM, "dma_buf_unmap_attachment(", "dma_buf_unmap_attachment_unlocked(", 1),
    # linux/minmax.h has these names now.
    ("mali_malisw.h", "#define MIN(x, y)	((x) < (y) ? (x) : (y))\n", "#include <linux/minmax.h>\n", 1),
    ("mali_malisw.h", "#define MAX(x, y)	((x) < (y) ? (y) : (x))\n", "", 1),
    ("backend/gpu/mali_kbase_time.c", "= arch_counter_get_cntvct()", "= __arch_counter_get_cntvct()", 1),
    ("backend/gpu/mali_kbase_jm_rb.c", "				[katom->slot_nr]);\n\n	case KBASE_ATOM_GPU_RB_READY:",
     "				[katom->slot_nr]);\n		fallthrough;\n	case KBASE_ATOM_GPU_RB_READY:", 1),
    # 6.6 stops the kernel at the second element of an array that is declared with one.
    ("mali_base_kernel.h", "	struct base_external_resource ext_res[1];", "	struct base_external_resource ext_res[];", 1),
    ("mali_kbase_softjobs.c", "sizeof(struct base_external_resource) * (count - 1);",
     "sizeof(struct base_external_resource) * count;", 1),
    ("mali_kbase_dummy_job_wa.c", "in_range(", "blob_in_range(", 5),
    # These pages were taken off one of the two counters only, so each program that ended gave a warning.
    (MMU, "		list_del_init(&page->lru);\n		kbase_mmu_free_pgd(kbdev, mmut, page_to_phys(page));\n",
     "		list_del_init(&page->lru);\n		kbase_trace_gpu_mem_usage_dec(kbdev, mmut->kctx, 1);\n"
     "		kbase_mmu_free_pgd(kbdev, mmut, page_to_phys(page));\n", 1),
    ("mali_kbase_hwcnt_reader.h", "#include <stddef.h>", "#include <linux/stddef.h>", 1),
    ("mali_kbase_sync.h", "ksys_close(fd)", "close_fd(fd)", 1),
    ("mali_kbase_sync.h", "#include <linux/syscalls.h>\n", "#include <linux/fdtable.h>\n#include <linux/syscalls.h>\n", 1),
]


FALLTHROUGH = re.compile(r"^([ \t]*)/\*[ *]*fall.?through[^/]*\*/[ \t]*(\n\s*(?:case\b|default:))", re.I | re.M)


def port(name, text):
    """Return the 6.6 version of one stock file."""
    for file, first, after, new in BLOCKS:
        if file == name:
            if text.count(first) != 1:
                raise ValueError(f"{name}: block is not unique: {first!r}")
            start = text.index(first)
            text = text[:start] + new + text[text.index(after, start + 1):]
    for file, old, new, count in EDITS:
        if file == name:
            if text.count(old) != count:
                raise ValueError(f"{name}: expected {count} of {old!r}, found {text.count(old)}")
            text = text.replace(old, new)
    # Clang does not accept the comments.
    return FALLTHROUGH.sub(r"\1fallthrough;\2", text)


def copy_source(source, target):
    seen = set()
    for path in sorted(source.rglob("*")):
        name = path.relative_to(source).as_posix()
        if name.split("/")[0] in SKIP or path.suffix not in (".c", ".h") or not path.is_file():
            continue
        out = target / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(port(name, path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
        seen.add(name)
    missing = {entry[0] for entry in BLOCKS + EDITS} - seen
    if missing:
        raise ValueError(f"stock files are missing: {missing}")


def configure(kernel, stock):
    target = kernel / TARGET
    copy_source(stock / SOURCE, target / "mali")
    shutil.copytree(ROOT / "gpu", target, dirs_exist_ok=True)
    (target / "Makefile").write_text(MAKEFILE)
    (target / "mali/Makefile").write_text(MALI_MAKEFILE)
    misc = kernel / "drivers/misc"
    with (misc / "Makefile").open("a") as makefile:
        makefile.write("\nobj-$(CONFIG_A31_MALI)\t+= a31_gpu/\n")
    text = (misc / "Kconfig").read_text()
    if text.count("\nendmenu") != 1:
        raise ValueError("unexpected drivers/misc/Kconfig")
    (misc / "Kconfig").write_text(text.replace("\nendmenu", "\n" + KCONFIG + "endmenu"))
    subprocess.run([str(kernel / "scripts/config"), "--file", str(kernel / ".config"), "-e", "A31_MALI"], check=True)
    make = ["make", "-C", str(kernel), "ARCH=arm64", "LLVM=1"]
    subprocess.run([*make, "olddefconfig"], check=True)
    if "CONFIG_A31_MALI=y" not in (kernel / ".config").read_text().split("\n"):
        raise ValueError("CONFIG_A31_MALI was not accepted")
    # Fail in seconds here instead of at the end of the full build. -k shows every error at once.
    subprocess.run([*make, "-k", f"-j{os.cpu_count()}", TARGET + "/"], check=True)


def dtb(path):
    def run(*args):
        return subprocess.run([str(a) for a in args], check=True, capture_output=True, text=True).stdout.strip()

    # The overlay needs a label for SYSIRQ, which the stock tree does not have.
    sysirq = "/intpol-controller@0"
    if "mediatek,mt6577-sysirq" not in run("fdtget", "-t", "s", path, sysirq, "compatible"):
        raise ValueError("no SYSIRQ")
    new, overlay = Path(f"{path}.new"), Path(f"{path}.gpu")
    shutil.copyfile(path, new)
    run("fdtput", "-t", "s", new, "/__symbols__", "sysirq", sysirq)
    # kbase would take these for its own power management.
    for name in ("physical-memory-group-manager", "operating-points-v2", "ged-supply"):
        run("fdtput", "-d", new, "/mali@13040000", name)
    run("dtc", "-@", "-I", "dts", "-O", "dtb", "-o", overlay, ROOT / "dts/a31-gpu.dts")
    run("fdtoverlay", "-i", new, "-o", new, overlay)
    if run("fdtget", "-t", "s", new, "/mali@13040000", "interrupt-names") != "GPU MMU JOB EVENT PWR":
        raise ValueError("unexpected GPU interrupts")
    if run("fdtget", "-t", "s", new, "/a31-gpu-power", "compatible") != "luxury,a31-gpu-power":
        raise ValueError("the overlay was not applied")
    new.replace(path)
    overlay.unlink()


def verify(kernel):
    symbols = (kernel / "System.map").read_text()
    for name in ("kbase_platform_device_probe", "a31_gpu_power_probe", "kbase_context_get_unmapped_area"):
        if len(re.findall(rf" [tT] {name}$", symbols, re.M)) != 1:
            raise ValueError("not linked once: " + name)
    image = (kernel / "arch/arm64/boot/Image").read_bytes()
    for text in (b"arm,mali-bifrost\0", b"luxury,a31-gpu-power\0", b"r26p0-01eac0"):
        if text not in image:
            raise ValueError(f"not in the Image: {text}")
    print("Mali r25p0 driver is in the Image")


if __name__ == "__main__":
    if sys.argv[1:2] == ["configure"] and len(sys.argv) == 4:
        configure(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif sys.argv[1:2] == ["dtb"] and len(sys.argv) == 3:
        dtb(Path(sys.argv[2]))
    elif sys.argv[1:2] == ["verify"] and len(sys.argv) == 3:
        verify(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
