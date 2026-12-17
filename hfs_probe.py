"""Round-trip a small, raw HFS+ test volume through the pinned VEUX payload builder."""
from pathlib import Path
import hashlib
import struct
import sys
import tempfile
import zipfile

from ram_probe import check_layout


def main(review, tools, disk, output):
    sys.path.insert(0, str(Path(tools).resolve()))
    import adt
    import mkadt
    import mkpayload

    name = "kernel.development.veux"
    with zipfile.ZipFile(review) as archive:
        data = archive.read(name)
        expected = archive.read("SHA256SUMS").decode().split()
        if expected != [hashlib.sha256(data).hexdigest(), name]:
            raise ValueError("Kernel checksum mismatch")
    raw = Path(disk).read_bytes()
    if raw[1024:1026] != b"H+":
        raise ValueError("Expected a partitionless HFS+ image")
    block_size, blocks = struct.unpack_from(">II", raw, 1064)
    size = blocks * block_size
    if not 0 < size <= len(raw) or raw[size-1024:size-1022] != b"H+":
        raise ValueError("Invalid volume extent or backup header")
    volume = raw[:size]
    with tempfile.TemporaryDirectory() as tmp:
        kernel = Path(tmp) / name
        tree = Path(tmp) / "test.adt"
        probe = Path(tmp) / "volume"
        kernel.write_bytes(data)
        tree.write_bytes(adt.serialize(mkadt.build(highmem=True)))
        probe.write_bytes(volume)
        blob, _ = mkpayload.build(kernel, tree, "rd=md0", probe)

    base, _, offset, length, _, physical, _ = struct.unpack_from("<7Q", blob, 16)
    root, _ = adt.parse(blob[offset:offset + length])
    chosen = next(node for node in root.children if node.name == "chosen")
    mapping = next(node for node in chosen.children if node.name == "memory-map")
    address, span = struct.unpack("<QQ", mapping.prop("RAMDisk"))
    if span != (size + 16383) & ~16383 or blob[72:79] != b"rd=md0\0":
        raise ValueError("Bad RAM disk size or root argument")
    check_layout(blob, volume, address)
    count, = struct.unpack_from("<I", blob, 12)
    entries = struct.iter_unpack("<4Q", blob[680:680 + count * 32])
    segment, = [row for row in entries if row[0] - base + physical == address]
    _, memory_size, start, stored = segment
    recovered = blob[start:start + stored]
    if memory_size != span or recovered != volume:
        raise ValueError("Recovered disk differs from original")
    from loader_probe import verify
    recovered = verify(Path(tools).resolve().parent / "shim/loader.c", blob, volume, address, data)
    with open(output, "xb") as dest:
        dest.write(recovered)
    print("Volume bytes", size, "payload bytes", len(blob))
    print("Recovered SHA256", hashlib.sha256(recovered).hexdigest())


if __name__ == "__main__":
    main(*sys.argv[1:])
