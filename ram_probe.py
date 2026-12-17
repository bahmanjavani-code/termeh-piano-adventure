"""Offline only: python3 ram_probe.py review.zip /path/to/IOS-veux/tools
Use port revision d5171b400c4a0c0adcdb644a5712d0582ea95304.
The marker has no filesystem. No boot image is emitted.
"""
import hashlib
from pathlib import Path
import struct
import sys
import tempfile
import zipfile


def check_layout(blob, marker, address):
    """Model loader.c offsets without reading or writing device memory."""
    magic, version, count = struct.unpack_from("<8sII", blob)
    if magic != b"VEUXXNU\0" or version != 1 or not count:
        raise ValueError("Invalid shim header")
    base, entry, tree, size, end, physical, capacity = struct.unpack_from("<7Q", blob, 16)
    table_end = 0x2A8 + count * 32
    if table_end > len(blob) or tree % 8 or tree < table_end or tree + size > len(blob):
        raise ValueError("Invalid segment table or device tree")
    tree_address = physical + end - base
    args = (tree_address + size + 16383) & ~16383
    if not size or end < base or args + 16384 > physical + capacity:
        raise ValueError("Device tree or boot arguments exceed declared memory")

    ranges = []
    has_entry = False
    has_marker = False
    for index in range(count):
        va, span, offset, length = struct.unpack_from("<4Q", blob, 0x2A8 + index * 32)
        rounded = (length + 7) & ~7
        if va < base or va + span > end or va % 8 or rounded > span:
            raise ValueError("Invalid segment destination")
        if length and (offset < table_end or offset % 8 or offset + rounded > len(blob)):
            raise ValueError("Invalid segment source")
        if any(va < stop and start < va + span for start, stop in ranges):
            raise ValueError("Overlapping segment destinations")
        ranges.append((va, va + span))
        if physical + va - base == address:
            has_marker = blob[offset:offset + length] == marker
        elif va <= entry < va + length:
            has_entry = True
    if not has_entry or not has_marker:
        raise ValueError("Missing file-backed kernel entry or RAM disk")
    print(f"{count} segments, entry PA {physical + entry - base:#x}, boot args {args:#x}")


def main(archive, tools, *, qemu=False, disk=None):
    sys.path.insert(0, str(Path(tools).resolve()))
    import adt
    import mkadt
    import mkpayload

    name = "kernel.development.veux"
    with zipfile.ZipFile(archive) as review:
        data = review.read(name)
        expected = review.read("SHA256SUMS").decode().split()
        if expected != [hashlib.sha256(data).hexdigest(), name]:
            raise ValueError("Kernel checksum mismatch")

    marker = b"VEUXRAMTEST!" * 4096
    if disk is not None:
        marker = Path(disk).read_bytes()
        if len(marker) != 16777216 or marker[1024:1026] != b"H+" or marker[-1024:-1022] != b"H+":
            raise ValueError("Expected 16 MiB HFS+ with backup header")
    with tempfile.TemporaryDirectory() as tmp:
        kernel = Path(tmp) / name
        tree = Path(tmp) / "test.adt"
        probe = Path(tmp) / "marker"
        kernel.write_bytes(data)
        tree.write_bytes(adt.serialize(mkadt.build(highmem=True, qemu=qemu)))
        probe.write_bytes(marker)
        blob, info = mkpayload.build(kernel, tree, "rd=md0", probe)

    offset, size = struct.unpack_from("<QQ", blob, 0x20)
    root, _ = adt.parse(blob[offset:offset + size])
    chosen = next(node for node in root.children if node.name == "chosen")
    mapping = next(node for node in chosen.children if node.name == "memory-map")
    address, length = struct.unpack("<QQ", mapping.prop("RAMDisk"))
    if (address, length) != (int(info["ramdisk"][0], 16), len(marker)):
        raise ValueError("Unexpected RAMDisk mapping")
    if blob.count(marker) != 1 or blob[0x48:0x4f] != b"rd=md0\0":
        raise ValueError("Payload marker or boot argument mismatch")
    check_layout(blob, marker, address)
    print(f"Offline payload {len(blob)} bytes, marker {length} bytes at {address:#x}")
    return data, blob, marker, address


if __name__ == "__main__":
    main(*sys.argv[1:])
