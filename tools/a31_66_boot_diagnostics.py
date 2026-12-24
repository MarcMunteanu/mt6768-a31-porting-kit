# SPDX-License-Identifier: GPL-2.0
"""Opt-in boot-header diagnostics; never alter payloads or verification policy."""
import hashlib

PROFILE = 'v4.1-diagnostics'
PROFILE_V42 = 'v4.2-luxury-logs'
LOG_ID = 'LUXURY_A315F_V4_2_K167'
PROFILE_V43 = 'v4.3.1-luxury-logs'
LOG_ID_V43 = 'LUXURY_A315F_V4_3_1'
V41_SHA256 = '264bda355fb73d57cecd64148ab36b9a976f891959a052da0697c5408c4ca05a'
BASE_CMDLINE = b'bootopt=64S3,32N2,64N2 loop.max_part=7'
PARAMETERS = (b'ignore_loglevel', b'initcall_debug', b'printk.time=1',
              b'log_buf_len=1M', b'a31_diag.version=v4.1')
RANGES = ((64, 576), (608, 1632))


def apply(data, profile):
    if profile == 'stock':
        return data, {'profile': 'stock', 'changed': False}
    if profile not in (PROFILE, PROFILE_V42, PROFILE_V43):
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
    parameters = PARAMETERS if profile == PROFILE else PARAMETERS[:-1] + (
        b'a31_diag.version=v4.2', ('luxury.log_id='+LOG_ID).encode())
    if profile == PROFILE_V43:
        import gzip
        size = struct.unpack_from('<I', data, 8)[0]
        if not 0 < size <= len(data) - 2048:
            raise ValueError('invalid kernel payload size')
        image = gzip.decompress(data[2048:2048 + size])
        for stage in (b'ARCH_SETUP_RETURNED', b'CONSOLE_INIT_RETURNED', b'BASIC_SETUP_RETURNED'):
            if b'LUXURY_V43_STAGE: ' + stage not in image:
                raise ValueError('v4.3.1 requires newly instrumented Image')
        parameters = PARAMETERS[:-1] + (
            b'a31_diag.version=v4.3.1', ('luxury.log_id='+LOG_ID_V43).encode())
    # Historical A31 tests report a bootloop even on the working 4.14
    # kernel when ramoops geometry is forced through the command line.
    if any(p.startswith(b'ramoops.') for p in parameters):
        raise ValueError('A31 diagnostics must not override ramoops geometry')
    command = original + b' ' + b' '.join(parameters)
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
        'added_parameters': [p.decode() for p in parameters],
        'kernel_ramdisk_dtb_unchanged': True,
        'header_addresses_and_boot_id_unchanged': True,
        'verification_policy_unchanged': True,
        'input_boot_sha256': hashlib.sha256(data).hexdigest(),
        'output_boot_sha256': hashlib.sha256(output).hexdigest(),
        'physical_logging_verified': False, 'bootloop_fix_verified': False,
        'limitation': 'No persistent log is guaranteed before ramoops probe or if firmware overwrites RAM.',
    }


def upgrade_v42(data):
    """Upgrade only the exact accepted private #167 LUXURY v4.1 image."""
    if hashlib.sha256(data).hexdigest() != V41_SHA256:
        raise ValueError('v4.2 upgrade requires the exact verified LUXURY v4.1 image')
    expected = BASE_CMDLINE + b' ' + b' '.join(PARAMETERS)
    if data[64:576] != expected.ljust(512, b'\0') or any(data[608:1632]):
        raise ValueError('unexpected verified v4.1 diagnostic command line')
    base = bytearray(data)
    base[64:576] = BASE_CMDLINE.ljust(512, b'\0')
    output, report = apply(bytes(base), PROFILE_V42)
    assert output[:64] == data[:64] and output[576:] == data[576:]
    report.update(input_boot_sha256=V41_SHA256, log_id=LOG_ID,
                  upgrade_from='LUXURY-v4.1 (#167; owner alias v4.1.1)')
    return output, report
