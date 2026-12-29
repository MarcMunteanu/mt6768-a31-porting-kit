import struct
import unittest
from unittest.mock import patch
from tools import a31_66_v71_boot as tool


def header(command=b'base'):
    b=bytearray(2048);b[:8]=b'ANDROID!'
    for offset,value in ((36,2048),(40,2),(1644,1660)):
        struct.pack_into('<I',b,offset,value)
    b[64:64+len(command)]=command
    return bytes(b)+b'payload-must-stay-identical'


class V71ProfileTests(unittest.TestCase):
    def test_conflicts_replaced_once_without_payload_changes(self):
        old=header(b'base mtk_wdt.nowayout=0 mtk_wdt.nowayout=0 a31_diag_restart.restart_after=0 panic=-1')
        new,command=tool.controlled_cmdline(old)
        self.assertEqual(new[:64],old[:64]);self.assertEqual(new[576:],old[576:])
        for k,v in tool.REQUIRED.items():
            self.assertEqual([p for p in command.encode().split() if p.split(b'=',1)[0]==k],[k+b'='+v])
        self.assertEqual(tool.controlled_cmdline(new)[0],new)

    def test_long_cmdline_is_rejected_not_truncated(self):
        with self.assertRaisesRegex(ValueError,'too long'):
            tool.controlled_cmdline(header(b'x'*480))

    def test_invalid_compiled_table_rejected_before_packaging(self):
        with patch.object(tool.donor_boot,'build') as pack:
            with self.assertRaises(ValueError):tool.build(b'',b'',b'',b'old','')
            pack.assert_not_called()

    def test_watchdog_and_keys_must_be_builtin(self):
        with patch.object(tool,'verify_elf'),patch.object(tool.donor_boot,'build') as pack:
            for config in ('','CONFIG_KEYBOARD_MTK_PMIC=y','CONFIG_MEDIATEK_WATCHDOG=y'):
                with self.assertRaisesRegex(ValueError,'requires built-in'):
                    tool.build(b'',b'',b'',b'',config)
            pack.assert_not_called()

    def test_old_embedded_module_is_rejected_and_exact_hash_is_accepted(self):
        import hashlib
        body=b'\x7fELF-module'
        info={'ramdisk_offset':0,'ramdisk_size':1}
        rows=[([],b'overlay.d/sbin/wmt_drv.ko',body)]
        with patch.object(tool.donor_boot.repack,'parse_boot_v2',return_value=info),patch.object(tool.gzip,'decompress',return_value=b'archive'),patch.object(tool,'entries',return_value=rows):
            with self.assertRaisesRegex(ValueError,'absent from the matched bundle'):
                tool.verify_donor_modules(b'x',set())
            self.assertEqual(tool.verify_donor_modules(b'x',{hashlib.sha256(body).hexdigest()}),1)

    def test_profile_uses_write_block_and_marks_runtime_unverified(self):
        import hashlib
        config='CONFIG_KEYBOARD_MTK_PMIC=y\nCONFIG_MEDIATEK_WATCHDOG=y'
        image=b'\0'.join(tool.REQUIRED)
        packed=header(b'base')
        with patch.object(tool,'verify_elf'),patch.object(tool.donor_boot,'build',return_value=(packed,{'sha256':{}})) as pack:
            output,report=tool.build(b'donor',image,b'dtb',b'elf',config)
            pack.assert_called_once_with(b'donor',image,b'dtb','boot',restart_after=300,block_writes=True)
        self.assertFalse(report['test_ready'])
        self.assertFalse(report['hardware_reset_verified'])
        self.assertFalse(report['usb_recovery_verified'])
        self.assertEqual(report['sha256']['output'],hashlib.sha256(output).hexdigest())
        self.assertEqual(output[576:],packed[576:])

    def test_missing_watchdog_or_timer_parameter_rejected(self):
        config='CONFIG_KEYBOARD_MTK_PMIC=y\nCONFIG_MEDIATEK_WATCHDOG=y'
        image=b'\0'.join(tool.REQUIRED)
        with patch.object(tool,'verify_elf'),patch.object(tool.donor_boot,'build') as pack:
            for param in (b'mtk_wdt.nowayout',b'a31_diag_restart.restart_after'):
                with self.assertRaisesRegex(ValueError,'lacks V71 parameter'):
                    tool.build(b'',image.replace(param,b'missing'),b'',b'',config)
            pack.assert_not_called()


if __name__=='__main__':unittest.main()
