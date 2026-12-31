#!/bin/bash
# Opens the window, takes its picture, and checks that its engine starts and stops with it.
#     open.sh <picture.png> <the app> [its options]
# On a machine with no screen: dbus-run-session -- xvfb-run -a -s '-screen 0 1000x900x24' open.sh ...
picture=$1; shift
"$@" & app=$!
engine=
for _ in $(seq 1 40); do
    engine=$(ps -eo pid=,args= | awk '/python\/bin\/python3 -m muninn serve/ && !/awk/ { print $1; exit }')
    [ -n "$engine" ] && break
    sleep 1
done
sleep 5
import -window root "$picture"
if [ -z "$engine" ]; then echo "the window did not start the engine"; exit 1; fi
window=$(ps -o ppid= -p "$engine" | tr -d ' ')
kill "$window"
for _ in $(seq 1 15); do
    kill -0 "$engine" 2>/dev/null || { echo "the engine started and stopped with the window"; wait "$app"; exit 0; }
    sleep 1
done
echo "the engine outlived the window"; exit 1
