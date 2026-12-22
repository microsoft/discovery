"""Cycle-free Python replay model of regbank.v (mirrors its decode, including the addr-7 defect)."""


class RegBank:
    def __init__(self):
        self.regs = [0] * 16

    def reset(self):
        self.regs = [0xA0 + i for i in range(16)]

    def read(self, addr):
        if not 0 <= addr < 16:
            raise ValueError("address out of range: %r" % addr)
        return self.regs[6] if addr == 7 else self.regs[addr]
