#!/bin/bash
# Uninstaller for Wine Dependencies x86, installed by
# install_redist_dependencies32.sh.
#
# The installer puts the x86 Visual C++ redistributables and the DirectX
# redistributable (directx_Jun2010_redist.exe) in /userdata/system/wine/exe.
# On the next Windows game launch, Batocera's wine runner installs every .exe
# found there into that game's bottle and moves the .exe to
# /userdata/system/wine/installed.exe. Wine Manager's "disable redist
# install" Ports entry renames the folder to exe.bak. This script removes
# the add-on's files from all three folders, and the folders themselves when
# nothing else is left in them.
#
# What was already installed into a game's Wine bottle stays there: it can
# only be removed by deleting that bottle.
#
# The DirectX installer is the same file Wine Dependencies x64
# (install_redist_dependencies64.sh) downloads. If its files are found, the
# script asks before removing it (--ignore-warning removes it without
# asking).

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

# Same folder as the installer
WINE_EXE_DIR="/userdata/system/wine/exe"
# Folders Batocera's wine runner and Wine Manager move these files to
WINE_EXE_BAK_DIR="${WINE_EXE_DIR}.bak"
WINE_INSTALLED_DIR="${WINE_EXE_DIR%/*}/installed.exe"
WINE_DIRS=("${WINE_EXE_DIR}" "${WINE_EXE_BAK_DIR}" "${WINE_INSTALLED_DIR}")

# The x86 installers the installer downloads
VCREDIST_FILES=(
    vcredist_x86_2005.exe
    vcredist_x86_2008.exe
    vcredist_x86_2010.exe
    vcredist_x86_2012.exe
    vcredist_x86_2013.exe
    vcredist_x86_2015.exe
    vcredist_x86_2017.exe
    vcredist_x86_2019.exe
    vcredist_x86_2015_2019.exe
)
DIRECTX_FILE="directx_Jun2010_redist.exe"

# Removes the named files from every folder, with the copies wget makes when
# the installer runs again (name.exe.1) and the backups Batocera makes when
# it moves a file already in installed.exe (name.exe.~1~).
remove_files() {
    local dir name
    for dir in "${WINE_DIRS[@]}"; do
        [ -d "${dir}" ] || continue
        for name in "$@"; do
            rm -f "${dir:?}/${name}" "${dir:?}/${name}".[0-9]* "${dir:?}/${name}".~[0-9]*~
        done
    done
}

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Wine Dependencies x86..."

    remove_files "${VCREDIST_FILES[@]}"
    echo "Removed the x86 Visual C++ redistributables."

    # The DirectX installer is shared with Wine Dependencies x64
    local dir x64_dirs=""
    for dir in "${WINE_DIRS[@]}"; do
        compgen -G "${dir}/vcredist_x64_*" >/dev/null && x64_dirs="${x64_dirs}\n  ${dir}"
    done
    if [ -z "${x64_dirs}" ] || bua_ask "Wine Dependencies x86" \
        "The DirectX installer is also used by Wine Dependencies x64, which is still installed (its files are in:${x64_dirs}).\n\nRemove the DirectX installer anyway?"; then
        remove_files "${DIRECTX_FILE}"
        echo "Removed the DirectX redistributable."
    else
        echo "Kept the DirectX installer for Wine Dependencies x64."
    fi

    # Only when nothing else is left in them (Steamy-AIO, Wine Dependencies
    # x64 and you can put files there too)
    bua_remove_empty_dirs "${WINE_DIRS[@]}"

    echo "Wine Dependencies x86 uninstalled."
    echo "Anything already installed into a game's Wine bottle stays there."
}

main "$@"
