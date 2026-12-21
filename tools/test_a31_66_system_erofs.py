import gzip
import unittest

from a31_66_system_erofs import _fstab, _parse, _rewrite_cpio, transform


SYSTEM = (b"system\t/system\text4\tro\twait,,avb=vbmeta,logical,first_stage_mount,"
          b"avb_keys=/avb/q-gsi.avbpubkey:/avb/r-gsi.avbpubkey:/avb/s-gsi.avbpubkey\n")
FSTAB = b"# source\n" + SYSTEM + b"vendor /vendor ext4 ro wait,avb,logical,first_stage_mount\n"


def fixture(crc=False, duplicate=False, fstab=FSTAB):
    entries = [("dev", b"", 0o040755), ("init", b"ELF payload\x00\xff", 0o100750),
               ("fstab.mt6768", fstab, 0o100640), ("other", b"unrelated data", 0o100600)]
    if duplicate:
        entries.append(entries[2])
    entries.append(("TRAILER!!!", b"", 0))
    result = bytearray()
    for number, (name, data, mode) in enumerate(entries, 1):
        encoded = name.encode() + b"\0"
        fields = [number, mode, 1000, 2000, 1, 123456, len(data), 0, 0, 0, 0,
                  len(encoded), (sum(data) & 0xffffffff) if crc else 0]
        result += b"070702" if crc else b"070701"
        result += b"".join(f"{value:08x}".encode() for value in fields)
        result += encoded
        result += bytes(-len(result) % 4)
        result += data
        result += bytes(-len(result) % 4)
    result += bytes(-len(result) % 512)
    return bytes(result)


class SystemErofs(unittest.TestCase):
    def test_fallback_preserves_existing_security_and_all_other_lines(self):
        new = _fstab(FSTAB)
        erofs = SYSTEM.replace(b"\text4\t", b"\terofs\t")
        self.assertEqual(new, b"# source\n" + erofs + FSTAB[len(b"# source\n"):])
        self.assertEqual(new.count(b"avb=vbmeta"), 2)
        self.assertEqual(new.count(b"avb_keys="), 2)
        self.assertIn(SYSTEM, new)
        self.assertEqual(_fstab(FSTAB.replace(b"\n", b"\r\n")), new.replace(b"\n", b"\r\n"))

    def test_newc_and_crc_roundtrip_preserves_metadata_and_non_target_encoding(self):
        for crc in (False, True):
            with self.subTest(crc=crc):
                source = fixture(crc)
                result, original, updated, count = _rewrite_cpio(source)
                self.assertEqual(original, FSTAB)
                self.assertEqual(updated, _fstab(FSTAB))
                self.assertEqual(count, 4)
                before, block = _parse(source)
                after, other_block = _parse(result)
                self.assertEqual(block, other_block)
                self.assertEqual(len(result) % 512, 0)
                for a, b in zip(before, after):
                    if a["name"] == "fstab.mt6768":
                        for index in set(range(13)) - {6, 12}:
                            self.assertEqual(a["fields"][index], b["fields"][index])
                    else:
                        self.assertEqual(a["encoded"], b["encoded"])
                self.assertRaises(ValueError, _rewrite_cpio, result)

    def test_reject_ambiguous_or_changed_fstab(self):
        for data in (FSTAB + SYSTEM, FSTAB.replace(b"ext4", b"erofs", 1),
                     FSTAB.replace(b"avb=vbmeta,", b"", 1),
                     FSTAB.replace(b"\tro\t", b"\trw\t", 1),
                     FSTAB.replace(b"system\t/system", b"other\t/system", 1),
                     FSTAB.replace(b"/avb/q-gsi.avbpubkey", b"/unknown/key", 1)):
            with self.subTest(data=data[:60]):
                self.assertRaises(ValueError, _fstab, data)

    def test_reject_unsupported_corrupt_or_ambiguous_archives(self):
        self.assertRaises(ValueError, _parse, fixture()[:-15])
        self.assertRaises(ValueError, _parse, b"070707" + fixture()[6:])
        self.assertRaises(ValueError, _parse, fixture(duplicate=True))
        self.assertRaises(ValueError, _parse, fixture() + b"unexpected")
        broken = bytearray(fixture(crc=True))
        location = broken.index(b"unrelated data")
        broken[location] ^= 1
        self.assertRaisesRegex(ValueError, "CRC", _parse, bytes(broken))
        broken = bytearray(fixture())
        broken[102:110] = b"00000001"
        self.assertRaisesRegex(ValueError, "checksum", _parse, bytes(broken))
        # Even distinct raw names must not alias the same unpacked path.
        ambiguous = fixture().replace(b"other\0", b"./her\0", 1)
        self.assertRaisesRegex(ValueError, "ambiguous", _parse, ambiguous)

    def test_public_transform_rejects_unpinned_payload(self):
        self.assertRaisesRegex(ValueError, "unreviewed", transform, gzip.compress(fixture(), mtime=0))
        self.assertRaisesRegex(ValueError, "unreviewed", transform, b"not gzip")


if __name__ == "__main__":
    unittest.main()
