"""Isolated, bounded QEMU virt test. No guest disks, network or phone."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

import loader_probe
import ram_probe

TARGET = 0xfffffe0007b25170
TABLE = 0x101188000


def walk(tables, addr):
    root = 0x4000 if addr >> 63 else 0
    link, = struct.unpack_from("<Q", tables, root + 8*((addr >> 36) & 2047))
    if link != (TABLE + root + 0x8000) | 3:
        raise ValueError(f"Bad L1 descriptor {link:#x}")
    item, = struct.unpack_from("<Q", tables, root + 0x8000 + 8*((addr >> 25) & 2047))
    if (item & 0x403) != 0x401 or item & (1 << 53):
        raise ValueError(f"Bad L2 descriptor {item:#x}")
    return (item & 0xfffffe000000) | (addr & 0x1ffffff)


def diagnostic():
    # Addresses tied to the exact Mach-O digest checked by entry_probe.
    milestones = {
        "PE_init_platform": 0xfffffe0007ac8fd8,
        "kernel_startup_initialize_upto": 0xfffffe0007afedd0,
        "arm_vm_init": 0xfffffe000749bf34,
        "pe_init_fiq": 0xfffffe0007ac795c,
        "GICR_read_completed": 0xfffffe0007ac7aac,
        "pmap_bootstrap": 0xfffffe00074821a0,
        "machine_startup": 0xfffffe00074a8344,
        "kernel_bootstrap_thread": 0xfffffe0007aff06c,
        "PE_init_iokit": 0xfffffe0007ac8bc8,
        "StartIOKitMatching": 0xfffffe00079ef3ac,
        "skmem_first_store_completed": 0xfffffe00076972a4,
        "bsd_init": 0xfffffe00077aff44,
        "IOKitBSDInit": 0xfffffe0007a83304,
        "IOFindBSDRoot": 0xfffffe0007a84200,
        "mdevadd": 0xfffffe00074ffbdc,
        "mdevstrategy": 0xfffffe00074fffdc,
        "vfs_mountroot": 0xfffffe0007556d9c,
        "hfs_mount": 0xfffffe00077fb0e4,
        "hfs_MountHFSPlusVolume": 0xfffffe00078010a8,
        "kernel_bootstrap": 0xfffffe000737df40,
    }
    script = "delete breakpoints\n"
    for name, addr in milestones.items():
        script += f'hbreak *{addr:#x}\ncommands\nsilent\nprintf "REACHED {name}\\n"\ndisable $_hit_bpnum\ncontinue\nend\n'
    script += """hbreak *0xfffffe0007af4f80
hbreak *0xfffffe0007af4fd0
hbreak *0xfffffe00077b0538
continue
printf "STOP pc=%#lx lr=%#lx sp=%#lx\\n", $pc, $x30, $sp
info registers x0 x1 x2 x3 x4 x5 x6 x7 x29
x/5i $pc
python
for line in gdb.execute("info all-registers", to_string=True).splitlines():
    if line.startswith(("ESR_EL1 ", "ELR_EL1 ", "FAR_EL1 ", "VBAR_EL1 ", "TTBR1_EL1 ")):
        print(line)
end
if $pc == 0xfffffe0007af4f80
  x/s $x0
  x/8gx $sp
end
if $pc == 0xfffffe00077b0538 && ($x0 & 0xffffffff) == 0
  printf "REACHED vfs_mountroot_return_zero\\n"
else
  x/6i $x30-12
  quit 5
end
"""
    return script


def check(memory, base, entry, args):
    virt, = struct.unpack_from("<Q", memory, args-base+8)
    offset = virt - base
    if base != 0x100000000 or entry != 0x1014a4488 or TARGET-offset != 0x101b25170:
        raise ValueError(f"Unexpected layout {base:#x} {entry:#x} {virt:#x}")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/"ram").write_bytes(memory)
        script = f"""set pagination off
set confirm off
set architecture aarch64
target remote ./stub.sock
set $pc = {entry:#x}
set $x0 = {args:#x}
hbreak *0x1014a643c
continue
if $pc != 0x1014a643c || ($x0 & 1) == 0
  quit 2
end
printf "SCTLR_EL1 input = 0x%lx\\n", $x0
dump binary memory tables 0x101188000 0x101198000
delete breakpoints
hbreak *0x1014a6460
continue
if $pc != 0x1014a6460 || $x30 != {TARGET:#x}
  quit 3
end
delete breakpoints
hbreak *{TARGET+0x24:#x}
continue
if $pc != {TARGET+0x24:#x} || $x19 != {args+offset:#x} || $sp != {0x102328000+offset-0xd0:#x}
  quit 4
end
printf "Virtual PC = 0x%lx SP = 0x%lx boot args = 0x%lx\\n", $pc, $sp, $x19
dump binary memory saved $sp+0x80 $sp+0xc0
dump binary memory args $x19 $x19+736
{diagnostic()}
disconnect
quit
"""
        (folder/"cmd").write_text(script)
        proc = subprocess.Popen(["qemu-system-aarch64","-machine","virt,gic-version=3","-cpu","cortex-a76",
              "-accel","tcg","-m","7168M","-smp","1","-nodefaults","-display","none",
              "-nic","none","-S","-gdb","unix:stub.sock,server=on,wait=off",
              "-device",f"loader,file=ram,addr={base:#x},force-raw=on"], cwd=tmp)
        try:
            for _ in range(100):
                if (folder/"stub.sock").exists() or proc.poll() is not None:
                    break
                time.sleep(0.05)
            subprocess.run(["gdb-multiarch","-nx","-batch","-x","cmd"], cwd=tmp,
                           check=True, timeout=75)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        tables = (folder/"tables").read_bytes()
        for va, pa in [(0x1014a6440,0x1014a6440),(TARGET,TARGET-offset),
                       (args+offset,args),(0x102327fb0+offset,0x102327fb0)]:
            if walk(tables, va) != pa:
                raise ValueError(f"Unexpected translation for {va:#x}")
        if (folder/"args").read_bytes() != memory[args-base:args-base+736]:
            raise ValueError("Virtual boot arguments differ")
        saved = struct.unpack("<8Q", (folder/"saved").read_bytes())
        # x26..x19. XNU rebases x22/x23 to the Mach-O header before saving.
        header = saved[3]
        if not base <= header < entry or memory[header-base:header-base+4] != b"\xcf\xfa\xed\xfe":
            raise ValueError("Saved x23 does not point at the Mach-O header")
        if saved[3:] != (header, header+offset, 0, args, TARGET):
            raise ValueError(f"Unexpected stack values: {saved}")
        print("PASS QEMU: bootstrap mappings, virtual execution, saved stack and virtual boot arguments")


if __name__ == "__main__":
    data, blob, marker, address = ram_probe.main(*sys.argv[1:3], qemu=True, disk=sys.argv[3])
    loader_probe.verify(Path(sys.argv[2]).resolve().parent/"shim/loader.c",
                        blob, marker, address, data, after_entry=check)
