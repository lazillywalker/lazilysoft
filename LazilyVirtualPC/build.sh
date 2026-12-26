#!/bin/sh
set -eu
cd "$(dirname "$0")"
chmod 755 pkg/usr/bin/lazily-virtual-pc
dpkg-deb --root-owner-group --build pkg lazily-virtual-pc_0.1.7-1_amd64.deb
