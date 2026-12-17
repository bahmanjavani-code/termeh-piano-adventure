"""Host-only loader check. Use only the pinned shim and locally generated test payload."""
import ctypes as ct
from pathlib import Path
import struct
import subprocess
import tempfile

from ram_probe import check_layout

PRELUDE = r"""
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define con_hex2(...)
#define con_hex(...)
#define con_str(...)
/* Match pinned shim/console.h. The guest framebuffer lives only in QEMU RAM. */
#define FB_BASE 0x85200000UL
#define FB_W 1080
#define FB_H 2400
#define FB_STRIDE (FB_W * 4)
static uint64_t lo, hi, base, limit, jump, args;
static unsigned char *ram;
static uintptr_t input;
static int fdt_chosen_u64(uintptr_t dtb, const char *key, uint64_t *v) {
    if (!strcmp(key, "linux,initrd-start")) *v = lo;
    else if (!strcmp(key, "linux,initrd-end")) *v = hi;
    else return 0;
    return 1;
}
static uintptr_t host(uint64_t pa, uint64_t n) {
    if (pa < base || pa > limit || n > limit - pa || (pa & 7)) abort();
    return (uintptr_t)(ram + (pa - base));
}
"""
WRAPPER = r"""
const char *probe(void *src, size_t len, void *out, size_t size, uint64_t *result) {
    /* Synthetic initrd range, independent of the host allocator's VA. */
    lo = 0x80000000ULL;
    input = (uintptr_t)src;
    hi = lo + len;
    base = ((struct payload *)src)->phys_base;
    limit = base + size;
    ram = out;
    const char *err = loader_boot(0);
    result[0] = jump;
    result[1] = args;
    return err;
}
"""


def instrument(path):
    source = Path(path).read_text()
    edits = {
        '(const struct payload *)rd_start': '(const struct payload *)input',
        '#include "console.h"': PRELUDE,
        '#include "loader.h"': '',
        '#include "fdt.h"': '',
        'static void copy64(uintptr_t dst, uintptr_t src, uint64_t n)\n{':
            '''static void copy64(uintptr_t dst, uintptr_t src, uint64_t n)
{
    uint64_t bytes = (n + 7) & ~7ULL;
    if (!n) return;
    if (src < lo || src > hi || bytes > hi - src || (src & 7)) abort();
    src = input + (src - lo);
    dst = host(dst, bytes);''',
        'static void zero64(uintptr_t dst, uint64_t n)\n{':
            '''static void zero64(uintptr_t dst, uint64_t n)
{
    dst = host(dst, n);''',
        '(volatile struct boot_args *)ba_pa':
            '(volatile struct boot_args *)host(ba_pa, sizeof(struct boot_args))',
        '__asm__ volatile("dsb sy; ic iallu; dsb sy; isb" ::: "memory");': '',
        '((xnu_entry_t)entry_pa)(ba_pa);': 'jump = entry_pa; args = ba_pa; return NULL;',
    }
    for before, after in edits.items():
        if source.count(before) != 1:
            raise ValueError("Unexpected shim revision: " + before)
        source = source.replace(before, after)
    return source + WRAPPER


def verify(path, blob, volume, address, kernel=None, after_entry=None):
    check_layout(blob, volume, address)
    va, entry, off, length, end, pa, capacity = struct.unpack_from("<7Q", blob, 16)
    tree = end - va
    args = ((pa + tree + length + 16383) & ~16383) - pa
    total = args + 16384
    if total > 128 * 1024**2 or pa + capacity >= 2**64:
        raise ValueError("Unexpected memory extent")
    mem = ct.create_string_buffer(total)
    ct.memset(mem, 0xa5, total)
    result = (ct.c_uint64 * 2)()
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "host.c"
        lib = Path(tmp) / "host.so"
        src.write_text(instrument(path))
        subprocess.run(["cc", "-std=c11", "-O2", "-shared", "-fPIC", str(src), "-o", str(lib)], check=True)
        probe = ct.CDLL(str(lib)).probe
        probe.argtypes = [ct.c_char_p, ct.c_size_t, ct.c_void_p, ct.c_size_t, ct.POINTER(ct.c_uint64)]
        probe.restype = ct.c_char_p
        error = probe(blob, len(blob), mem, total, result)
        if error or list(result) != [pa + entry - va, pa + args]:
            raise ValueError(f"Unexpected handoff: {error}, {list(result)}")
    count, = struct.unpack_from("<I", blob, 12)
    for i in range(count):
        addr, span, start, size = struct.unpack_from("<4Q", blob, 680 + 32*i)
        pos = addr - va
        if mem[pos:pos+size] != blob[start:start+size] or any(mem[pos+size:pos+span]):
            raise ValueError(f"Segment {i} copy or zero-fill mismatch")
    if mem[tree:tree+length] != blob[off:off+length]:
        raise ValueError("Device tree mismatch")
    ba = mem[args:total]
    if (struct.unpack_from("<HH4x4Q", ba) != (2, 2, va, pa, capacity, pa + total)
            or struct.unpack_from("<QI", ba, 96) != (end, length)
            or ba[108:716] != b"rd=md0".ljust(608, b"\0")
            or struct.unpack_from("<Q", ba, 728) != (capacity,)):
        raise ValueError("Boot arguments mismatch")
    if struct.unpack_from("<6Q", ba, 40) != (0x85200000, 1, 4320, 1080, 2400, 32):
        raise ValueError("Framebuffer handoff mismatch")
    disk = mem[address-pa:address-pa+len(volume)]
    if disk != volume:
        raise ValueError("RAM disk mismatch in simulated memory")
    print(f"PASS: {count} segments, zero fill, ADT, boot args, RAM disk, entry {result[0]:#x}")
    print("Host shim with simulated memory and initrd, native jump intercepted.")
    if kernel is not None:
        import entry_probe
        entry_probe.run(kernel, mem.raw, pa, result[0], result[1])
    if after_entry is not None:
        after_entry(mem.raw, pa, result[0], result[1])
    return disk
