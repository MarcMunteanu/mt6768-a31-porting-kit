#!/usr/bin/env python3
"""V71 controlled-test packaging. No device access or guaranteed recovery."""
import argparse
import hashlib
import gzip
import json
from pathlib import Path
if __package__:
    from . import a31_66_donor_boot as donor_boot
    from .a31_66_pmic_reset import verify_elf
    from .a31_66_android_ramdisk import entries
else:
    import a31_66_donor_boot as donor_boot
    from a31_66_pmic_reset import verify_elf
    from a31_66_android_ramdisk import entries

REQUIRED = {
    b'a31_diag_restart.restart_after': b'300',
    b'a31_diag_restart.to_recovery': b'1',
    b'a31_diag_restart.stay_awake': b'1',
    b'mtk_wdt.nowayout': b'1',
    b'mmc_block.a31_readonly': b'1',
    b'panic': b'3',
}

def controlled_cmdline(boot):
    """Replace every conflicting option; preserve every payload byte."""
    donor_boot.repack.parse_boot_v2(boot)
    start, stop = donor_boot.CMDLINE
    original = boot[start:stop].split(b'\0', 1)[0]
    kept = [x for x in original.split() if x.split(b'=', 1)[0] not in REQUIRED]
    command = b' '.join(kept + [k+b'='+v for k,v in REQUIRED.items()])
    if len(command) >= stop-start:
        raise ValueError('V71 command line too long; refusing truncation')
    return boot[:start]+command.ljust(stop-start,b'\0')+boot[stop:],command.decode()

def build(donor, image, dtb, vmlinux, config):
    verify_elf(vmlinux)
    for option in ('CONFIG_KEYBOARD_MTK_PMIC=y','CONFIG_MEDIATEK_WATCHDOG=y'):
        if option not in config.splitlines():
            raise ValueError('V71 requires built-in '+option)
    for param in REQUIRED:
        if param != b'panic' and param not in image:
            raise ValueError('Image lacks V71 parameter '+param.decode())
    output, report = donor_boot.build(donor,image,dtb,'boot',restart_after=300,block_writes=True)
    output, command = controlled_cmdline(output)
    report['cmdline']=command
    report['sha256']['output']=hashlib.sha256(output).hexdigest()
    report.update(profile='V71-controlled-300s',hardware_reset_verified=False,
                  usb_recovery_verified=False,test_ready=False,
                  note='Offline candidate only; physical reset/watchdog validation required. Not daily-use.')
    return output, report

def verify_donor_modules(donor, allowed_hashes):
    """Never carry old embedded modules into a different compiled Image."""
    info=donor_boot.repack.parse_boot_v2(donor)
    ramdisk=gzip.decompress(donor[info['ramdisk_offset']:info['ramdisk_offset']+info['ramdisk_size']])
    checked=0
    for _,name,body in entries(ramdisk):
        if name.endswith(b'.ko'):
            if hashlib.sha256(body).hexdigest() not in allowed_hashes:
                raise ValueError('Donor embeds a module absent from the matched bundle: '+name.decode(errors='replace'))
            checked+=1
    return checked

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('donor','bundle','out','report'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--commit',required=True)
    args=parser.parse_args()
    image,dtb,provenance=donor_boot.repack.matched_inputs(args.bundle,args.commit,('EROFS_FS',))
    donor=args.donor.read_bytes()
    module_hashes={hashlib.sha256(p.read_bytes()).hexdigest() for p in args.bundle.rglob('*.ko')}
    module_count=verify_donor_modules(donor,module_hashes)
    output,report=build(donor,image,dtb,(args.bundle/'vmlinux').read_bytes(),
                        (args.bundle/'.config').read_text())
    report['embedded_modules_matched']=module_count
    args.out.write_bytes(output)
    args.report.write_text(json.dumps({**provenance,**report},indent=2)+'\n')
    print('V71 offline candidate written; physical reset/USB recovery NOT verified')

if __name__=='__main__':main()
