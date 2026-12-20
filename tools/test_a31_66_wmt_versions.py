import tempfile
import unittest
from pathlib import Path
from a31_66_wmt_versions import exports, check_imports, verify


class Versions(unittest.TestCase):
    def test_export_conflicts(self):
        self.assertEqual(exports(["0x01 foo vmlinux EXPORT_SYMBOL"]), {"foo": 1})
        with self.assertRaises(ValueError):
            exports(["0x01 foo vmlinux EXPORT_SYMBOL", "0x02 foo connadp EXPORT_SYMBOL"])
        with self.assertRaises(ValueError):
            exports(["0x01 foo vmlinux EXPORT_SYMBOL", "0x01 foo connadp EXPORT_SYMBOL"])

    def test_import_crc_and_presence(self):
        providers = {"module_layout": 1, "work": 2}
        self.assertEqual(check_imports(["0x1 module_layout", "0x02 work"], providers), 2)
        for bad in (["0x1 module_layout", "0x3 work"], ["0x1 module_layout", "0x2 unknown"],
                    ["0x2 work"], ["0x1 module_layout", "0x1 module_layout"]):
            with self.assertRaises(ValueError):
                check_imports(bad, providers)

    def test_matching_pair_and_changed_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {"kernel.release": "6.6-test\n",
                     "kernel.symvers": "0x1 module_layout vmlinux EXPORT_SYMBOL\n",
                     "connadp.symvers": "0x2 adapter connadp EXPORT_SYMBOL\n",
                     "btif_drv.symvers": "0x3 btif btif_drv EXPORT_SYMBOL\n",
                     "mtk_disp_notify.symvers": "0x4 notify mtk_disp_notify EXPORT_SYMBOL_GPL\n",
                     "connadp.versions": "0x1 module_layout\n",
                     "btif_drv.versions": "0x1 module_layout\n",
                     "mtk_disp_notify.versions": "0x1 module_layout\n",
                     "wmt_drv.versions": "0x1 module_layout\n0x2 adapter\n0x3 btif\n0x4 notify\n",
                     "connadp.depends": "\n", "btif_drv.depends": "\n",
                     "mtk_disp_notify.depends": "\n", "wmt_drv.depends": "connadp,btif_drv,mtk_disp_notify\n"}
            for name in ("connadp", "btif_drv", "mtk_disp_notify", "wmt_drv"):
                files[name + ".vermagic"] = "6.6-test SMP modversions aarch64\n"
            for name, value in files.items():
                (root / name).write_text(value)
            self.assertEqual(verify(root)["modules"]["wmt_drv"]["imported_versions_checked"], 4)
            self.assertFalse(verify(root)["physical_load_verified"])
            (root / "wmt_drv.depends").write_text("connadp\n")
            with self.assertRaises(ValueError):
                verify(root)
            (root / "wmt_drv.depends").write_text(files["wmt_drv.depends"])
            (root / "wmt_drv.vermagic").write_text("6.6-other SMP modversions aarch64\n")
            with self.assertRaises(ValueError):
                verify(root)


if __name__ == "__main__":
    unittest.main()
