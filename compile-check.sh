#!/bin/sh
set -eu
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
cp "$1"/shim/*.[chS] "$1"/shim/shim.ld "$dir/"
cd "$dir"
mkdir out
cc=${CC_ARM:-aarch64-linux-gnu-gcc-14}
flags="-O2 -ffreestanding -nostdlib -fno-pic -mgeneral-regs-only -mstrict-align -fno-stack-protector -Wall -Wextra"
for f in start.S shim.c console.c mmu.c fdt.c loader.c ufs.c; do
 "$cc" $flags -c "$f" -o "out/${f%.*}.o"
done
aarch64-linux-gnu-readelf -r out/shim.o out/console.o out/mmu.o out/fdt.o out/loader.o out/ufs.o > relocations
if grep -q ABS64 relocations; then exit 1; fi
"$cc" $flags -static -T shim.ld -Wl,--build-id=none -Wl,--no-warn-rwx-segments -Wl,-N out/start.o out/shim.o out/console.o out/mmu.o out/fdt.o out/loader.o out/ufs.o -o out/shim.elf
aarch64-linux-gnu-nm -u out/shim.elf > undefined
test ! -s undefined
sha256sum out/shim.elf
