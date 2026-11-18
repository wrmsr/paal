#!/bin/bash
# Builds $A64/sysroot: Ubuntu noble (24.04) arm64 packages from ports.ubuntu.com, unpacked with dpkg-deb -x.
# Picks, for each package, the newest version in noble-updates, else noble (main). Writes the exact list of
# URLs used to $A64/debs/USED.txt.
set -euo pipefail
. "$(dirname -- "$0")/env.sh"

MIRROR=http://ports.ubuntu.com/ubuntu-ports

PKGS="
libc6 libc6-dev linux-libc-dev libcrypt1 libcrypt-dev
libgcc-s1 libgcc-13-dev libstdc++6 libstdc++-13-dev libatomic1 libitm1 libgomp1 libasan8 liblsan0 libtsan2 libubsan1 libhwasan0
zlib1g zlib1g-dev
libffi8 libffi-dev
libbz2-1.0 libbz2-dev
liblzma5 liblzma-dev
libsqlite3-0 libsqlite3-dev
libssl3t64 libssl-dev
libzstd1 libzstd-dev
"
# (libatomic1 ... libhwasan0 are only there because libgcc-13-dev has dangling links without them; clang's
# driver wants crtbegin.o/libgcc.a from libgcc-13-dev and libgcc_s from libgcc-s1.)

mkdir -p "$A64_DEBS" "$A64/idx"
cd "$A64/idx"
for pocket in noble noble-updates; do
    if [ ! -f Packages-$pocket ]; then
        curl -fsSL -o Packages-$pocket.xz $MIRROR/dists/$pocket/main/binary-arm64/Packages.xz
        xz -d Packages-$pocket.xz
    fi
done

# name -> Filename, noble-updates winning over noble
python3 -I - $PKGS > "$A64_DEBS/files.txt" <<'EOF'
import sys
want = sys.argv[1:]
found = {}
for pocket in ('noble', 'noble-updates'):
    with open(f'Packages-{pocket}', encoding='utf-8') as f:
        for para in f.read().split('\n\n'):
            d = {}
            for line in para.split('\n'):
                if line[:1] not in (' ', '\t', '') and ':' in line:
                    k, _, v = line.partition(':')
                    d[k] = v.strip()
            if d.get('Package') in want:
                found[d['Package']] = (d['Version'], d['Filename'], d.get('SHA256', ''))
missing = [p for p in want if p not in found]
if missing:
    sys.exit(f'not in the indexes: {missing}')
for p in want:
    v, fn, sha = found[p]
    print(p, v, fn, sha)
EOF

: > "$A64_DEBS/USED.txt"
while read -r name ver fn sha; do
    deb="$A64_DEBS/$(basename "$fn")"
    if [ ! -f "$deb" ]; then
        curl -fsSL -o "$deb.part" "$MIRROR/$fn"
        mv "$deb.part" "$deb"
    fi
    echo "$sha  $deb" | sha256sum -c --quiet -
    echo "$name $ver $MIRROR/$fn" >> "$A64_DEBS/USED.txt"
done < "$A64_DEBS/files.txt"

rm -rf "$A64_SYSROOT"
mkdir -p "$A64_SYSROOT"
for deb in "$A64_DEBS"/*.deb; do
    dpkg-deb -x "$deb" "$A64_SYSROOT"
done
# noble is usr-merged: the packages ship only usr/lib; the loader path /lib/ld-linux-aarch64.so.1 needs this.
[ -e "$A64_SYSROOT/lib" ] || ln -s usr/lib "$A64_SYSROOT/lib"

echo "sysroot: $A64_SYSROOT ($(du -sh "$A64_SYSROOT" | cut -f1)); packages:"
cat "$A64_DEBS/USED.txt"
