#!/usr/bin/env python3
"""MT6768 native PWRAP register lookup, with explicit unsupported registers.

The result is a compile-only adapter, not a new OF binding. Equal names
are address evidence, not proof of equivalent register semantics.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

NATIVE = "707a84afdb2e7e62fc0bc5c4516d9877c65eaba4fe2d89ec7c9c5b963876b827"
STOCK = "f588a8479c572d2774e961562635730a088adc71dae3de415f8898ecd1283768"
ALIASES = {"HIPRIO_ARB_EN":"HPRIO_ARB_EN","INT_EN":"INT0_EN",
           "INT_FLG_RAW":"INT0_FLG_RAW","INT_FLG":"INT0_FLG",
           "INT_CLR":"INT0_CLR","WDT_SRC_EN":"WDT_SRC_EN_0"}
REQUIRED = {"MUX_SEL":0,"WRAP_EN":4,"DIO_EN":8,"INIT_DONE2":0x94,
            "WACS2_CMD":0xc20,"WACS2_RDATA":0xc24,"WACS2_VLDCLR":0xc28}
UNSUPPORTED = {"CSLEXT_START","CSLEXT_END","STAUPD_PRD","SIDLY"}


def generate(native, stock):
    if hashlib.sha256(native).hexdigest()!=NATIVE or hashlib.sha256(stock).hexdigest()!=STOCK:
        raise ValueError("unreviewed sources")
    source = native.decode()
    enum = re.search(r'enum pwrap_regs\s*\{(.*?)\};',source,re.S)[1]
    clean = re.sub(r'/\*.*?\*/','',enum,flags=re.S)
    names = [s.strip() for s in clean.split(',') if s.strip()]
    if len(names)!=146 or len(set(names))!=146 or any(not re.fullmatch(r'PWRAP_\w+',s) for s in names):
        raise ValueError("unexpected native enum")
    rows = re.findall(r'^#define PMIC_WRAP_(\w+)\s+\(\(UINT32P\)\(PMIC_WRAP_BASE\+(0x[0-9a-fA-F]+)\)\)',stock.decode(),re.M)
    registers = {n:int(v,16) for n,v in rows}
    if len(rows)!=len(registers) or len(registers)!=257:
        raise ValueError("unexpected stock register inventory")
    mapped = {}
    for key in names:
        name=key.removeprefix("PWRAP_")
        if name in UNSUPPORTED:
            continue
        stockname=ALIASES.get(name,name)
        if stockname in registers:
            mapped[name]=registers[stockname]
    if len(mapped)!=109 or len(set(mapped.values()))!=109:
        raise ValueError("unexpected native lookup coverage")
    if any(v%4 or not 0<=v<=0xffc for v in mapped.values()):
        raise ValueError("offset outside first 4K window")
    if any(mapped.get(k)!=v for k,v in REQUIRED.items()):
        raise ValueError("WACS transport layout mismatch")
    # Do not represent an unmapped enum as offset zero.
    function = """
/* A31 stock-backed register lookup; no driver match or MMIO operations. */
static int __used a31_pwrap_mt6768_reg_offset(enum pwrap_regs reg)
{
	switch (reg) {
""" + "".join("\tcase PWRAP_"+k+": return 0x%03x;\n"%v for k,v in mapped.items()) + """	default: return -EOPNOTSUPP;
	}
}
"""
    test = "#include <assert.h>\n#include <errno.h>\n#include <stdio.h>\n#define __used\n"
    test += "enum pwrap_regs {"+enum+"};\n"+function
    test += "int main(void) {\n"
    for key in names:
        name=key.removeprefix("PWRAP_")
        expected=str(mapped[name]) if name in mapped else "-EOPNOTSUPP"
        test += f"  assert(a31_pwrap_mt6768_reg_offset({key}) == {expected});\n"
    test += '  assert(a31_pwrap_mt6768_reg_offset((enum pwrap_regs)-1)==-EOPNOTSUPP);\n'
    test += '  assert(a31_pwrap_mt6768_reg_offset((enum pwrap_regs)146)==-EOPNOTSUPP);\n'
    test += '  puts("PASS: all 146 native register IDs and two invalid IDs");\n  return 0;\n}\n'
    report={"mapped_registers":mapped,"unmapped_registers":[n for n in names if n.removeprefix("PWRAP_") not in mapped],
            "aliases":ALIASES,"native_enum_count":len(names),"host_cases":148,
            "stock_layout_matches_only":True,"provider_registered":False,"hardware_verified":False,"flashable":False}
    return source+"\n"+function,test,report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ("native","stock","output","reportdir"):
        p.add_argument(n,type=Path)
    a=p.parse_args()
    source,test,report=generate(a.native.read_bytes(),a.stock.read_bytes())
    a.reportdir.mkdir(parents=True,exist_ok=True)
    c=a.reportdir/"lookup-test.c"; exe=a.reportdir/"lookup-test"
    c.write_text(test)
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(c),"-o",str(exe)],check=True)
    result=subprocess.run([str(exe.resolve())],check=True,capture_output=True,text=True)
    (a.reportdir/"lookup-test.log").write_text(result.stdout)
    exe.unlink()
    (a.reportdir/"register-map.json").write_text(json.dumps(report,indent=2)+"\n")
    a.output.write_text(source)


if __name__=="__main__":
    main()
