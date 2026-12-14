#!/bin/sh
set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
version=$(awk '/^Version:/ {print $2}' control/control)
grep -Fqx "APP_VERSION = '$version'" root/usr/lib/tgpt-ui/core.py
cp -a root "$d/data"
printf '2.0\n' > "$d/debian-binary"
for part in data control; do
 src=control
 [ "$part" != data ] || src="$d/data"
 tar --owner=0 --group=0 --format=gnu -czf "$d/$part.tar.gz" -C "$src" .
done
tar --owner=0 --group=0 --format=gnu -czf "luci-app-tgpt_${version}_all.ipk" -C "$d" ./debian-binary ./data.tar.gz ./control.tar.gz
sha256sum "luci-app-tgpt_${version}_all.ipk" > SHA256SUMS
