#!/bin/bash
# Installer for Distrobox (https://github.com/89luca89/distrobox): run Ubuntu,
# Fedora, Arch and other Linux distributions in a "box" on Batocera, sharing
# its files, screen, sound and graphics card. Adds the `distrobox` command.
#
# Distrobox needs a container engine, so a private Podman comes with it
# (https://github.com/mgoltzsche/podman-static). It has no service and doesn't
# touch BUA's Docker add-on.

APP_NAME="Distrobox"
owner="89luca89"
repo="distrobox"
BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
SRC="${DISTROBOX_SRC:-${BUA_RAW}/distrobox/extra}"   # DISTROBOX_SRC: another source, for testing
# Podman 5, not 6: 6 can't run with the older cgroups BUA's Docker add-on mounts
PODMAN_URL="https://github.com/mgoltzsche/podman-static/releases/download/v5.8.11/podman-linux-amd64.tar.gz"
PODMAN_SHA256="52803062a9669ac11c2ab4666bc9ec84c53b940e0228c8a651ecf9926ec16486"

APP_DIR="/userdata/system/add-ons/distrobox"

fail() {
    echo "ERROR: $1"
    dialog --title "${APP_NAME}" --msgbox "$1" 9 64 2>/dev/null
    exit 1
}

[ "$(uname -m)" = "x86_64" ] || fail "${APP_NAME} is only set up for x86_64 PCs."
for tool in curl jq tar sha256sum; do
    command -v "${tool}" >/dev/null || fail "This Batocera is missing ${tool}."
done
modprobe overlay 2>/dev/null
grep -qw overlay /proc/filesystems || fail "This Batocera's kernel can't run containers (no overlay support)."
# Boxes need a Linux file system for their files
case "$(stat -fc %T /userdata)" in
    ext2/ext3|btrfs|xfs|f2fs) ;;
    *) fail "${APP_NAME} needs /userdata on ext4, btrfs, xfs or f2fs. Yours is $(stat -fc %T /userdata)." ;;
esac

mkdir -p "${APP_DIR}"/{bin,tools,conf,storage} || fail "Could not write to ${APP_DIR}."
tmp="$(mktemp -d "${APP_DIR}/.install.XXXXXX")" || fail "Could not write to ${APP_DIR}."
trap 'rm -rf "${tmp}"' EXIT

# Step 1: Download everything first, so a failure leaves an installed copy as it was
echo "Looking for the newest ${APP_NAME}..."
release="$(curl -fsSL "https://api.github.com/repos/${owner}/${repo}/releases/latest" | jq -r '
    .tag_name as $t | first(.assets[] | select(.name == "distrobox-linux-amd64.tar.gz")
    | "\($t) \(.browser_download_url) \(.digest // "")") // empty')"
read -r release_tag url digest <<< "${release}"
[ -n "${url}" ] || fail "Could not find ${APP_NAME} on GitHub. Try again later."
echo "Downloading ${APP_NAME} ${release_tag}..."
curl -fL --progress-bar -o "${tmp}/distrobox.tar.gz" "${url}" || fail "Could not download ${APP_NAME}."
if [ -n "${digest}" ] && [ "sha256:$(sha256sum "${tmp}/distrobox.tar.gz" | cut -d' ' -f1)" != "${digest}" ]; then
    fail "The ${APP_NAME} download doesn't match its checksum. Try again."
fi
echo "Downloading Podman..."
curl -fL --progress-bar -o "${tmp}/podman.tar.gz" "${PODMAN_URL}" || fail "Could not download Podman."
echo "${PODMAN_SHA256}  ${tmp}/podman.tar.gz" | sha256sum -c --status || fail "The Podman download doesn't match its checksum. Try again."
for f in distrobox crun-wrapper; do
    curl -fsSL --retry 3 -o "${tmp}/${f}" "${SRC}/${f}" || fail "Could not download ${APP_NAME}'s ${f} script."
    bash -n "${tmp}/${f}" || fail "The downloaded ${f} script is damaged. Try again."
done
{ mkdir "${tmp}/d" "${tmp}/p" && tar --no-same-owner -xzf "${tmp}/distrobox.tar.gz" -C "${tmp}/d" \
    && tar --no-same-owner -xzf "${tmp}/podman.tar.gz" -C "${tmp}/p" --strip-components=1; } || fail "Could not unpack the downloads. Check the free space."
[ -f "${tmp}/d/distrobox" ] && [ -f "${tmp}/p/usr/local/bin/podman" ] || fail "The downloads don't hold the expected files."

# Step 2: Put it in place. bin/ holds only the command: BUA links that folder
# into /usr/bin. Boxes and their files (storage/) are left alone.
echo "Installing..."
for f in "${tmp}/d/distrobox" "${tmp}"/p/usr/local/bin/{podman,crun,pasta} \
         "${tmp}"/p/usr/local/lib/podman/{conmon,netavark,aardvark-dns,catatonit}; do
    chmod a+x "$f" && mv -f "$f" "${APP_DIR}/tools/" || fail "Could not install $(basename "$f")."
done
mv -f "${tmp}/p/etc/containers/seccomp.json" "${APP_DIR}/conf/seccomp.json"
chmod a+x "${tmp}/distrobox" "${tmp}/crun-wrapper" && mv -f "${tmp}/crun-wrapper" "${APP_DIR}/tools/crun-wrapper" \
    && mv -f "${tmp}/distrobox" "${APP_DIR}/bin/distrobox" || fail "Could not write to ${APP_DIR}."

cat > "${APP_DIR}/conf/containers.conf" <<EOF
[containers]
seccomp_profile = "${APP_DIR}/conf/seccomp.json"
log_driver = "k8s-file"
# Distrobox shares the home folder; ROMs, BIOS files and saves are outside it
volumes = ["/userdata:/userdata:rslave"]
[engine]
cgroup_manager = "cgroupfs"
events_logger = "file"
runtime = "crun"
helper_binaries_dir = ["${APP_DIR}/tools"]
conmon_path = ["${APP_DIR}/tools/conmon"]
[engine.runtimes]
crun = ["${APP_DIR}/tools/crun-wrapper"]
EOF
cat > "${APP_DIR}/conf/storage.conf" <<EOF
[storage]
driver = "overlay"
runroot = "/run/bua-distrobox"
graphroot = "${APP_DIR}/storage"
EOF
echo 'unqualified-search-registries = ["docker.io"]' > "${APP_DIR}/conf/registries.conf"
echo '{"default":[{"type":"insecureAcceptAnything"}]}' > "${APP_DIR}/conf/policy.json"

# Ready now; BUA's symlink manager makes the same link at boot
[ -e /usr/bin/distrobox ] || ln -sfn "${APP_DIR}/bin/distrobox" /usr/bin/distrobox

# Step 3: Check that it runs
"${APP_DIR}/bin/distrobox" podman info >/dev/null 2>"${tmp}/err" \
    || fail "${APP_NAME} is installed, but Podman doesn't start: $(tail -n 1 "${tmp}/err")"

if [ -n "${release_tag}" ] && declare -F bua_register >/dev/null 2>&1; then
    bua_register "${release_tag}" "github_release" "${owner}" "${repo}" "custom" "" "" "" "${release_tag}"
fi

echo "${APP_NAME} ${release_tag} installed."
dialog --title "${APP_NAME} Installed" --msgbox \
"Use ${APP_NAME} from a terminal or SSH.\n\nMake a box:\n  distrobox create --name ubuntu --image ubuntu:24.04\n\nGo into it (the first time takes a minute or two):\n  distrobox enter ubuntu\n\nApps that look for Distrobox, such as some recomps, now find it by themselves." \
16 66 2>/dev/null
