#!/bin/sh
set -eu
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
curl -fsSL https://files.pythonhosted.org/packages/c7/78/14f5fd9012a1bf5f72d060c2aa7121b02c190446c9cf6a4e4c3fcab79c29/tgpt-0.1.0-py3-none-any.whl -o "$d/pkg.zip"
echo "abc978374bca3d4a80ee118a0fd742c123ef19988fc538b9a483cd5cd2d5e83c  $d/pkg.zip" | sha256sum -c -
cp -a root "$d/data"
unzip -q "$d/pkg.zip" -d "$d/data/usr/lib/tgpt-ui"
printf '2.0\n' > "$d/debian-binary"
for part in data control; do
 src=control
 [ "$part" != data ] || src="$d/data"
 tar --owner=0 --group=0 --format=gnu -czf "$d/$part.tar.gz" -C "$src" .
done
tar --owner=0 --group=0 --format=gnu -czf luci-app-tgpt_1.1.0-1_all.ipk -C "$d" ./debian-binary ./data.tar.gz ./control.tar.gz
