#!/usr/bin/env python3
"""Replay oracle: reset the bank, read each address in the candidate JSON list (argv[1]),
compare with register_map.json. Prints a MISMATCH signature and exits 1 only on disagreement."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from regbank_model import RegBank  # noqa: E402


def main(path):
    with open(path, encoding="utf-8") as fh:
        addrs = json.load(fh)
    with open(os.path.join(HERE, "register_map.json"), encoding="utf-8") as fh:
        expected = {int(k): int(v, 16) for k, v in json.load(fh)["reset_values"].items()}
    bank = RegBank()
    bank.reset()
    failed = False
    for addr in addrs:
        actual = bank.read(int(addr))
        exp = expected[int(addr)]
        if actual != exp:
            print("MISMATCH addr=0x%02x expected=0x%08x actual=0x%08x" % (addr, exp, actual))
            failed = True
        else:
            print("OK addr=0x%02x data=0x%08x" % (addr, actual))
    print("RESULT %s reads=%d" % ("FAIL" if failed else "PASS", len(addrs)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
