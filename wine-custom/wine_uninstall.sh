#!/bin/bash
# Uninstaller for Custom Wine, installed by wine.sh.
# Custom Wine installs Wine and Proton versions as folders in
# /userdata/system/wine/custom (vanilla.sh, tkg.sh, wine-ge.sh,
# ge-proton.sh, v40wine.sh), where versions you add yourself go too. So this
# lists the folders there and removes only the ones you tick. Nothing is
# removed without a choice, also with --ignore-warning.
# Steamy-AIO's dependency installers (in /userdata/system/wine/exe) are left;
# they belong with the Wine Dependencies add-ons.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

WINE_DIR="/userdata/system/wine/custom"

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Custom Wine..."

    local dir names=() items=() i
    for dir in "${WINE_DIR}"/*/; do
        [ -d "${dir}" ] || continue
        dir="${dir%/}"
        names+=("${dir##*/}")
    done
    if [ "${#names[@]}" -eq 0 ]; then
        echo "No Wine or Proton versions are installed in ${WINE_DIR}."
        echo "Custom Wine uninstalled."
        return 0
    fi

    # Numbers as the tags, so folder names never pass through the shell
    for i in "${!names[@]}"; do
        items+=("$((i + 1))" "${names[i]}" off)
    done
    local chosen=""
    if command -v dialog >/dev/null 2>&1; then
        chosen="$(dialog --stdout --title "Custom Wine" --checklist \
            "Choose the Wine and Proton versions to remove.\nGames set to use a removed version need another one picked." \
            0 0 0 "${items[@]}")"
    fi

    local n removed=0
    for n in $(echo "${chosen}" | tr -cs '0-9' ' '); do
        [ "${n}" -ge 1 ] && [ "${n}" -le "${#names[@]}" ] || continue
        rm -rf "${WINE_DIR:?}/${names[n - 1]:?}"
        echo "Removed ${names[n - 1]}."
        removed=$((removed + 1))
    done
    bua_remove_empty_dirs "${WINE_DIR}"

    [ "${removed}" -eq 0 ] && echo "No Wine or Proton versions were removed."
    echo "Custom Wine uninstalled."
    local left=()
    for i in "${names[@]}"; do
        [ -d "${WINE_DIR}/${i}" ] && left+=("${WINE_DIR}/${i}")
    done
    bua_kept "Wine and Proton versions" "${left[@]}"
}

main "$@"
