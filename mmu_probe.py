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
disconnect
quit
"""
        (folder/"cmd").write_text(script)
        proc = subprocess.Popen(["qemu-system-aarch64","-machine","virt","-cpu","max",
              "-accel","tcg","-m","4096M","-smp","1","-nodefaults","-display","none",
              "-nic","none","-S","-gdb","unix:stub.sock,server=on,wait=off",
              "-device",f"loader,file=ram,addr={base:#x},force-raw=on"], cwd=tmp)
        try:
            for _ in range(100):
                if (folder/"stub.sock").exists() or proc.poll() is not None:
                    break
                time.sleep(0.05)
            subprocess.run(["gdb-multiarch","-nx","-batch","-x","cmd"], cwd=tmp,
                           check=True, timeout=35)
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
    data, blob, marker, address = ram_probe.main(*sys.argv[1:])
    loader_probe.verify(Path(sys.argv[2]).resolve().parent/"shim/loader.c",
                        blob, marker, address, data, after_entry=check)
