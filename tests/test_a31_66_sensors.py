import re
import tempfile
import unittest
from pathlib import Path

from tools import a31_66_sensors as sensors

ROOT = Path(__file__).resolve().parents[1]
HELPER = """	scp_dvfs_init();
	wait_scp_dvfs_init_done();
	/* skip initial if dts status = "disable" */
	if (!scp_enable[SCP_A_ID]) {
		goto err_2;
	}
	ret = request_irq(scpreg.irq, scp_A_irq_handler,
			IRQF_TRIGGER_NONE, "SCP A IPC2HOST", NULL);
err_3:
	scp_excep_cleanup();
err_2:
	platform_driver_register(&mtk_scpsys_device);
err_1:
	scpreg.scpsys = devm_ioremap_resource(dev, res);
"""
IIO = """	indio_dev = iio_device_alloc(dev, sizeof(*dev));
	indio_dev->dev.parent = dev;
#if (LINUX_VERSION_CODE >= KERNEL_VERSION(4, 15, 0))
	indio_dev->driver_module = THIS_MODULE;
#endif
	indio_dev->currentmode = INDIO_DIRECT_MODE;
	shub_errf("failed to configure %s buffer", indio_dev->name);
	iio_device_unregister(indio_dev);
	iio_device_unregister(iio_list[i]->indio_dev);
	mutex_lock(&indio_dev->mlock);
	iio_push_to_buffers(indio_dev, buf);
	mutex_unlock(&indio_dev->mlock);
"""
MAKEFILE = """shub-y += comm/shub_iio.o
shub-y	+= factory/gyroscope/gyroscope_factory.o
shub-$(CONFIG_SHUB_OIS) += others/shub_ois.o
shub-$(CONFIG_SHUB_MTK) += vendor/shub_mtk.o
shub-$(CONFIG_SHUB_LSI) += vendor/shub_lsi.o
obj-$(CONFIG_SHUB) += shub.o
"""
HEADER = "".join('#include "../../misc/mediatek/scp/mt6768/%s"\n' % name for name in ("scp_helper.h", "scp_ipi.h", "scp_excep.h"))
LIGHT = "\tmemcpy(&sensor_value->lux, dataframe + *index, offset_raw_data);\n"
CLASS = 'sensors_class = class_create(THIS_MODULE, "sensors");\n'


class SensorsTest(unittest.TestCase):
    def test_messages_are_handled_in_a_thread(self):
        text = sensors.scp_helper(HELPER)
        self.assertIn("request_threaded_irq(scpreg.irq, NULL, scp_A_irq_handler,", text)
        self.assertIn("IRQF_ONESHOT", text)

    def test_no_access_without_a_clock(self):
        text = sensors.scp_helper(HELPER)
        self.assertRegex(text, r"ret = scp_dvfs_init\(\);\n\tif \(ret\) \{[^}]*return ret;")

    def test_code_in_use_is_not_freed_after_an_error(self):
        text = sensors.scp_helper(HELPER)
        self.assertRegex(text, r"err_3:\n.*\n\treturn 0;\nerr_2:\n\tplatform_driver_unregister")

    def test_iio(self):
        text = sensors.shub_iio(IIO)
        for name in ("mlock", "currentmode", "driver_module", "dev.parent"):
            self.assertNotIn(name, text)
        self.assertLess(text.index("claim_buffer_mode"), text.index("iio_push_to_buffers"))
        self.assertLess(text.index("iio_push_to_buffers"), text.index("release_buffer_mode"))
        self.assertIn("iio_device_unregister(iio_list[i]->indio_dev);", text)

    def test_only_the_parts_of_the_a31(self):
        text = sensors.shub_makefile(MAKEFILE)
        self.assertEqual(re.findall(r"sensorhub/(\S+)", text),
                         ["comm/shub_iio.o", "factory/gyroscope/gyroscope_factory.o", "vendor/shub_mtk.o"])

    def test_changed_source_stops(self):
        for change, text in ((sensors.scp_helper, HELPER), (sensors.shub_iio, IIO), (sensors.shub_mtk_header, HEADER),
                             (sensors.scp_features, ""), (sensors.shub_makefile, "")):
            with self.assertRaises(SystemExit):
                change(text.partition("\n")[2])

    def test_tree_has_no_voltage_control(self):
        with tempfile.TemporaryDirectory() as folder:
            scp, hub, tree = (Path(folder, name) for name in ("scp", "hub", "tree"))
            files = {scp / "cm4/scp_dvfs.c": "", scp / "cm4/scp_dvfs.h": "", scp / "cm4/Makefile": "", scp / "include/scp.h": "",
                     scp / "cm4/scp_feature_define.h": "#define ENABLE_SCP_EMI_PROTECTION\t(1)\n", scp / "cm4/v01/scp_helper.c": HELPER,
                     hub / "Makefile": MAKEFILE, hub / "vendor/shub_mtk.h": HEADER, hub / "comm/shub_iio.c": IIO,
                     hub / "sensor/light.c": LIGHT, hub / "sensor/light_cct.c": LIGHT, hub / "utility/sensor_core.c": CLASS * 3, hub / "utility/shub_dev_core.c": CLASS}
            for path, text in files.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            tree.mkdir()
            sensors.sys.argv = ["", str(scp), str(hub), str(tree)]
            sensors.main()
            self.assertFalse((tree / "scp/scp_dvfs.c").exists())
            self.assertFalse((tree / "scp/Makefile").exists())
            self.assertIn("(0)", (tree / "scp/scp_feature_define.h").read_text())
            self.assertNotIn("THIS_MODULE", (tree / "sensorhub/utility/sensor_core.c").read_text())

    def test_own_clock_code_changes_no_voltage(self):
        text = (ROOT / "kernel/a31-6.6/sensors/a31_scp_clock.c").read_text()
        code = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        for name in ("regulator", "regmap", "smccc", "pmic", "writel", "clk_set_rate"):
            self.assertNotIn(name, code)


if __name__ == "__main__":
    unittest.main()
