#!/bin/bash
# Builds spelunkr-libs.tar.xz, the libraries SPELUNKR for PC needs that
# Batocera doesn't ship. Not run on devices: a maintainer runs it on any
# Linux machine with Docker, then uploads the result to the repo's
# "AppImages" release, where spelunkr.sh downloads it from.
#
# SPELUNKR for PC's Linux release is built on Ubuntu 24.04 and links FFmpeg 6
# (libavcodec.so.60, libavutil.so.58, libswscale.so.7). Batocera ships other
# FFmpeg versions, so this takes Ubuntu 24.04's FFmpeg 6 packages with every
# library they load, minus glibc. The launcher only uses the ones Batocera
# lacks (see spelunkr.sh), so the system's own graphics and audio libraries
# stay in charge. Each package's copyright file goes in licenses/.
#
# Run again when SPELUNKR for PC moves to another FFmpeg or Ubuntu release.
#
#   bash build-libs.sh [output directory]

set -euo pipefail

OUT="$(cd "${1:-.}" && pwd)"

docker run --rm -v "${OUT}:/out" ubuntu:24.04 bash -euc '
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends libavcodec60 libavutil58 libswscale7 xz-utils >/dev/null

L=/usr/lib/x86_64-linux-gnu
B=/tmp/spelunkr-libs
mkdir -p "$B/libs" "$B/licenses"

for f in $(ldd $L/libavcodec.so.60 $L/libavutil.so.58 $L/libswscale.so.7 | awk "/=>/ {print \$3}" | sort -u) \
         $L/libavcodec.so.60 $L/libavutil.so.58 $L/libswscale.so.7; do
    case "$(basename "$f")" in
        libc.so*|libm.so*|libpthread.so*|libdl.so*|librt.so*|ld-linux*) continue ;;
    esac
    cp -L "$f" "$B/libs/"
    pkg="$(dpkg -S "$(readlink -f "$f")" 2>/dev/null | head -n 1 | cut -d: -f1)"
    [ -n "$pkg" ] && echo "$pkg $(dpkg-query -W -f="\${Version}" "$pkg")" >> "$B/packages.txt"
done

sort -u -o "$B/packages.txt" "$B/packages.txt"
while read -r pkg _; do
    [ -f "/usr/share/doc/$pkg/copyright" ] && cp "/usr/share/doc/$pkg/copyright" "$B/licenses/$pkg.copyright"
done < "$B/packages.txt"

cat > "$B/README.txt" <<EOF
Libraries for SPELUNKR for PC on Batocera (BUA add-on spelunkr).
Copied unchanged from Ubuntu 24.04 (noble) packages, listed in packages.txt
with their versions; the source is in Ubuntu'"'"'s archive under the same
names and versions. Licenses are in licenses/.
Made by spelunkr/extra/build-libs.sh in the BUA repo on $(date -u +%Y-%m-%d).
EOF

tar -C /tmp -cJf /out/spelunkr-libs.tar.xz spelunkr-libs
chown "$(stat -c %u:%g /out)" /out/spelunkr-libs.tar.xz
'

ls -l "${OUT}/spelunkr-libs.tar.xz"
