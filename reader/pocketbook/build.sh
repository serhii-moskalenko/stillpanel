#!/bin/sh
# Builds the app for PocketBook in Docker, tests that same file under an ARM emulator and puts it into the integration.
set -eu
cd "$(dirname "$0")"
SYS=FRSCSDK/arm-none-linux-gnueabi/sysroot
if [ ! -d .sdk/$SYS/lib ]; then
    git clone -q --filter=blob:none --no-checkout https://github.com/blchinezu/pocketbook-sdk .sdk
    git -C .sdk sparse-checkout set --no-cone "/$SYS/lib/" "/$SYS/usr/include/" "/$SYS/usr/lib/crt*.o" \
        "/$SYS/usr/lib/libc.so" "/$SYS/usr/lib/libc_nonshared.a" "/$SYS/usr/lib/libinkview*"
    git -C .sdk checkout -q "$(cat sdk.commit)"
fi
docker build -q -t stillpanel-build docker >/dev/null
docker run --rm --init -v "$PWD:/w" -w /w stillpanel-build sh test/build_in_docker.sh build "$SYS"
# The host build has the sanitizers, the ARM one is the file itself on the reader's glibc 2.5.
sh test/all.sh
cp dist/stillpanel.bin dist/stillpanel.app ../../custom_components/stillpanel/reader/
