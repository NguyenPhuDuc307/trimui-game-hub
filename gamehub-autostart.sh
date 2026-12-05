#!/bin/sh
# StockOS calls startup hooks before it initializes input and USB.
# Queue Game Hub after the stock menu starts so it inherits the normal game environment.
(
    app=/mnt/SDCARD/Apps/GameHub
    [ -x "$app/launch.sh" ] || exit 0
    mkdir /tmp/gamehub-autostart-once 2>/dev/null || exit 0
    for attempt in $(seq 1 45); do
        menu=$(pidof MainUI) && break
        sleep 1
    done
    [ -n "$menu" ] || exit 0
    sleep 2
    [ "$(pidof MainUI)" = "$menu" ] || exit 0
    [ ! -e /tmp/.cmdenc ] || exit 0
    # The stock launcher consumes this command and reopens MainUI when Hub exits.
    (set -C; printf '%s\n' '#!/bin/sh' 'cd /mnt/SDCARD/Apps/GameHub && exec /bin/sh ./launch.sh' > /tmp/cmd_to_run.sh) || exit 0
    kill -KILL "$menu"
) </dev/null >/tmp/gamehub-autostart.log 2>&1 &
