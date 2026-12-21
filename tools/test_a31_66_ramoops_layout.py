# SPDX-License-Identifier: GPL-2.0
import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from a31_66_ramoops_layout import (patch_source, transform_dtb, RAMOOPS, PROPERTY,
                                  VALUES, DECL, GUARD_ANCHOR, DUMP, PMSG, END)
from a31_66_first_boot_memory import transform
from test_a31_66_first_boot_memory import fixture
from a31_66_rtc_dedup import parse, cell

# Small native probe excerpt. CI additionally patches and compiles the actual
# source-locked ARM64 kernel, which is the authoritative integration test.
NATIVE = DECL + '''
''' + GUARD_ANCHOR + '''
		pdata->record_size = rounddown_pow_of_two(pdata->record_size);
	paddr = cxt->phys_addr;
''' + DUMP + '''
	err = ramoops_init_przs("dmesg", dev, cxt, &cxt->dprzs, &paddr,
				dump_mem_sz, cxt->record_size,
				&cxt->max_dump_cnt, 0, 0);
	if (err) goto fail_init;
	err = ramoops_init_prz("console", dev, cxt, &cxt->cprz, &paddr,
			       cxt->console_size, 0);
	if (err) goto fail_init;
''' + PMSG + '''
	cxt->max_ftrace_cnt = (cxt->flags & RAMOOPS_FLAG_FTRACE_PER_CPU)
				? nr_cpu_ids : 1;
	err = ramoops_init_przs("ftrace", dev, cxt, &cxt->fprzs, &paddr,
				cxt->ftrace_size, -1,
				&cxt->max_ftrace_cnt, LINUX_VERSION_CODE,
				(cxt->flags & RAMOOPS_FLAG_FTRACE_PER_CPU)
					? PRZ_FLAG_NO_LOCK : 0);
	if (err) goto fail_init;
''' + END + '''
	return 0;
fail_init:
fail_out:
	return err;
'''

HOST = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define EINVAL 22
#define RAMOOPS_FLAG_FTRACE_PER_CPU 1
#define LINUX_VERSION_CODE 0x60690
#define PRZ_FLAG_NO_LOCK 1
#define nr_cpu_ids 8
#define pr_info(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_of_node(d) (d)
typedef uint64_t phys_addr_t;
struct device { int enabled, machine; };
struct zone { int unused; };
struct pdata { uint64_t mem_address; size_t mem_size, record_size, console_size,
 ftrace_size, pmsg_size; int mem_type, flags; struct {int ecc_size;} ecc_info; };
struct context { uint64_t phys_addr; size_t size, record_size, console_size,
 ftrace_size, pmsg_size; int flags; struct zone **dprzs, **fprzs, *cprz, *mprz;
 unsigned int max_dump_cnt, max_ftrace_cnt; struct {void *data;} pstore; };
static int machine;
static int allocations;
static int of_property_read_bool(struct device *d, const char *p) {(void)p; return d->enabled;}
static int of_machine_is_compatible(const char *s) {(void)s; return machine;}
static int is_power_of_2(size_t n) {return n && !(n & (n - 1));}
static size_t rounddown_pow_of_two(size_t n) {size_t v=1; while(v <= n/2) v*=2; return v;}
static int record(const char *n, struct context *c, uint64_t *p, size_t size) {
 if (*p<c->phys_addr || *p+size>c->phys_addr+c->size) return -22;
 printf("%s %llx %zx\n",n,(unsigned long long)*p,size); *p+=size; allocations++; return 0;
}
static int ramoops_init_prz(const char *n, struct device *d, struct context *c,
 struct zone **z, uint64_t *p, size_t s, unsigned sig) {
 (void)d;(void)z;(void)sig;return record(n,c,p,s);
}
static int ramoops_init_przs(const char *n, struct device *d, struct context *c,
 struct zone ***z, uint64_t *p, size_t s, long rec, unsigned *cnt,unsigned sig,unsigned fl) {
 (void)d;(void)z;(void)sig;(void)fl;
 if(rec>0) *cnt=s/(size_t)rec;
 return record(n,c,p,s);
}
static int probe(struct device *dev,struct pdata *pdata,struct context *cxt) {
 size_t dump_mem_sz;
'''


class LayoutTests(unittest.TestCase):
    def test_dtb_exact_delta(self):
        before, _ = transform(fixture())
        after, report = transform_dtb(before)
        expected = copy.deepcopy(parse(before)[1])
        expected[RAMOOPS].update({k: cell(v) for k,v in VALUES.items()})
        expected[RAMOOPS][PROPERTY] = b""
        self.assertEqual(parse(after)[1], expected)
        self.assertEqual(report["console"], ["0x4d05f000", "0x40000"])
        self.assertEqual(report["pmsg"], ["0x4d0e0000", "0x10000"])
        self.assertFalse(report["physical_logging_verified"])
        self.assertEqual(expected[RAMOOPS]["no-map"], b"")

    def test_reject_dtb_drift_and_duplicate(self):
        for key,value in [("reg",cell(0)),("record-size",cell(1)),("reusable",b"")]:
            self.assertRaises(ValueError, transform_dtb,
                fixture(lambda n:n[RAMOOPS].update({"no-map":b"",key:value})))
        source,_=transform(fixture())
        self.assertRaises(ValueError,transform_dtb,transform_dtb(source)[0])

    def test_reject_source_drift(self):
        self.assertRaises(ValueError,patch_source,NATIVE.replace('"dmesg"','"dump"'))
        self.assertRaises(ValueError,patch_source,NATIVE+PMSG)
        self.assertRaises(ValueError,patch_source,patch_source(NATIVE))

    def test_compiled_allocator_and_fail_closed_guard(self):
        tail = r'''
}
int main(int argc,char **argv) {
 if(argc!=4) return 9;
 int legacy=atoi(argv[1]), bad=atoi(argv[2]); machine=atoi(argv[3]);
 struct device dev={legacy,machine};
 struct pdata pd={.mem_address=0x4d010000,.mem_size=0xe0000,.record_size=0x1000,
  .console_size=0x40000,.ftrace_size=0x1000,.pmsg_size=0x10000};
 switch(bad) {
 case 1:pd.mem_address++;break; case 2:pd.mem_size++;break;
 case 3:pd.record_size++;break; case 4:pd.console_size++;break;
 case 5:pd.ftrace_size++;break; case 6:pd.pmsg_size++;break;
 case 7:pd.mem_type=1;break;case 8:pd.ecc_info.ecc_size=16;break;
 case 9:pd.flags=1;break;
 }
 struct context ctx={.phys_addr=pd.mem_address,.size=pd.mem_size,
  .record_size=pd.record_size,.console_size=pd.console_size,
  .ftrace_size=pd.ftrace_size,.pmsg_size=pd.pmsg_size};
 int ret=probe(&dev,&pd,&ctx);
 if(ret) {if(allocations) return 10;return 22;}
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); (p/"probe.c").write_text(HOST+patch_source(NATIVE)+tail)
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(p/"probe.c"),"-o",str(p/"probe")],check=True)
            def run(enabled,bad=0,machine=1):
                return subprocess.run([str(p/"probe"),str(enabled),str(bad),str(machine)],capture_output=True,text=True)
            old=run(0)
            self.assertEqual(old.returncode,0)
            self.assertEqual(old.stdout.splitlines(),["dmesg 4d010000 8f000","console 4d09f000 40000",
                                                     "pmsg 4d0df000 10000","ftrace 4d0ef000 1000"])
            new=run(1)
            self.assertEqual(new.returncode,0)
            self.assertEqual(new.stdout.splitlines(),["dmesg 4d010000 4f000","console 4d05f000 40000",
                                                     "ftrace 4d0df000 1000","pmsg 4d0e0000 10000"])
            # The preserved bootloader interval 0x4d09f000..0x4d0df000 is never requested.
            for bad in range(1,10):
                r=run(1,bad)
                self.assertEqual((r.returncode,r.stdout),(22,""),bad)
            r=run(1,machine=0)
            self.assertEqual((r.returncode,r.stdout),(22,""))
            self.assertEqual(run(0,machine=0).returncode,0)


if __name__ == "__main__":
    unittest.main()
