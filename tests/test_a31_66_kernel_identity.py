# SPDX-License-Identifier: GPL-2.0
import unittest
from tools.a31_66_kernel_identity import verify, SUFFIX

class Identity(unittest.TestCase):
    def test_real_banner_and_generated_identity_required(self):
        for user in ('ML', 'LUXURY KERNEL made by ML×MM'):
            with self.subTest(user=user):
                self.check(user)

    def check(self, user):
        r='6.6.144'+SUFFIX+'-g123456789abc-dirty'
        h='#define LINUX_COMPILE_BY\t"'+user+'"\n#define LINUX_COMPILE_HOST\t"LUXURY-KERNEL"\n'
        temporary=('Linux version '+r+' ('+user+'@LUXURY-KERNEL) (clang) # SMP PREEMPT \n\0').encode()
        final=('Linux version '+r+' ('+user+'@LUXURY-KERNEL) (clang) #1 SMP PREEMPT Tue Dec 22 10:00:00 UTC 2026\n\0').encode()
        b=temporary+final
        self.assertTrue(verify(b,r,h,user)['compiled_banner_verified'])
        for image,release,header in [(b'',r,h),(temporary,r,h),(final,r,h),(b+b,r,h),(b,r,h.replace('ML','runner')),
                (b,r,h.replace(user,'someone')),(b.replace(user.encode(),b'someone'),r,h),
                (b,r.replace('6.6.144','6.6.58'),h),(b,r+'x'*64,h),(b,r+' space',h)]:
            with self.subTest(release=release):
                self.assertRaises(ValueError,verify,image,release,header,user)
