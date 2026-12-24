#!/usr/bin/env python3
"""Opt-in raw ARM64 entry experiment; never modify the canonical Image."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

def transform(image):
    if len(image) < 64 or image[56:60] != b"ARMd":
        raise ValueError("invalid ARM64 Image")
    first, second = struct.unpack_from("<II", image)
    if first != 0xfa405a4d or second >> 26 != 0b000101:
        raise ValueError("expected EFI MZ instruction followed by unconditional B")
    if not struct.unpack_from("<I", image, 60)[0]:
        raise ValueError("expected EFI header offset")
    imm = second & 0x3ffffff
    if imm & 0x2000000:
        imm -= 0x4000000
    target = 4 + imm * 4
    if not 64 <= target < len(image) or target % 4:
        raise ValueError("entry target outside executable Image")
    if target >= (1 << 27):
        raise ValueError("entry target exceeds signed ARM64 branch range")
    replacement = 0x14000000 | (target // 4)
    output = struct.pack("<I", replacement) + image[4:]
    return output, {"profile": "legacy-raw-entry-experimental",
                    "target_offset": target,
                    "input_sha256": hashlib.sha256(image).hexdigest(),
                    "output_sha256": hashlib.sha256(output).hexdigest(),
                    "efi_boot_supported": False,
                    "physical_boot_verified": False}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--report", required=True, type=Path)
    a = p.parse_args()
    if len({a.image.resolve(), a.output.resolve(), a.report.resolve()}) != 3:
        p.error("input, output and report must be distinct")
    output, report = transform(a.image.read_bytes())
    with a.output.open("xb") as f:
        f.write(output)
    with a.report.open("x") as f:
        json.dump(report, f, indent=2)

if __name__ == "__main__":
    main()
