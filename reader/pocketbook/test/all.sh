#!/bin/sh
# Runs all parts of the tests at the same time and prints only what is wrong. Used by build.sh.
S=FRSCSDK/arm-none-linux-gnueabi/sysroot
for kind in host arm; do for part in touch page trouble; do
	(docker run --rm --init -v "$PWD:/w" -w /w stillpanel-build sh test/build_in_docker.sh test-$kind $S $part >.sdk/test-$kind-$part.txt 2>&1 || echo FAILED >>.sdk/test-$kind-$part.txt) &
done; done; wait
echo "$(cat .sdk/test-*.txt | grep -c '^ok ') checks passed"
grep -v '^ok ' .sdk/test-*.txt | cut -c1-300 | head -${1:-40}
! grep -q '^FAILED' .sdk/test-*.txt
