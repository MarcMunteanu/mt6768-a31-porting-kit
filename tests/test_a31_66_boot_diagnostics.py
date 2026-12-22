# SPDX-License-Identifier: GPL-2.0
import struct
import hashlib
from unittest.mock import patch
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from a31_66_boot_diagnostics import apply, BASE_CMDLINE, PROFILE, PARAMETERS, PROFILE_V42, LOG_ID, upgrade_v42


def fixture():
    b = bytearray(33554432)
    b[:8] = b'ANDROID!'
    struct.pack_into('<I', b, 40, 2)
    b[64:576] = BASE_CMDLINE.ljust(512, b'\0')
    b[576:608] = bytes(range(32))
    b[2048:4096] = b'x' * 2048
    return bytes(b)


class Diagnostics(unittest.TestCase):
    def test_opt_in_and_default_identity(self):
        b = fixture()
        out, report = apply(b, 'stock')
        self.assertIs(out, b)
        self.assertFalse(report['changed'])

    def test_exact_params_payload_boot_id_and_addresses_preserved(self):
        b = fixture()
        out, report = apply(b, PROFILE)
        self.assertEqual(out[:64], b[:64])
        self.assertEqual(out[576:], b[576:])
        self.assertEqual(out[64:576].split(b'\0')[0], BASE_CMDLINE+b' '+b' '.join(PARAMETERS))
        self.assertEqual(apply(b, PROFILE), (out, report))
        self.assertFalse(report['physical_logging_verified'])
        self.assertFalse(report['bootloop_fix_verified'])
        self.assertRaises(ValueError, apply, out, PROFILE)

    def test_drift_and_invalid_headers_fail_closed(self):
        b = fixture()
        cases = [b[:-1], b'x'+b[1:], b[:40]+struct.pack('<I', 3)+b[44:],
                 b[:64]+b'quiet'+b[69:], b[:608]+b'x'+b[609:],
                 b[:64]+b'x'*512+b[576:], b[:100]+b'x'+b[101:]]
        for case in cases:
            with self.subTest(size=len(case)):
                self.assertRaises(ValueError, apply, case, PROFILE)
        self.assertRaises(ValueError, apply, b, 'unknown')


class LuxuryV42(unittest.TestCase):
    def test_v42_marker_and_payload_identity(self):
        source=fixture();out,report=apply(source,PROFILE_V42)
        self.assertIn(('luxury.log_id='+LOG_ID).encode(),out[64:576])
        self.assertIn(b'a31_diag.version=v4.2',out[64:576])
        self.assertEqual(source[:64]+source[576:],out[:64]+out[576:])
        self.assertRaises(ValueError,apply,out,PROFILE_V42)

    def test_upgrade_strict_source_hash_and_actual_header_transition(self):
        source,_=apply(fixture(),PROFILE)
        self.assertRaises(ValueError,upgrade_v42,source)
        with patch('a31_66_boot_diagnostics.V41_SHA256',hashlib.sha256(source).hexdigest()):
            out,report=upgrade_v42(source)
            self.assertEqual(out,apply(fixture(),PROFILE_V42)[0])
            self.assertEqual(report['log_id'],LOG_ID)
            self.assertRaises(ValueError,upgrade_v42,source[:-1]+b'x')
