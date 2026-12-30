import subprocess
import tempfile
from pathlib import Path
import unittest
from tools import a31_66_collect_property_contexts as tool

KEY='init.svc.vendor.wvkprov_server_hal'

class Tests(unittest.TestCase):
    def test_identical_and_conflicting_duplicates_detected(self):
        for second in ('u:object_r:test_prop:s0','u:object_r:other_prop:s0'):
            data={'system/plat_property_contexts':(KEY+' u:object_r:test_prop:s0\n').encode(),
                  'vendor/vendor_property_contexts':(KEY+' '+second+'\n').encode()}
            r=tool.audit(data)
            self.assertEqual(len(r['duplicates']),1)
            self.assertEqual(r['duplicates'][0]['identical_definitions'],second=='u:object_r:test_prop:s0')

    def test_exact_and_prefix_are_not_false_duplicates(self):
        r=tool.audit({'a':b'foo u:object_r:x:s0 exact string\nfoo u:object_r:x:s0 prefix string\n# foo ignored\n'})
        self.assertEqual(r['duplicates'],[])

    def test_missing_groups_not_reported_as_complete(self):
        calls=[]
        def fake(args,**kwargs):
            calls.append(args)
            if args[-1]=='get-state':return subprocess.CompletedProcess(args,0,b'device\n',b'')
            if args[-1].startswith('find /system/etc/selinux '):
                return subprocess.CompletedProcess(args,0,b'/system/etc/selinux/plat_property_contexts\n',b'')
            if args[-1].startswith('cat '):return subprocess.CompletedProcess(args,0,b'foo u:object_r:x:s0\n',b'')
            return subprocess.CompletedProcess(args,1,b'',b'not mounted')
        with tempfile.TemporaryDirectory() as d:
            r=tool.collect('adb',None,Path(d)/'out.zip',fake)
            self.assertFalse(r['collection_complete']);self.assertEqual(r['files_audited'],1)
        self.assertFalse(any('reboot' in a or 'remount' in a or 'pull' in a or 'root' in a for a in calls))
        self.assertTrue(all(a[1] in ('get-state','shell','exec-out') for a in calls))

    def test_unauthorized_device_stops_before_reading(self):
        def fake(args,**kwargs):return subprocess.CompletedProcess(args,1,b'unauthorized',b'')
        with self.assertRaises(RuntimeError):tool.collect('adb',None,'unused.zip',fake)

    def test_unexpected_remote_path_is_rejected(self):
        def fake(args,**kwargs):
            out=b'device\n' if args[-1]=='get-state' else b'/data/secret_property_contexts\n'
            return subprocess.CompletedProcess(args,0,out,b'')
        with self.assertRaises(ValueError):tool.collect('adb',None,'unused.zip',fake)

if __name__=='__main__':unittest.main()
