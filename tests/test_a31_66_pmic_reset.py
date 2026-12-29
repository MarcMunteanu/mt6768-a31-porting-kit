"""Offline regression coverage; none of these tests claims a physical reset."""
import importlib.util
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pmic_reset', ROOT/'tools/a31_66_pmic_reset.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
# Table from pinned mt6768-dev/kernel-6.6 6b8fa3c7; GPL-2.0-only.
ORIGINAL = '''static const struct mtk_pmic_regs mt6358_regs = {
	.keys_regs[MTK_PMIC_PWRKEY_INDEX] =
		MTK_PMIC_KEYS_REGS(MT6358_TOPSTATUS,
				   0x2, MT6358_PSC_TOP_INT_CON0, 0x5,
				   MTK_PMIC_PWRKEY_RST),
	.keys_regs[MTK_PMIC_HOMEKEY_INDEX] =
		MTK_PMIC_KEYS_REGS(MT6358_TOPSTATUS,
				   0x8, MT6358_PSC_TOP_INT_CON0, 0xa,
				   MTK_PMIC_HOMEKEY_RST),
	.pmic_rst_reg = MT6358_TOP_RST_MISC,
	.rst_lprst_mask = MTK_PMIC_RST_DU_MASK,
};'''


def elf(words):
    data = bytearray(512)
    data[:6] = b'\x7fELF\x02\x01'
    struct.pack_into('<H', data, 18, 183)
    struct.pack_into('<Q', data, 40, 64)
    struct.pack_into('<HH', data, 58, 64, 4)
    # NULL, STRTAB, SYMTAB, PROGBITS
    struct.pack_into('<IIQQQQIIQQ', data, 128, 0, 3, 0, 0, 320, 14, 0, 0, 1, 0)
    struct.pack_into('<IIQQQQIIQQ', data, 192, 0, 2, 0, 0, 352, 24, 1, 0, 8, 24)
    struct.pack_into('<IIQQQQIIQQ', data, 256, 0, 1, 0, 4096, 400, 48, 0, 0, 8, 0)
    data[320:334] = b'\0mt6358_regs\0\0'
    struct.pack_into('<IBBHQQ', data, 352, 1, 1, 0, 3, 4096, 48)
    struct.pack_into('<12I', data, 400, *words)
    return bytes(data)


class ResetTests(unittest.TestCase):
    def test_only_mt6358_table_changes_and_repair_is_idempotent(self):
        prefix = '#define MTK_PMIC_PWRKEY_RST BIT(6)\n/* other PMIC tables */\n'
        suffix = '\n/* rest of the driver unchanged */\n'
        fixed = m.repair(prefix+ORIGINAL+suffix)
        self.assertTrue(fixed.startswith(prefix))
        self.assertTrue(fixed.endswith(suffix))
        self.assertEqual(m.repair(fixed), fixed)
        self.assertEqual(fixed.count('BIT(9)'), 1)
        self.assertEqual(fixed.count('BIT(8)'), 1)
        self.assertEqual(fixed.count('GENMASK(13, 12)'), 1)

    def test_drift_partial_and_duplicate_tables_fail_closed(self):
        for text in ('', ORIGINAL*2, ORIGINAL.replace('MTK_PMIC_PWRKEY_RST', 'BIT(9)'),
                     ORIGINAL.replace('MTK_PMIC_HOMEKEY_RST', 'unknown')):
            with self.assertRaises(ValueError):
                m.repair(text)

    def test_compile_fixed_table_and_preserve_unrelated_bits_for_all_register_values(self):
        # Compile the repaired C table, then exhaustively replay the driver's
        # mode2/time0 update. This checks expressions, not just Python constants.
        source = r'''
#include <stdint.h>
#define BIT(n) (1U << (n))
#define GENMASK(h,l) (((~0U) << (l)) & ((~0U) >> (31-(h))))
#define MTK_PMIC_PWRKEY_INDEX 0
#define MTK_PMIC_HOMEKEY_INDEX 1
#define MT6358_TOPSTATUS 0x28
#define MT6358_PSC_TOP_INT_CON0 0x910
#define MT6358_TOP_RST_MISC 0x14c
struct key { uint32_t deb, debmask, irq, irqmask, rst; };
struct mtk_pmic_regs { struct key keys_regs[2]; uint32_t pmic_rst_reg, rst_lprst_mask; };
#define MTK_PMIC_KEYS_REGS(a,b,c,d,e) {a,b,c,d,e}
''' + m.repair(ORIGINAL) + r'''
int main(void) {
 unsigned int p=mt6358_regs.keys_regs[0].rst;
 unsigned int h=mt6358_regs.keys_regs[1].rst;
 unsigned int t=mt6358_regs.rst_lprst_mask;
 if (p!=0x200 || h!=0x100 || t!=0x3000 || mt6358_regs.pmic_rst_reg!=0x14c) return 1;
 for(unsigned int old=0; old<65536; ++old) {
   unsigned int updated=(old & ~(t|p|h)) | p | h;
   if ((updated & 0x300)!=0x300) return 2;
   if ((updated & ~0x3300)!=(old & ~0x3300)) return 3;
 }
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as d:
            c, binary = Path(d)/'reset.c', Path(d)/'reset'
            c.write_text(source)
            subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', str(c), '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True)

    def test_actual_elf_table_gate_rejects_old_mapping(self):
        good = [0x28,2,0x910,5,0x200,0x28,8,0x910,10,0x100,0x14c,0x3000]
        self.assertEqual(m.verify_elf(elf(good)), 'mt6358_regs')
        old = good.copy()
        old[4], old[9], old[11] = 0x40, 0x20, 0x300
        with self.assertRaisesRegex(ValueError, 'incorrect'):
            m.verify_elf(elf(old))
        for i in (4,9,10,11):
            bad = good.copy()
            bad[i] ^= 1
            with self.assertRaises(ValueError):
                m.verify_elf(elf(bad))
        with self.assertRaises(ValueError):
            m.verify_elf(b'not ELF')

    def test_build_runs_repair_before_object_compile_and_checks_vmlinux(self):
        flow = (ROOT/'tools/a31_66_keys.sh').read_text()
        self.assertLess(flow.index('--source'), flow.index('drivers/input/keyboard/mtk-pmic-keys.o'))
        self.assertIn('--vmlinux "$2/vmlinux"', flow)


if __name__ == '__main__':
    unittest.main()
