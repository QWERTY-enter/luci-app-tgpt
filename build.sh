#!/bin/sh
set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
cp -a root "$d/data"
printf '2.0\n' > "$d/debian-binary"
for part in data control; do
 src=control
 [ "$part" != data ] || src="$d/data"
 tar --owner=0 --group=0 --format=gnu -czf "$d/$part.tar.gz" -C "$src" .
done
tar --owner=0 --group=0 --format=gnu -czf luci-app-tgpt_2.1.0-1_all.ipk -C "$d" ./debian-binary ./data.tar.gz ./control.tar.gz
