"""Read the stock MT6768 DRAM selector from an FDT without issuing firmware calls.

Rules follow SM-A315F stock revision 7094c6dc05cfe30576d0f01bf0109bcc1c369ed5.
This reports a stock source profile, not an observed DDR clock or a safe voltage.
"""
import argparse
import json
from pathlib import Path

from a31_66_rtc_dedup import parse

STOCK = "7094c6dc05cfe30576d0f01bf0109bcc1c369ed5"


def profile(nodes):
    matches = [v for v in nodes.values()
               if b"mediatek,emi" in v.get("compatible", b"").rstrip(b"\0").split(b"\0")]
    if len(matches) != 1:
        raise ValueError("expected one stock EMI provider")
    raw = matches[0].get("emi_info,dram_type", b"")
    if len(raw) != 4:
        raise ValueError("missing or malformed EMI DRAM tag")
    # get_dram_type() in stock emi_ctrl_v1.c uses the low nibble. Upper
    # bytes encode other information and must not be treated as DDR type.
    kind = int.from_bytes(raw, "big") & 0xF
    choices = {1: ("LPDDR3", 1866, 3), 3: ("LPDDR4X", 3600, 1)}
    if kind == 2:
        # Stock LPDDR4 uses lp4_highest_freq, read from live PLL registers.
        # A memory-size or channel-count tag cannot replace that observation.
        return {"dram_type": "LPDDR4", "stock_step0_rate": None,
                "stock_spmfw_index": None, "needs_rate_evidence": True}
    if kind not in choices:
        raise ValueError("unsupported stock DRAM type")
    name, rate, index = choices[kind]
    return {"dram_type": name, "stock_step0_rate": rate,
            "stock_spmfw_index": index, "needs_rate_evidence": False}


def report(data):
    nodes = parse(data)[1]
    compat = nodes.get("/", {}).get("compatible", b"").rstrip(b"\0").split(b"\0")
    if b"mediatek,MT6768" not in compat:
        raise ValueError("expected MT6768 reference platform")
    result = profile(nodes)
    return {"schema": 1, "stock_source_revision": STOCK, **result,
            "rate_semantics": "stock dram_steps_freq(0), not a measured clock",
            "model_verified": False, "firmware_call_issued": False,
            "firmware_abi_verified": False, "voltage_policy_verified": False,
            "dvfsrc_activation_authorized": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fdt", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.fdt.read_bytes()), indent=2))
