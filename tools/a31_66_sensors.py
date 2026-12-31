#!/usr/bin/env python3
"""Prepare the A31's sensors for Linux 6.6.

  a31_66_sensors.py SCP_DIR SENSORHUB_DIR TREE

Copies the pinned donor's SCP driver (drivers/misc/mediatek/scp) and Samsung's 4.14 sensor hub (drivers/sensorhub) to TREE
and adapts them. Every replacement must match exactly, so a changed source stops the build.
"""
import shutil
import sys
from pathlib import Path


def times(text, count, old, new):
    if text.count(old) != count:
        raise SystemExit(f"expected {count} times, found {text.count(old)}: {old[:70]!r}")
    return text.replace(old, new)


def once(text, old, new):
    return times(text, 1, old, new)


def scp_features(text):
    # This needs MediaTek's memory protection driver. It only restricts who may use the shared memory.
    return once(text, "#define ENABLE_SCP_EMI_PROTECTION\t(1)", "#define ENABLE_SCP_EMI_PROTECTION\t(0)")


def scp_helper(text):
    text = once(text, "\tscp_dvfs_init();\n\twait_scp_dvfs_init_done();",
                "\tret = scp_dvfs_init();\n\tif (ret) {\n\t\tpr_err(\"[SCP] no clock: %d\\n\", ret);\n\t\treturn ret;\n\t}\n\twait_scp_dvfs_init_done();")
    # The handlers of the sensor hub sleep, so 4.14 runs them in a thread.
    text = once(text, "ret = request_irq(scpreg.irq, scp_A_irq_handler,\n\t\t\tIRQF_TRIGGER_NONE, ",
                "ret = request_threaded_irq(scpreg.irq, NULL, scp_A_irq_handler,\n\t\t\tIRQF_TRIGGER_NONE | IRQF_ONESHOT, ")
    # These registers belong to the infracfg driver too, so they cannot be claimed.
    text = once(text, "\tscpreg.scpsys = devm_ioremap_resource(dev, res);",
                "\tif (!res)\n\t\treturn -ENODEV;\n\tscpreg.scpsys = devm_ioremap(dev, res->start, resource_size(res));\n\tif (!scpreg.scpsys)\n\t\treturn -ENOMEM;")
    text = once(text, "\t/* skip initial if dts status = \"disable\" */\n\tif (!scp_enable[SCP_A_ID]) {",
                "\tif (!scpreg.scpsys || !scpreg.irq || !scp_mem_base_virt) {\n\t\tpr_err(\"[SCP] incomplete device\\n\");\n\t\tgoto err_2;\n\t}\n"
                "\t/* skip initial if dts status = \"disable\" */\n\tif (!scp_enable[SCP_A_ID]) {")
    # Work, files and notifiers may exist by now. A failed module load would free their code, so it stays, without an SCP.
    text = once(text, "err_3:\n\tscp_excep_cleanup();\n", "err_3:\n\tpr_err(\"[SCP] start failed, no sensors\\n\");\n\treturn 0;\n")
    return once(text, "err_2:\n\tplatform_driver_register(&mtk_scpsys_device);", "err_2:\n\tplatform_driver_unregister(&mtk_scpsys_device);")


def shub_mtk_header(text):
    for name in ("scp_helper.h", "scp_ipi.h"):
        text = once(text, f'#include "../../misc/mediatek/scp/mt6768/{name}"\n', "")
    # The memory dump of a crashed SCP is not handed over, so its file is empty.
    return once(text, '#include "../../misc/mediatek/scp/mt6768/scp_excep.h"',
                '#include "scp.h"\n\nstatic inline int get_scp_dump_size(void)\n{\n\treturn 0;\n}')


def shub_iio(text):
    text = once(text, "\tindio_dev->dev.parent = dev;\n", "")
    text = once(text, "#if (LINUX_VERSION_CODE >= KERNEL_VERSION(4, 15, 0))\n\tindio_dev->driver_module = THIS_MODULE;\n#endif\n", "")
    text = once(text, "\tindio_dev->currentmode = INDIO_DIRECT_MODE;\n", "")
    text = once(text, "iio_device_alloc(dev, sizeof(*dev))", "iio_device_alloc(dev, 0)")
    # The device is not registered at these points.
    text = once(text, "\tshub_errf(\"failed to configure %s buffer\", indio_dev->name);\n\tiio_device_unregister(indio_dev);",
                "\tshub_errf(\"failed to configure %s buffer\", indio_dev->name);\n\tiio_device_free(indio_dev);")
    # The lock is private in 6.6. This call takes it, and says no when nobody has opened the sensor.
    return once(text, "\tmutex_lock(&indio_dev->mlock);\n\tiio_push_to_buffers(indio_dev, buf);\n\tmutex_unlock(&indio_dev->mlock);",
                "\tif (!iio_device_claim_buffer_mode(indio_dev)) {\n\t\tiio_push_to_buffers(indio_dev, buf);\n\t\tiio_device_release_buffer_mode(indio_dev);\n\t}")


def shub_light(text):
    # lux, cct and raw_lux come together. The copy starts at the first field and is meant for all three.
    return once(text, "memcpy(&sensor_value->lux, dataframe + *index, offset_raw_data);", "memcpy(sensor_value, dataframe + *index, offset_raw_data);")


def shub_makefile(text):
    """The object list of Samsung's Makefile, with the parts that the A31 has."""
    objects = []
    for line in text.splitlines():
        words = line.split()
        if len(words) == 3 and words[1] == "+=" and words[0] in ("shub-y", "shub-$(CONFIG_SHUB_MTK)"):
            objects.append(words[2])
    if "vendor/shub_mtk.o" not in objects or "comm/shub_iio.o" not in objects:
        raise SystemExit("unexpected sensor hub Makefile")
    return "shub-y := " + " \\\n\t".join("sensorhub/" + name for name in objects) + "\n"


CLASS = "class_create(THIS_MODULE, "
SCP_EDITS = {"scp_feature_define.h": scp_features, "v01/scp_helper.c": scp_helper}
SHUB_EDITS = {
    "vendor/shub_mtk.h": shub_mtk_header,
    "comm/shub_iio.c": shub_iio,
    "sensor/light.c": shub_light,
    "sensor/light_cct.c": shub_light,
    "utility/sensor_core.c": lambda text: times(text, 3, CLASS, "class_create("),
    "utility/shub_dev_core.c": lambda text: once(text, CLASS, "class_create("),
}


def edit(folder, edits):
    for name, change in edits.items():
        path = folder / name
        path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")


def main():
    scp, hub, tree = map(Path, sys.argv[1:])
    shutil.copytree(scp / "cm4", tree / "scp", dirs_exist_ok=True)
    shutil.copytree(scp / "include", tree / "scp/include")
    # Voltages: see a31_scp_clock.c. Not to be compiled by accident.
    (tree / "scp/scp_dvfs.c").unlink()
    shutil.copytree(hub, tree / "sensorhub")
    (tree / "shub.mk").write_text(shub_makefile((hub / "Makefile").read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
    for makefile in (tree / "scp/Makefile", tree / "sensorhub/Makefile"):
        makefile.unlink()
    edit(tree / "scp", SCP_EDITS)
    edit(tree / "sensorhub", SHUB_EDITS)


if __name__ == "__main__":
    main()
