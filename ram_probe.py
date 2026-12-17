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

def main(archive, tools):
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
    with tempfile.TemporaryDirectory() as tmp:
        kernel = Path(tmp) / name
        tree = Path(tmp) / "test.adt"
        probe = Path(tmp) / "marker"
        kernel.write_bytes(data)
        tree.write_bytes(adt.serialize(mkadt.build(highmem=True)))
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
    print(f"Offline payload {len(blob)} bytes, marker {length} bytes at {address:#x}")


if __name__ == "__main__":
    main(*sys.argv[1:])
