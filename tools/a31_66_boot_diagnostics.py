# SPDX-License-Identifier: GPL-2.0
"""Opt-in boot-header diagnostics; never alter payloads or verification policy."""
import hashlib

PROFILE = 'v4.1-diagnostics'
BASE_CMDLINE = b'bootopt=64S3,32N2,64N2 loop.max_part=7'
PARAMETERS = (b'ignore_loglevel', b'initcall_debug', b'printk.time=1',
              b'log_buf_len=1M', b'a31_diag.version=v4.1')
RANGES = ((64, 576), (608, 1632))


def apply(data, profile):
    if profile == 'stock':
        return data, {'profile': 'stock', 'changed': False}
    if profile != PROFILE:
        raise ValueError('unknown diagnostic profile')
    if len(data) != 33554432 or data[:8] != b'ANDROID!':
        raise ValueError('diagnostics require partition-sized A315F boot image')
    import struct
    if struct.unpack_from('<I', data, 40)[0] != 2:
        raise ValueError('diagnostics require boot header v2')
    fields = []
    for start, end in RANGES:
        field = data[start:end]
        if b'\0' not in field:
            raise ValueError('unterminated boot command line')
        value, padding = field.split(b'\0', 1)
        if any(padding):
            raise ValueError('nonzero command-line padding')
        fields.append(value)
    original = b''.join(fields)
    if original != BASE_CMDLINE:
        raise ValueError('unexpected command line or profile already applied')
    command = original + b' ' + b' '.join(PARAMETERS)
    # Keep each field NUL terminated, including the unused extended field.
    if len(command) >= RANGES[0][1] - RANGES[0][0]:
        raise ValueError('diagnostic command line exceeds primary field')
    output = bytearray(data)
    start, end = RANGES[0]
    output[start:end] = command.ljust(end - start, b'\0')
    output = bytes(output)
    # This image's boot ID hashes payloads, not the command line. It stays valid.
    if output[:64] != data[:64] or output[576:] != data[576:]:
        raise ValueError('diagnostic profile changed bytes outside primary command line')
    return output, {
        'profile': profile, 'changed': True,
        'added_parameters': [p.decode() for p in PARAMETERS],
        'kernel_ramdisk_dtb_unchanged': True,
        'header_addresses_and_boot_id_unchanged': True,
        'verification_policy_unchanged': True,
        'input_boot_sha256': hashlib.sha256(data).hexdigest(),
        'output_boot_sha256': hashlib.sha256(output).hexdigest(),
        'physical_logging_verified': False, 'bootloop_fix_verified': False,
        'limitation': 'No persistent log is guaranteed before ramoops probe or if firmware overwrites RAM.',
    }
