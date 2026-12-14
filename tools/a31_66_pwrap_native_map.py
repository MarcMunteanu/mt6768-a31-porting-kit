#!/usr/bin/env python3
"""Generate the A315F MT6768 PWRAP register map without binding or MMIO."""
import argparse
import hashlib
import json
import re
from pathlib import Path

PINS = ("707a84afdb2e7e62fc0bc5c4516d9877c65eaba4fe2d89ec7c9c5b963876b827",
        "f588a8479c572d2774e961562635730a088adc71dae3de415f8898ecd1283768")
ALIASES = {"HIPRIO_ARB_EN":"HPRIO_ARB_EN", "INT_EN":"INT0_EN",
           "INT_FLG_RAW":"INT0_FLG_RAW", "INT_FLG":"INT0_FLG",
           "INT_CLR":"INT0_CLR", "WDT_SRC_EN":"WDT_SRC_EN_0"}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def generate(raw_native, raw_stock):
    require(tuple(hashlib.sha256(x).hexdigest() for x in (raw_native,raw_stock))==PINS,
            "unreviewed native or stock input")
    native,stock=raw_native.decode(),raw_stock.decode()
    enum,=re.findall(r'enum pwrap_regs \{(.*?)\n\};',native,re.S)
    names=re.findall(r'(?m)^\s*(PWRAP_\w+),',enum)
    require(len(names)==len(set(names))==146,"unexpected native register enumeration")
    stock_rows=re.findall(r'(?m)^#define\s+PMIC_WRAP_(\w+)\s+\(\(UINT32P\)\(PMIC_WRAP_BASE\+(0x[0-9a-fA-F]+)\)\)',stock)
    regs={k:int(v,16) for k,v in stock_rows}
    require(len(regs)==len(stock_rows)==257,"unexpected stock register map")
    rows={}
    for name in names:
        ref=ALIASES.get(name[6:],name[6:])
        if ref in regs:
            rows[name]=regs[ref]
    require(len(rows)==len(set(rows.values()))==109,"unexpected native/stock intersection")
    require(all(v%4==0 and 0<=v<=0xffc for v in rows.values()),"invalid MMIO geometry")
    require(all(rows[k]==v for k,v in {
        "PWRAP_MUX_SEL":0, "PWRAP_WACS2_EN":0x90,"PWRAP_INIT_DONE2":0x94,
        "PWRAP_WACS2_CMD":0xc20,"PWRAP_WACS2_RDATA":0xc24,"PWRAP_WACS2_VLDCLR":0xc28,
        "PWRAP_INT_EN":0xb0,"PWRAP_INT_CLR":0xbc,"PWRAP_WDT_SRC_EN":0xf0}.items()),
        "unexpected early PWRAP offsets")
    missing=[k for k in names if k not in rows]
    require(len(missing)==37 and all(k in missing for k in
        ("PWRAP_CSLEXT_START","PWRAP_CSLEXT_END","PWRAP_STAUPD_PRD","PWRAP_SIDLY")),
        "legacy register substitution must not be guessed")
    # Explicit -1 for every unresolved enumeration, not implicit zero.
    # A valid MUX_SEL is itself at offset zero.
    table = "static const int a31_mt6768_regs[] __used = {\n"
    table += "".join(f"\t[{k}] = {hex(rows[k]) if k in rows else '-1'},\n" for k in names)
    table += "};\n"
    helper = """static int __used a31_mt6768_reg_offset(enum pwrap_regs reg)
{
	if ((unsigned int)reg >= ARRAY_SIZE(a31_mt6768_regs))
		return -EINVAL;
	if (a31_mt6768_regs[reg] < 0)
		return -EOPNOTSUPP;
	return a31_mt6768_regs[reg];
}
"""
    anchor="static int mt6765_regs[] = {"
    require(native.count(anchor)==1,"ambiguous native register table anchor")
    candidate=native.replace(anchor, "/* A315F evidence-only MT6768 register table; no compatible or probe. */\n"+
                             table+"\n"+helper+"\n"+anchor)
    require(candidate.count('"mediatek,mt6768-pwrap"')==0,"unexpected live binding")
    test = """#include <assert.h>
#include <errno.h>
#include <stdio.h>
#define __used __attribute__((used))
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
"""+"enum pwrap_regs {"+enum+"\n};\n"+table+helper
    test += "\nint main(void) {\n"
    test += "".join(f"    assert(a31_mt6768_reg_offset({k}) == {hex(rows[k]) if k in rows else '-EOPNOTSUPP'});\n" for k in names)
    test += """    assert(a31_mt6768_reg_offset((enum pwrap_regs)-1) == -EINVAL);
    assert(a31_mt6768_reg_offset((enum pwrap_regs)146) == -EINVAL);
    puts("PASS: 146 MT6768 register lookups and two bounds checks");
    return 0;
}
"""
    report={"mapped":len(rows),"unmapped":missing,"offsets":rows,"aliases":ALIASES,
            "register_count":len(names),"probe_enabled":False,
            "runtime_verified":False,"flashable":False,
            "blockers":["cold-init sequence and status update semantics differ",
                        "clock/reset/IRQ/regulator dependencies must be validated",
                        "unmapped registers cannot be passed to existing raw pwrap accessors"]}
    return candidate,test,report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("native","stock","output","test","report"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    candidate,test,report=generate(a.native.read_bytes(),a.stock.read_bytes())
    a.output.write_text(candidate)
    a.test.write_text(test)
    a.report.write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":
    main()
