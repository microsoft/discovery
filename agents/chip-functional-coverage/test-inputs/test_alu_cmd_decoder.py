"""Deterministic cocotb regression for alu_cmd_decoder (run at seed 11).

Issues exactly ADD/register, ADD/immediate and SUB/register once each.
SUB/immediate is deliberately NOT exercised (coverage hole under test).
For each accepted transaction the DUT-observed opcode and addressing mode are
sampled through the worker-emitted chip_fcov_sampler module.
"""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, ReadOnly

import chip_fcov_sampler

OPCODE_NAMES = {0: "ADD", 1: "SUB"}
MODE_NAMES = {0: "REG", 1: "IMM"}

COMMANDS = [(0, 0), (0, 1), (1, 0)]  # ADD/REG, ADD/IMM, SUB/REG


@cocotb.test()
async def test_decoder_commands(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    dut.cmd_valid.value = 0
    dut.cmd_opcode.value = 0
    dut.cmd_mode.value = 0
    for _ in range(2):
        await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)

    accepted = 0
    for opcode, mode in COMMANDS:
        dut.cmd_valid.value = 1
        dut.cmd_opcode.value = opcode
        dut.cmd_mode.value = mode
        await RisingEdge(dut.clk)
        dut.cmd_valid.value = 0
        await ReadOnly()
        assert int(dut.acc_valid.value) == 1, "command not accepted"
        obs_op = int(dut.acc_opcode.value)
        obs_mode = int(dut.acc_mode.value)
        assert (obs_op, obs_mode) == (opcode, mode), "decoded fields differ from stimulus"
        chip_fcov_sampler.sample(opcode=OPCODE_NAMES[obs_op], mode=MODE_NAMES[obs_mode])
        accepted += 1
        await RisingEdge(dut.clk)

    assert accepted == 3
