#!/bin/sh
# Starts Stillpanel from RAM. The reader gives its storage to the computer when a USB cable is plugged in,
# and an app that runs from that storage hangs the reader.
DIR=/mnt/ext1/applications/stillpanel
BIN=/tmp/stillpanel.bin

# Already running: bring it to the front.
PID=$(cat /tmp/stillpanel.pid 2>/dev/null)
if [ -n "$PID" ] && grep -q stillpanel "/proc/$PID/cmdline" 2>/dev/null; then
    for IV in /usr/bin/iv2sh /ebrmain/bin/iv2sh; do
        [ -f $IV ] && exec $IV SetActiveTask "$PID" 0
    done
    exit 1
fi

rm -f $BIN
cp $DIR/stillpanel.bin $BIN && chmod 755 $BIN || exit 1
cd /tmp
echo $$ >/tmp/stillpanel.pid
exec $BIN
