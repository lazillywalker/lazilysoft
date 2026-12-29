#!/bin/bash
set -eu
umask 022
cd "$(dirname "$0")"
p=lazily-network-log-monitor
v=LazilyNetworkLogMonitor-0.1.4
out="$PWD/dist"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
root=$tmp/pkg
mkdir -p "$out" "$tmp/$v" "$root/DEBIAN" "$root/usr/"{bin,lib/$p,lib/systemd/user,share/applications,share/doc/$p}
install -m644 packaging/control "$root/DEBIAN/"
install -m755 packaging/remove "$root/usr/bin/lazily-network-log-remove"
install -m644 src/*.py src/help_* src/lang.tsv "$root/usr/lib/$p/"
install -m644 packaging/*.service packaging/*.timer "$root/usr/lib/systemd/user/"
install -m644 packaging/*.desktop "$root/usr/share/applications/"
install -m644 *.md "$root/usr/share/doc/$p/"
for item in "$p:gui" "lazily-network-log-cli:report" "lazily-network-log-decrypt:vault"; do
 bin="$root/usr/bin/${item%:*}"
 printf '#!/bin/sh\nexec /usr/bin/python3 -EsB /usr/lib/%s/%s.py "$@"\n' "$p" "${item#*:}" > "$bin"
 chmod 755 "$bin"
done
dpkg-deb --root-owner-group --build "$root" "$out/${p}_0.1.4-1_amd64.deb"
cp -r src packaging tests docs *.md build.sh "$tmp/$v/"
(cd "$tmp"; zip -qr "$v.zip" "$v" -x '*/__pycache__/*' '*.pyc')
cp "$tmp/$v.zip" "$out/"
(cd "$out"; sha256sum "${p}_0.1.4-1_amd64.deb" "$v.zip" > SHA256SUMS-0.1.4.txt)
