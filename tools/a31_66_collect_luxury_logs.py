# SPDX-License-Identifier: GPL-2.0
"""Read-only ADB capture with explicit stale/unattributed pstore classification.

Never flashes, reboots, mounts, clears pstore, invokes su or writes on the phone.
Raw output is private. Filename branding alone is never treated as boot evidence.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import uuid
import zipfile

RELEASE = '6.6.144-4k-LUXURY-KERNEL-made-by-ML-g6b8fa3c7e38b-dirty'
LOG_ID = 'LUXURY_A315F_V4_2_K167'
OLD_CONSOLE = '1d35b2af36a161fd1bf810b9a563b2dcaf3c34f7afb3a3bee9ff6bfee1242423'
NAME = re.compile(r'[A-Za-z0-9_.-]{1,120}\Z')
READS = {
    'READER_uname.txt': 'uname -a',
    'READER_version.txt': 'cat /proc/version',
    'READER_cmdline.txt': 'cat /proc/cmdline',
    'READER_mounts.txt': 'cat /proc/mounts',
    'READER_model.txt': 'getprop ro.product.model; getprop ro.product.device; getprop ro.boot.em.model',
    'READER_live_fdt.dtb': 'cat /sys/firmware/fdt',
    'READER_last_kmsg.raw': 'cat /proc/last_kmsg',
    'READER_bootmode.txt': 'getprop ro.bootmode; getprop ro.twrp.version',
    'READER_dmesg.txt': 'dmesg',
    'READER_iomem.txt': 'cat /proc/iomem',
    'READER_meminfo.txt': 'cat /proc/meminfo',
    'READER_bootreason.txt': 'getprop ro.boot.bootreason; getprop sys.boot.reason',
    'READER_pstore_parameters.txt': 'for f in /sys/module/pstore/parameters/*; do if [ -f "$f" ]; then printf "%s=" "${f##*/}"; cat "$f"; fi; done',

    'READER_ramoops_parameters.txt': 'for f in /sys/module/ramoops/parameters/*; do if [ -f "$f" ]; then printf "%s=" "${f##*/}"; cat "$f"; fi; done',
    'BOOT_PARTITION_SHA256.txt': 'for p in /dev/block/by-name/boot /dev/block/platform/bootdevice/by-name/boot /dev/block/platform/mtk-msdc.0/11230000.msdc0/by-name/boot; do if [ -b "$p" ]; then sha256sum "$p"; break; fi; done',
}
LIST = 'for f in /sys/fs/pstore/*; do if [ -f "$f" ]; then printf "%s\\n" "${f##*/}"; fi; done'


def classify(data, release=RELEASE, log_id=LOG_ID):
    matched = 'MATCHED_V4_2_TEXT' if log_id == LOG_ID else 'MATCHED_V4_3_1_TEXT'
    digest = hashlib.sha256(data).hexdigest()
    identity = ('Linux version '+release+' (ML@LUXURY-KERNEL)').encode() in data
    token = re.search(rb'(?:^|[\s\x00])luxury\.log_id='+log_id.encode()+rb'(?=$|[\s\x00])', data) is not None
    other_tokens = set(re.findall(rb'(?:^|[\s\x00])luxury\.log_id=([A-Za-z0-9_]+)', data))
    mixed = bool((other_tokens & {LOG_ID.encode(), b'LUXURY_A315F_V4_3_K175',
                                  b'LUXURY_A315F_V4_3_1'}) - {log_id.encode()})
    old = digest == OLD_CONSOLE or re.search(rb'4\.14\.[0-9]+', data) is not None
    if (old or mixed) and (identity or token): status = 'MIXED_OR_AMBIGUOUS'
    elif old: status = 'OLD_4_14'
    elif identity and token: status = matched
    elif identity: status = 'LUXURY_VERSION_ONLY'
    elif token: status = 'TOKEN_ONLY'
    else: status = 'UNATTRIBUTED'
    # initcall_debug output is useful only when the retained record is attributable.
    # A returned initcall is not proof of successful device initialization.
    calls = []
    if status == matched:
        for match in re.finditer(rb'(?m)^(?:[^\n]*?\] )?initcall ([A-Za-z0-9_.]+)(?:\+[^ \n]+)? returned (-?[0-9]+) after ([0-9]+) usecs', data):
            calls.append({'symbol': match[1].decode(), 'return_code': int(match[2]), 'duration_us': int(match[3])})
    stages = []
    if status == matched and log_id != LOG_ID:
        stages = [m.decode() for m in re.findall(rb'LUXURY_V43_STAGE: (ARCH_SETUP_RETURNED|CONSOLE_INIT_RETURNED|BASIC_SETUP_RETURNED)', data)]
    return {'observed_boot_stages': stages, 'last_observed_initcall_returns': calls[-16:], 'status': status, 'sha256': digest, 'bytes': len(data),
            'expected_kernel_banner': identity, 'expected_log_token': token,
            'known_previous_console': digest == OLD_CONSOLE}


def summary(files, boot_hash_output, expected_hash, log_id=LOG_ID):
    v42 = log_id == LOG_ID
    matched = 'MATCHED_V4_2_TEXT' if v42 else 'MATCHED_V4_3_1_TEXT'
    hashes = re.findall(rb'(?m)^([a-fA-F0-9]{64})\s+', boot_hash_output)
    unique = {v.decode().lower() for v in hashes}
    boot = ('matches_expected' if unique == {expected_hash} else
            'different_image' if len(unique) == 1 else
            'ambiguous' if len(unique) > 1 else 'unavailable')
    evidence = any(x['status'] == matched for x in files.values())
    return {'boot_partition': boot, ('attributable_v42_pstore_text' if v42 else 'attributable_v431_pstore_text'): evidence,
            'outcome': ('V4_2_TEXT_FOUND' if v42 else 'V4_3_1_TEXT_FOUND') if evidence else
                       'CANDIDATE_WRITTEN_NO_ATTRIBUTABLE_LOG' if boot == 'matches_expected' else
                       'NO_ATTRIBUTABLE_LOG',
            'physical_boot_success_proven': False, 'latest_attempt_proven': False,
            'note': 'Boot checksum proves bytes currently written, not execution. Reader logs describe recovery/current kernel. No-log is not proof of failure stage. Matching text identifies this candidate, not necessarily the latest attempt.'}


class Adb:
    def __init__(self, binary='adb', serial=None):
        self.prefix = [binary] + (['-s', serial] if serial else [])

    def read(self, command):
        # Commands are fixed or contain only a validated pstore basename.
        with tempfile.TemporaryFile() as stream, tempfile.TemporaryFile() as errors:
            p = subprocess.Popen(self.prefix + ['exec-out', 'sh', '-c', "'"+command+"'"],
                                 stdout=stream, stderr=errors)
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p.kill();p.wait();return 124, b'ADB_READ_TIMEOUT\n'
            if stream.tell()+errors.tell() > 8*1024*1024:
                return 125, b'ADB_READ_TOO_LARGE\n'
            stream.seek(0)
            data = stream.read()
            if p.returncode:
                errors.seek(0);data += b'\nADB_STDERR:\n'+errors.read()
            return p.returncode, data



def capture(adb, root, expected_hash, release=RELEASE, log_id=LOG_ID):
    version = 'v4.2' if log_id == LOG_ID else 'v4.3.1'
    matched = 'MATCHED_V4_2_TEXT' if log_id == LOG_ID else 'MATCHED_V4_3_1_TEXT'
    root.mkdir(parents=True, exist_ok=False)
    meta = {'schema': 1, 'expected_log_id': log_id, 'expected_release': release,
            'expected_boot_sha256': expected_hash, 'commands': {}, 'pstore': {}}
    for name, cmd in READS.items():
        code, data = adb.read(cmd)
        (root/name).write_bytes(data)
        meta['commands'][name] = {'exit_code': code, 'bytes': len(data),
                                 'sha256': hashlib.sha256(data).hexdigest()}
    code, listing = adb.read(LIST)
    (root/'READER_pstore_listing.txt').write_bytes(listing)
    meta['pstore_listing_exit_code'] = code
    names = listing.decode('utf-8', 'replace').splitlines() if code == 0 else []
    if len(names) != len(set(names)) or len(names) > 256:
        meta['pstore_listing_error'] = 'ambiguous or excessive listing'
        names = []
    for name in names:
        if not NAME.fullmatch(name) or name in ('.','..'):
            meta['pstore_listing_error'] = 'unsafe basename rejected'
            continue
        code, data = adb.read('cat /sys/fs/pstore/'+name)
        record = classify(data, release, log_id) if code == 0 else {'status': 'READ_FAILED', 'bytes': len(data)}
        record['exit_code'] = code
        # Always retain original basename and raw bytes. MATCHED is used only for validated content.
        label = 'MATCHED' if record['status'] == matched else 'RAW_'+record['status']
        target = 'LUXURY_'+version+'_'+label+'_'+name
        (root/target).write_bytes(data)
        record['capture_file'] = target;meta['pstore'][name] = record
    mounts = (root/'READER_mounts.txt').read_bytes().splitlines()
    meta['pstore_mount_observed'] = any(len(row.split()) >= 3 and
        row.split()[1:3] == [b'/sys/fs/pstore', b'pstore'] for row in mounts)
    meta['recovery_bootmode_reported'] = b'recovery' in (root/'READER_bootmode.txt').read_bytes().lower()
    meta['reader_logs_are_not_previous_boot_evidence'] = True
    # Failed ADB reads can contain partial stdout or stderr with a digest.
    # Never treat those bytes as proof of the currently written boot image.
    boot_read = meta['commands']['BOOT_PARTITION_SHA256.txt']
    boot_output = (root/'BOOT_PARTITION_SHA256.txt').read_bytes() if boot_read['exit_code'] == 0 else b''
    meta.update(summary(meta['pstore'], boot_output, expected_hash, log_id))
    (root/'LUXURY_REPORT.json').write_text(json.dumps(meta, indent=2)+'\n')
    (root/'LUXURY_RESULT.txt').write_text(meta['outcome']+'\n'+meta['note']+'\n')
    return meta


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--expected', type=Path, required=True)
    cli.add_argument('--out', type=Path, default=Path('.'))
    cli.add_argument('--serial');cli.add_argument('--adb', default='adb')
    args = cli.parse_args()
    expected = json.loads(args.expected.read_text())
    sha = expected.get('boot_sha256', '')
    log_id = expected.get('log_id', '')
    release = expected.get('kernel_release', '')
    valid_identity = ((log_id == LOG_ID and release == RELEASE) or
        (log_id == 'LUXURY_A315F_V4_3_1' and
         isinstance(release, str) and re.fullmatch(r'6\.6\.[0-9]+-4k-LUXURY-KERNEL-made-by-ML-[A-Za-z0-9._+-]+', release)))
    if not valid_identity or not isinstance(sha, str) or not re.fullmatch('[a-f0-9]{64}',sha):
        cli.error('expected.json identity is not valid for this collector')
    # ADB itself rejects multiple devices unless an explicit --serial is supplied.
    try:
        code, state = Adb(args.adb,args.serial).read('echo LUXURY_ADB_READY')
    except OSError as error:
        cli.error('Cannot start adb: '+str(error))
    if code or state.strip() != b'LUXURY_ADB_READY':
        cli.error('ADB unavailable/unauthorized/multiple devices; use --serial if needed')
    tag = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:12]
    version = 'v4.2' if log_id == LOG_ID else 'v4.3.1'
    root = args.out/('LUXURY_LOGS_'+version+'_'+tag)
    report = capture(Adb(args.adb,args.serial),root,sha,release,log_id)
    archive = Path(str(root)+'.zip')
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(root.iterdir()):z.write(p,root.name+'/'+p.name)
    print(report['outcome']);print('Send this private archive:',archive.resolve())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
