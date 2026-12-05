#!/bin/sh
cd "$(dirname "$0")" || exit 1
. /mnt/SDCARD/System/etc/ex_config
export LD_LIBRARY_PATH="/usr/trimui/lib:/mnt/SDCARD/System/lib:/usr/lib:/lib"
exec python3 -u hub.py > hub.log 2>&1
