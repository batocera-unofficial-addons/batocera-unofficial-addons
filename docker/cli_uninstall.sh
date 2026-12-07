#!/bin/bash
# Uninstaller for CLI Tools, installed by cli.sh into /userdata/system/cli.
# Stops CLI Tools, unmounts what it mounted inside its folder, and removes
# the program (usr, lib, etc and run).
# Its home folder and containers are kept unless you say Yes when asked;
# with --ignore-warning they are deleted without asking.
# If something inside the folder can't be unmounted, nothing is deleted:
# reboot and uninstall again.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

APP_DIR="/userdata/system/cli"

# The mount points inside APP_DIR, deepest first
cli_mounts() {
    awk -v dir="${APP_DIR}/" 'index($2, dir) == 1 { print $2 }' /proc/mounts | sort -r
}

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling CLI Tools..."

    bua_stop "${APP_DIR}/"

    # Never delete through a mount: that would reach the system folders
    # CLI Tools mounted inside its folder
    local mount
    for mount in $(cli_mounts); do
        umount "${mount}" 2>/dev/null || umount -l "${mount}" 2>/dev/null
    done
    if [ -n "$(cli_mounts)" ]; then
        echo "CLI Tools still has folders mounted, so nothing was removed:"
        cli_mounts | sed 's/^/  /'
        echo "Reboot and uninstall CLI Tools again."
        exit 1
    fi

    rm -f /userdata/system/cli.tar.xz
    if [ -d "${APP_DIR}" ]; then
        rm -rf --one-file-system "${APP_DIR:?}/usr" "${APP_DIR:?}/lib" "${APP_DIR:?}/etc" "${APP_DIR:?}/run"
    fi

    local data=() dir
    for dir in "${APP_DIR}/home" "${APP_DIR}/containers"; do
        [ -e "${dir}" ] && data+=("${dir}")
    done
    if [ "${#data[@]}" -gt 0 ] && bua_ask "CLI Tools" \
        "Also delete CLI Tools' home folder and containers, with anything you saved or installed in them?\n\n$(printf '%s\n' "${data[@]}")"; then
        rm -rf --one-file-system "${data[@]}"
    fi
    bua_remove_empty_dirs "${APP_DIR}"

    echo "CLI Tools uninstalled."
    bua_kept "CLI Tools home folder and containers" "${data[@]}"
}

main "$@"
