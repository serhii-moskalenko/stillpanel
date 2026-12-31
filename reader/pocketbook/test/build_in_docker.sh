#!/bin/sh
set -eu
S=/w/.sdk/$2
B=/w/.sdk/build
mkdir -p dist $B/arm $B/host
case $1 in
test-host) exec python3 test/run.py "$3" $B/host/stillpanel ;;
test-arm) exec python3 test/run.py "$3" qemu-arm -L $S -E LD_LIBRARY_PATH=$B/arm dist/stillpanel.bin ;;
esac
WARN="-Wall -Wextra -Wno-strict-prototypes"
# glibc 2.5 of the reader: no PIE, no stack protector symbols, classic hash table.
ARM="arm-linux-gnueabi-gcc -std=gnu99 -O2 -marm -mcpu=cortex-a8 -mfloat-abi=soft -fno-pie -fno-stack-protector -fno-asynchronous-unwind-tables -U_FORTIFY_SOURCE --sysroot=$S -nostdinc -isystem $(arm-linux-gnueabi-gcc -print-file-name=include) -isystem $S/usr/include"
LIBS="-nostdlib -Wl,--hash-style=both -Wl,-dynamic-linker,/lib/ld-linux.so.3 -L$S/lib -L$S/usr/lib"
GCCLIB=$(arm-linux-gnueabi-gcc -print-libgcc-file-name)

$ARM -w -I$S/usr/include/freetype2 -c test/check_api.c -o $B/arm/check_api.o
# -fPIC: the address of iv_keylock_timer must be the library's own, or ClearTimer does not find the timer.
$ARM -fPIC $WARN -c src/stillpanel.c -o $B/arm/stillpanel.o
# Linked against the real 4.4 library, so every function is known to exist there.
arm-linux-gnueabi-gcc -no-pie $LIBS -Wl,--no-undefined -Wl,--unresolved-symbols=ignore-in-shared-libs -s -o dist/stillpanel.bin \
    $S/usr/lib/crt1.o $S/usr/lib/crti.o $B/arm/stillpanel.o -linkview -l:libz.so.1 -lc $GCCLIB $S/usr/lib/crtn.o
$ARM -fPIC -shared $LIBS -Wl,-soname,libinkview.so -o $B/arm/libinkview.so test/stub_inkview.c -lc $GCCLIB

cp src/stillpanel.sh dist/stillpanel.app
gcc -std=gnu99 -g $WARN -fsanitize=address,undefined -shared -fPIC -o $B/host/libinkview.so test/stub_inkview.c
gcc -std=gnu99 -g $WARN -fsanitize=address,undefined -o $B/host/stillpanel src/stillpanel.c -L$B/host -linkview -lz -Wl,-rpath,$B/host
cppcheck -q --enable=warning,portability --error-exitcode=1 src/stillpanel.c

arm-linux-gnueabi-readelf -r dist/stillpanel.bin | grep -q 'R_ARM_GLOB_DAT.*iv_keylock_timer' || { echo 'iv_keylock_timer goes through a stub'; exit 1; }
arm-linux-gnueabi-readelf -hd dist/stillpanel.bin | grep -E "Flags|NEEDED"
arm-linux-gnueabi-readelf -V dist/stillpanel.bin | grep -oE "GLIBC_[0-9.]+|GCC_[0-9.]+" | sort -u | tr '\n' ' '; echo
ls -l dist/stillpanel.bin | awk '{print $5 " bytes"}'
