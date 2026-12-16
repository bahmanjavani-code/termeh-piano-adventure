#!/bin/sh
# Only input names, no serial numbers or raw input events.
for f in /sys/class/input/input*/name; do
  if [ -r "$f" ]; then cat "$f"; fi
done
if [ -r /proc/bus/input/devices ]; then
  grep '^N: Name=' /proc/bus/input/devices
fi
