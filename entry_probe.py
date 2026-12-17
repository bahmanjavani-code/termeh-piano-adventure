"""Bounded ARM64 entry test for the reviewed VEUX kernel only. No device I/O."""
import hashlib
import struct

import unicorn as uc
from unicorn import arm64_const as reg

DIGEST = "a4f85fa486e53f465376159c17b7258d0cb29bf8188302087a151238d980bee2"


def run(kernel, memory, base, entry, args):
    if hashlib.sha256(kernel).hexdigest() != DIGEST:
        raise ValueError("Unreviewed kernel")
    # Parse the pinned Mach-O independently of mkpayload.
    pos = 32
    segments = []
    pc = None
    for _ in range(struct.unpack_from("<I", kernel, 16)[0]):
        cmd, size = struct.unpack_from("<II", kernel, pos)
        if cmd == 5:
            pc, = struct.unpack_from("<Q", kernel, pos + 16 + 32*8)
        if cmd == 25:
            va, _, off, length, _, prot = struct.unpack_from("<4QII", kernel, pos + 24)
            if prot & 4:
                segments.append((va, off, length))
        pos += size
    virt, phys, capacity = struct.unpack_from("<3Q", memory, args - base + 8)
    if phys != base or pc != entry - base + virt or entry != 0x1014a4488:
        raise ValueError("Entry or memory base mismatch")
    stop = 0x1014a615c
    for start, end in [(entry, entry+4), (0x1014a60ec, stop)]:
        addr = start - base + virt
        src, = [off + addr - va for va, off, n in segments if va <= addr and addr + end-start <= va+n]
        if memory[start-base:end-base] != kernel[src:src+end-start]:
            raise ValueError("Instruction bytes differ from executable Mach-O segment")

    cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    cpu.mem_map(base, len(memory), uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    cpu.mem_write(base, memory)
    fb = 0x85bc1800
    cpu.mem_map(fb & ~4095, 0x22000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    cpu.reg_write(reg.UC_ARM64_REG_PSTATE, 0x3c5)  # EL1h
    cpu.reg_write(reg.UC_ARM64_REG_X0, args)
    trace, writes, reads = [], [], []

    def step(cpu, addr, size, data):
        trace.append(addr)

    def access(cpu, kind, addr, size, value, data):
        if kind == uc.UC_MEM_WRITE:
            writes.append((addr, size, value & 0xffffffff))
        else:
            reads.append((addr, size))

    cpu.hook_add(uc.UC_HOOK_CODE, step)
    cpu.hook_add(uc.UC_HOOK_MEM_WRITE | uc.UC_HOOK_MEM_READ, access)
    try:
        cpu.emu_start(entry, stop, timeout=3000000, count=7000)
    except uc.UcError as err:
        raise RuntimeError(f"ARM64 stopped at {cpu.reg_read(reg.UC_ARM64_REG_PC):#x}") from err
    if cpu.reg_read(reg.UC_ARM64_REG_PC) != stop or trace[:2] != [entry, 0x1014a60ec]:
        raise ValueError("Did not reach the expected boot argument checkpoint")
    if writes != [(fb + row*4320 + col*4, 4, 0xffffffff) for row in range(32) for col in range(64)]:
        raise ValueError("Unexpected framebuffer trace")
    if reads != [(args + n, 8) for n in (8, 16, 24, 720)]:
        raise ValueError(f"Unexpected boot argument reads: {reads[:8]}")
    for i, expected in [(20, args), (22, virt), (23, phys), (24, capacity), (26, 0)]:
        if cpu.reg_read(getattr(reg, f"UC_ARM64_REG_X{i}")) != expected:
            raise ValueError(f"Unexpected register x{i}")
    print(f"x26 from +720 = {cpu.reg_read(reg.UC_ARM64_REG_X26):#x}, shim memSizeActual at +728 = {struct.unpack_from('<Q', memory, args-base+728)[0]:#x}")
    print(f"PASS Unicorn {uc.__version__}: {len(trace)} ARM64 instructions, {len(writes)} simulated pixel writes, {len(reads)} boot argument reads, stopped at {stop:#x}")
