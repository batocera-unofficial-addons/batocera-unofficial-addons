#!/bin/bash
# Uninstaller for Distrobox, installed by distrobox.sh.
# Removes Distrobox and its Podman. The boxes, with everything installed in
# them, are deleted only if you say Yes. BUA's Docker add-on isn't touched.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/add-ons/distrobox"
POLICY="/userdata/system/.config/containers/policy.json"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Distrobox..."

    # Boxes must be stopped before their files can go
    if [ -x "${APP_DIR}/bin/distrobox" ]; then
        "${APP_DIR}/bin/distrobox" podman stop --all --time 5 >/dev/null 2>&1
        "${APP_DIR}/bin/distrobox" podman umount --all >/dev/null 2>&1
    fi
    bua_stop "${APP_DIR}/tools/"

    if [ -d "${APP_DIR}/storage/overlay-containers" ] && grep -qs '"id"' "${APP_DIR}/storage/overlay-containers/containers.json"; then
        size="$(du -sh "${APP_DIR}/storage" 2>/dev/null | cut -f1)"
        if bua_ask "Distrobox" "Also delete your boxes and everything installed in them (${size})?\n\nFiles in your Batocera folders are not affected."; then
            # Also takes out the menu entries Distrobox made for them
            "${APP_DIR}/bin/distrobox" rm --all --force >/dev/null 2>&1 < /dev/null
            remove_storage
        fi
    else
        remove_storage
    fi

    [ "$(readlink /usr/bin/distrobox)" = "${APP_DIR}/bin/distrobox" ] && rm -f /usr/bin/distrobox
    cmp -s "${POLICY}" "${APP_DIR}/conf/policy.json" && rm -f "${POLICY}"
    rm -rf "${APP_DIR:?}/bin" "${APP_DIR:?}/tools" "${APP_DIR:?}/conf" /run/bua-distrobox
    bua_remove_empty_dirs "${POLICY%/*}" "${APP_DIR}"

    echo "Distrobox uninstalled."
    bua_kept "boxes" "${APP_DIR}/storage"
}

# Never while something is still mounted in there: a box sees /userdata
remove_storage() {
    if grep -q " ${APP_DIR}/storage/" /proc/mounts; then
        echo "A box is still in use, so the boxes were left in ${APP_DIR}/storage. Reboot and uninstall again to delete them."
        return
    fi
    rm -rf "${APP_DIR:?}/storage"
}

main "$@"
