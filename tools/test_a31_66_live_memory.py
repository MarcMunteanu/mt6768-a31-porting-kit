import copy
import json
import struct
import unittest
from a31_66_live_memory import ownership_geometry, PSTORE, RAMOOPS, DTB_SLOT


def props(base, size, compatible, **other):
    return {"reg": struct.pack(">QQ", base, size), "compatible": compatible, **other}


class HandoffGeometryTests(unittest.TestCase):
    def setUp(self):
        self.candidate = {RAMOOPS: props(0x4d010000, 0xe0000, b"ramoops\0",
            **{k: struct.pack(">I", n) for k, n in
               [("record-size", 0x20000), ("console-size", 0x40000), ("pmsg-size", 0x40000)]})}
        self.live = {PSTORE: props(0x4d010000, 0xe0000, b"mediatek,pstore\0", **{"no-map": b""}),
            DTB_SLOT: props(0x4bc80000, 0x80000, b"mediatek,dtb_addr_mrdump\0")}

    def test_geometry_does_not_promote_to_ownership(self):
        before = copy.deepcopy((self.candidate, self.live))
        result = ownership_geometry(self.candidate, self.live, 152906)
        self.assertEqual(result["dt_table_remaining_bytes"], 371382)
        self.assertFalse(result["ownership_transition_verified"])
        self.assertFalse(result["physical_handoff_verified"])
        self.assertEqual(before, (self.candidate, self.live))

    def test_slot_boundary(self):
        ownership_geometry(self.candidate, self.live, 0x80000)
        for size in [0, -1, 64, True, 0x80001, 1.5]:
            with self.assertRaises(ValueError):
                ownership_geometry(self.candidate, self.live, size)

    def test_shift_size_and_attributes_are_not_aliases(self):
        for key in [PSTORE, DTB_SLOT]:
            for field, value in [("reg", struct.pack(">QQ", 0x4d010001, 0xe0000)),
                                 ("reg", bytes(8)), ("compatible", b"other\0")]:
                live = copy.deepcopy(self.live)
                live[key][field] = value
                with self.assertRaises(ValueError):
                    ownership_geometry(self.candidate, live, 152906)
        for mutation in [lambda p:p.pop("no-map"), lambda p:p.update(reusable=b"")]:
            live = copy.deepcopy(self.live)
            mutation(live[PSTORE])
            with self.assertRaises(ValueError):
                ownership_geometry(self.candidate, live, 152906)

    def test_private_properties_not_serialized(self):
        self.live["/chosen"] = {"bootargs": b"PRIVATE_SENTINEL"}
        self.live[PSTORE]["private"] = b"PRIVATE_SENTINEL"
        result = ownership_geometry(self.candidate, self.live, 152906)
        self.assertNotIn("PRIVATE_SENTINEL", json.dumps(result))
        self.assertNotIn("/chosen", json.dumps(result))

    def test_oversized_or_malformed_logger_rejected(self):
        for raw in [struct.pack(">I", 0x100000), struct.pack(">I", 3), b"", bytes(8)]:
            candidate = copy.deepcopy(self.candidate)
            candidate[RAMOOPS]["pmsg-size"] = raw
            with self.assertRaises(ValueError):
                ownership_geometry(candidate, self.live, 152906)


if __name__ == "__main__":
    unittest.main()
