"""Stage the pinned VEUX patch set in a disposable Darwin builder checkout."""
from pathlib import Path
from readonly import transform
import hashlib,sys,shutil
src=Path(sys.argv[1])/'xnu/patches'
dest=Path(sys.argv[2])
build=dest/'build.sh'
if hashlib.sha256(build.read_bytes()).hexdigest()!='a3e01bea6aa34cd983aa809a005913ec0844c54ff4cf7eeeec5cd0f82618f01f':
    raise SystemExit('Unexpected builder')
patches=sorted(src.glob('*.patch'))
scripts=sorted(src.glob('*.sh'))
if [p.name[:4] for p in patches]!=[f'{n:04}' for n in range(1,22)] or len(scripts)!=3:
    raise SystemExit('Unexpected VEUX patch set')
storage=transform(patches[7].read_bytes())
text=build.read_text()
arch='ARCHS="x86_64 arm64e" VALID_ARCHS="x86_64 arm64e"'
skip='warning "Skipping patch '
if text.count(arch)!=1 or text.count(skip)!=1:
    raise SystemExit('Unexpected patch handler')
text=text.replace(arch,arch.replace('arm64e','arm64e arm64'))
text=text.replace(skip,'case "${PATCH##*/}" in [0-9][0-9][0-9][0-9]-*.patch) echo "VEUX patch failed: $PATCH" >&2; exit 31;; esac\n                '+skip)
for p in patches+scripts:
    shutil.copy2(p,dest/'patches'/p.name)
(dest/'patches'/patches[7].name).write_text(storage)
build.write_text(text)
print('Staged 21 patches including review-only storage and 3 preparation scripts.')
