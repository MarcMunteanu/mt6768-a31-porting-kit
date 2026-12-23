import gzip
import stat
import unittest
from tools.a31_66_ramdisk_modules import insert
from tools.a31_66_system_erofs import _parse


def entry(name, mode, data=b"", inode=1):
    name = name.encode() + b"\0"
    fields = [inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0]
    head = b"070701" + b"".join(("%08x" % x).encode() for x in fields) + name
    return head + bytes(-len(head) % 4) + data + bytes(-len(data) % 4)


class RamdiskModulesTests(unittest.TestCase):
    def setUp(self):
        raw = entry("init", stat.S_IFREG | 0o755, b"original")
        raw += entry("TRAILER!!!", 0, inode=2)
        self.stock = gzip.compress(raw + bytes(-len(raw) % 512), mtime=0)
        self.modules = {"a.ko": b"module", "modules.load": b"a.ko\n",
                        "modules.dep": b"a.ko:\n", "modules.alias": b"",
                        "modules.softdep": b""}

    def test_roundtrip_and_determinism(self):
        result = insert(self.stock, self.modules)
        self.assertEqual(result, insert(self.stock, self.modules))
        entries, _ = _parse(gzip.decompress(result))
        actual = {e["name"]: e for e in entries}
        self.assertEqual(actual["init"]["data"], b"original")
        for name, data in self.modules.items():
            self.assertEqual(actual["lib/modules/" + name]["data"], data)

    def test_dependency_order(self):
        modules = dict(self.modules, **{"b.ko": b"provider",
                       "modules.load": b"b.ko\na.ko\n",
                       "modules.dep": b"a.ko: b.ko\nb.ko:\n"})
        insert(self.stock, modules)
        for bad in (b"a.ko: missing.ko\nb.ko:\n",
                    b"a.ko:\nb.ko: a.ko\n", b"a.ko:\n"):
            with self.assertRaises(ValueError):
                insert(self.stock, dict(modules, **{"modules.dep": bad}))

    def test_refuse_existing_modules(self):
        with self.assertRaises(ValueError):
            insert(insert(self.stock, self.modules), self.modules)

    def test_reject_unsafe_names_and_incomplete_indexes(self):
        for mutation in ({"../a.ko": b"x"}, {"modules.load": b"missing.ko\n"}):
            with self.assertRaises(ValueError):
                insert(self.stock, dict(self.modules, **mutation))
        incomplete = dict(self.modules)
        del incomplete["modules.dep"]
        with self.assertRaises(ValueError):
            insert(self.stock, incomplete)
