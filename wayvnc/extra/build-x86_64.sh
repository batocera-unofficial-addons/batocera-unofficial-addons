#!/bin/bash
# Builds wayvnc_x86_64.tar.gz, the WayVNC that wayvnc.sh and
# wayvnc_headless.sh install on x86_64. Run on a PC with Docker:
#
#   bash wayvnc/extra/build-x86_64.sh
#
# Built on Debian 13: its glibc is older than Batocera 44's, and its Nettle
# has the same library version (libnettle.so.8). WayVNC's own libraries
# (aml, neatvnc) and jansson are linked into the program, so everything else
# it needs is in Batocera. Built without H.264, which would tie it to one
# FFmpeg version: that is what broke the previous build on Batocera 44.
set -e

AML="v1.0.0 685035c9830aa89df02a43df89b644690bd885f5"
NEATVNC="v1.0.4 ffce32d6d04e702d5d8055e28e038c7f68a0caf4"
WAYVNC="v0.10.2 bb837459c75fd3c267d48af170ac7ed2566f67e5"

if [ "$1" != "--in-container" ]; then
    here="$(cd "$(dirname "$0")" && pwd)"
    exec docker run --rm -e OWNER="$(id -u):$(id -g)" -v "${here}:/out" \
        debian:trixie bash /out/build-x86_64.sh --in-container
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends git ca-certificates meson ninja-build gcc \
    pkg-config libwayland-dev libxkbcommon-dev libpixman-1-dev libdrm-dev libgbm-dev \
    libjansson-dev libpam0g-dev libturbojpeg0-dev libgnutls28-dev nettle-dev libgmp-dev \
    zlib1g-dev >/dev/null

fetch() {   # name, tag, commit, folder
    git -c advice.detachedHead=false clone -q --depth 1 -b "$2" "https://github.com/any1/$1.git" "$4"
    [ "$(git -C "$4" rev-parse HEAD)" = "$3" ] || { echo "$1 $2 is not commit $3"; exit 1; }
}
# shellcheck disable=SC2086
{
    fetch wayvnc $WAYVNC /src
    fetch neatvnc $NEATVNC /src/subprojects/neatvnc
    fetch aml $AML /src/subprojects/aml
}
# neatvnc looks for aml as its own subproject; meson shares the one above

# Only the static jansson is left, so it is linked in
rm -f /usr/lib/x86_64-linux-gnu/libjansson.so

cd /src
meson setup build --buildtype=release --default-library=static --prefix=/usr \
    -Dtests=false -Dman-pages=disabled -Dpam=enabled -Dscreencopy-dmabuf=enabled \
    -Dneatvnc:h264=disabled -Dneatvnc:jpeg=enabled -Dneatvnc:tls=enabled \
    -Dneatvnc:nettle=enabled -Dneatvnc:gbm=enabled
ninja -C build

mkdir -p /pkg/wayvnc/bin
install -s -m 755 build/wayvnc build/wayvncctl /pkg/wayvnc/bin/
tar -C /pkg --owner=0 --group=0 --sort=name -czf /out/wayvnc_x86_64.tar.gz wayvnc
chown "$OWNER" /out/wayvnc_x86_64.tar.gz
