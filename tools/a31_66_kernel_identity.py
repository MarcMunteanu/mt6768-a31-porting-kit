# SPDX-License-Identifier: GPL-2.0
"""Check real compiled A31 branding without changing the upstream version."""
import argparse
import hashlib
import json
import os
from pathlib import Path

SUFFIX = '-4k-LUXURY-KERNEL-made-by-ML'


def verify(image, release, compile_header, user):
    if not release.startswith('6.6.144' + SUFFIX) or len(release.encode()) > 64:
        raise ValueError('unexpected kernel release, branding or UTS length')
    if any(c.isspace() for c in release):
        raise ValueError('whitespace in kernel release breaks module paths')
    banner = ('Linux version '+release+' ('+user+'@LUXURY-KERNEL)').encode()
    # Locked 6.6 links both temporary weak and final timestamped banners.
    if image.count(banner) != 2:
        raise ValueError('compiled Image does not contain the branded release/user/host')
    for line in [f'#define LINUX_COMPILE_BY "{user}"', '#define LINUX_COMPILE_HOST "LUXURY-KERNEL"']:
        if not any(row.split() == line.split() for row in compile_header.splitlines()):
            raise ValueError('generated compile identity mismatch')
    return {'kernel_release': release, 'display_name': user,
            'release_suffix': SUFFIX, 'upstream_version': '6.6.144',
            'compiled_banner_verified': True, 'image_sha256': hashlib.sha256(image).hexdigest(),
            'physical_settings_display_verified': False, 'physical_boot_verified': False}


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('kernel',type=Path);a=p.parse_args()
    print(json.dumps(verify((a.kernel/'arch/arm64/boot/Image').read_bytes(),
        (a.kernel/'include/config/kernel.release').read_text(encoding='utf-8').strip(),
        (a.kernel/'include/generated/compile.h').read_text(encoding='utf-8'),
        # The workflow sets the author name for the build and for this check.
        os.environ['KBUILD_BUILD_USER']),indent=2))
