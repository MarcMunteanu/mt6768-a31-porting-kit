# SPDX-License-Identifier: GPL-2.0
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.a31_66_collect_luxury_logs import classify,summary,capture,READS,LIST,RELEASE,LOG_ID

SHA='a'*64
BANNER=('Linux version '+RELEASE+' (ML@LUXURY-KERNEL) (clang) #1 SMP\n').encode()
CMD=('Kernel command line: bootopt=64S3,32N2,64N2 luxury.log_id='+LOG_ID+'\n').encode()
GOOD=BANNER+CMD

class FakeAdb:
    def __init__(self,files=None,listing=None,fail=False):
        self.files=files or {};self.listing=listing;self.fail=fail;self.calls=[]
    def read(self,cmd):
        self.calls.append(cmd)
        if cmd==LIST:return 0,self.listing if self.listing is not None else '\n'.join(self.files).encode()
        if cmd.startswith('cat /sys/fs/pstore/'):
            return (1,GOOD) if self.fail else (0,self.files[cmd.split('/')[-1]])
        if cmd==READS['BOOT_PARTITION_SHA256.txt']:return 0,(SHA+'  /dev/block/by-name/boot\n').encode()
        # Current/recovery dmesg must never be confused with retained pstore.
        return 0,GOOD

class LuxuryLogs(unittest.TestCase):
    def test_both_text_markers_required_and_boundary_checked(self):
        self.assertEqual(classify(GOOD)['status'],'MATCHED_V4_2_TEXT')
        self.assertEqual(classify(BANNER)['status'],'LUXURY_VERSION_ONLY')
        self.assertEqual(classify(CMD)['status'],'TOKEN_ONLY')
        self.assertEqual(classify(b'no identity')['status'],'UNATTRIBUTED')
        self.assertEqual(classify(BANNER+CMD.replace(b'\n',b'_EXTRA\n'))['status'],'LUXURY_VERSION_ONLY')

    def test_old_and_mixed_kernel_logs_never_marked_matched(self):
        old=b'CPU: 0 Tainted: G 4.14.186 Atrocious Kernel\n'
        self.assertEqual(classify(old)['status'],'OLD_4_14')
        self.assertEqual(classify(old+GOOD)['status'],'MIXED_OR_AMBIGUOUS')

    def test_known_cross_version_token_is_ambiguous(self):
        other = b'Kernel command line: luxury.log_id=LUXURY_A315F_V4_3_1\n'
        self.assertEqual(classify(GOOD+other)['status'],'MIXED_OR_AMBIGUOUS')
        self.assertEqual(classify(BANNER+other)['status'],'MIXED_OR_AMBIGUOUS')

    def test_written_image_is_not_proof_of_execution(self):
        x=summary({},(SHA+'  /dev/block/by-name/boot\n').encode(),SHA)
        self.assertEqual(x['outcome'],'CANDIDATE_WRITTEN_NO_ATTRIBUTABLE_LOG')
        self.assertFalse(x['physical_boot_success_proven'])
        self.assertFalse(x['attributable_v42_pstore_text'])
        self.assertEqual(summary({},b'permission denied',SHA)['boot_partition'],'unavailable')
        self.assertEqual(summary({},(SHA+' /boot\n'+'b'*64+' /other\n').encode(),SHA)['boot_partition'],'ambiguous')
        self.assertEqual(summary({},('b'*64+' /boot\n').encode(),SHA)['boot_partition'],'different_image')

    def test_raw_bytes_preserved_and_correct_names(self):
        raw=GOOD+b'\x00\xff'
        fake=FakeAdb({'console-ramoops':raw,'pmsg-ramoops-0':b'opaque binary\x00\xff'})
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'LUXURY_LOGS'
            r=capture(fake,root,SHA)
            self.assertEqual((root/'LUXURY_v4.2_MATCHED_console-ramoops').read_bytes(),raw)
            self.assertEqual(r['pstore']['console-ramoops']['sha256'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(r['pstore']['pmsg-ramoops-0']['status'],'UNATTRIBUTED')
            self.assertTrue(r['attributable_v42_pstore_text'])
            self.assertEqual(json.loads((root/'LUXURY_REPORT.json').read_text())['outcome'],'V4_2_TEXT_FOUND')
            self.assertRaises(FileExistsError,capture,fake,root,SHA)

    def test_empty_pstore_reader_markers_are_not_candidate_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            r=capture(FakeAdb(),Path(td)/'logs',SHA)
            self.assertFalse(r['attributable_v42_pstore_text'])
            self.assertEqual(r['outcome'],'CANDIDATE_WRITTEN_NO_ATTRIBUTABLE_LOG')

    def test_unsafe_listing_and_failed_reads_do_not_create_evidence(self):
        for f in (FakeAdb(listing=b'../../boot\nconsole;id\n'),FakeAdb({'console-ramoops':GOOD},fail=True)):
            with tempfile.TemporaryDirectory() as td:
                r=capture(f,Path(td)/'logs',SHA)
                self.assertFalse(r['attributable_v42_pstore_text'])
                self.assertFalse(any('../../' in cmd or ';id' in cmd for cmd in f.calls))
        with tempfile.TemporaryDirectory() as td:
            r=capture(FakeAdb(listing=b'console\nconsole\n'),Path(td)/'logs',SHA)
            self.assertIn('pstore_listing_error',r)

    def test_two_cli_captures_have_distinct_archives_and_reader_is_separate(self):
        from unittest.mock import patch
        import zipfile
        from tools.a31_66_collect_luxury_logs import main
        fake=FakeAdb({'console-ramoops':b'4.14.186 previous kernel'})
        original=fake.read
        def read(cmd):
            return (0,b'LUXURY_ADB_READY\n') if cmd=='echo LUXURY_ADB_READY' else original(cmd)
        fake.read=read
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);expected=root/'expected.json'
            expected.write_text(json.dumps({'log_id':LOG_ID,'kernel_release':RELEASE,'boot_sha256':SHA}))
            argv=['collector','--expected',str(expected),'--out',td]
            with patch('tools.a31_66_collect_luxury_logs.Adb',return_value=fake),patch('sys.argv',argv):
                self.assertEqual(main(),0);self.assertEqual(main(),0)
            archives=list(root.glob('LUXURY_LOGS_v4.2_*.zip'))
            self.assertEqual(len(archives),2)
            for path in archives:
                with zipfile.ZipFile(path) as z:
                    self.assertIsNone(z.testzip())
                    n=next(n for n in z.namelist() if n.endswith('LUXURY_REPORT.json'))
                    self.assertFalse(json.loads(z.read(n))['attributable_v42_pstore_text'])

    def test_adb_binary_output_and_remote_command_quoting(self):
        from unittest.mock import patch
        from tools.a31_66_collect_luxury_logs import Adb
        class Proc:
            returncode=0
            def wait(self,timeout):return 0
        seen=[]
        def popen(args,stdout,stderr):
            seen.extend(args);stdout.write(b'\x00\xffRAW');return Proc()
        with patch('tools.a31_66_collect_luxury_logs.subprocess.Popen',side_effect=popen):
            self.assertEqual(Adb('adb','serial-1').read('cat /sys/fs/pstore/console-ramoops'),(0,b'\x00\xffRAW'))
        self.assertEqual(seen,['adb','-s','serial-1','exec-out','sh','-c',"'cat /sys/fs/pstore/console-ramoops'"])

    def test_legacy_79_record_geometry_is_not_rejected(self):
        files={'dmesg-ramoops-'+str(i):b'opaque' for i in range(79)}
        with tempfile.TemporaryDirectory() as td:
            r=capture(FakeAdb(files),Path(td)/'logs',SHA)
            self.assertEqual(len(r['pstore']),79)
            self.assertNotIn('pstore_listing_error',r)

    def test_failed_boot_checksum_read_cannot_prove_written_image(self):
        fake = FakeAdb()
        original = fake.read
        def read(cmd):
            if cmd == READS['BOOT_PARTITION_SHA256.txt']:
                return 1, (SHA + '  /dev/block/by-name/boot\n').encode()
            return original(cmd)
        fake.read = read
        with tempfile.TemporaryDirectory() as td:
            r = capture(fake, Path(td)/'logs', SHA)
            self.assertEqual(r['boot_partition'], 'unavailable')
            self.assertEqual(r['outcome'], 'NO_ATTRIBUTABLE_LOG')
            self.assertEqual(r['commands']['BOOT_PARTITION_SHA256.txt']['exit_code'], 1)

    def test_initcall_evidence_requires_attributed_record(self):
        line = b'[    1.123] initcall example_probe+0x0/0x10 returned -19 after 42 usecs\n'
        self.assertEqual(classify(GOOD + line)['last_observed_initcall_returns'],
                         [{'symbol': 'example_probe', 'return_code': -19, 'duration_us': 42}])
        self.assertEqual(classify(line)['last_observed_initcall_returns'], [])
        self.assertEqual(classify(GOOD + b'4.14.186\n' + line)['last_observed_initcall_returns'], [])
