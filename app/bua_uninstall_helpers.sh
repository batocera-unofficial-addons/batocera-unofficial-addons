#!/bin/bash
# Shared steps for BUA add-on uninstallers.
#
# An uninstaller loads these before doing anything, and stops if it can't:
#
#   BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
#   helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
#       || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
#   eval "${helpers}"
#   bua_uninstall_args "$@"
#
# Then, in the order of the Prism Launcher uninstaller:
#   bua_stop                stop the running app
#   bua_remove_game         drop its Ports (or other system) entry: launcher,
#                           .keys, images and gamelist entry
#   rm ...                  remove the program files (the add-on's own job:
#                           only it knows which files are program and which
#                           are your data)
#   bua_remove_desktop_entry, bua_remove_boot_line, bua_remove_service,
#   bua_remove_container
#   bua_reload_games
#   bua_kept / bua_ask      say what was kept, or ask before deleting it
#
# Every function is safe to call when its target isn't there, so an
# uninstaller can run twice, or after a half-finished install.

BUA_PORTS_DIR="/userdata/roms/ports"
BUA_CUSTOM_SH="/userdata/system/custom.sh"
BUA_ES_API="http://127.0.0.1:1234"

# Set by bua_uninstall_args: true when run with --ignore-warning (the bua
# command's --ignore-warning, LB+RB in the BUA app)
BUA_IGNORE_WARNING=false

bua_uninstall_args() {
    local arg
    for arg in "$@"; do
        [ "${arg}" = "--ignore-warning" ] && BUA_IGNORE_WARNING=true
    done
    return 0
}

# bua_stop <pattern>...
# Stops every process whose command line contains a pattern, such as the
# add-on's folder ("/userdata/system/add-ons/foo/"). Waits up to 3 seconds,
# then kills what is left.
bua_stop() {
    local pattern i
    for pattern in "$@"; do
        [ -n "${pattern}" ] || continue
        pkill -f -- "${pattern}" 2>/dev/null || continue
        for i in 1 2 3; do
            pgrep -f -- "${pattern}" >/dev/null || break
            sleep 1
        done
        pkill -9 -f -- "${pattern}" 2>/dev/null
    done
    return 0
}

# bua_remove_game <launcher> [image]...
# Removes a launcher from an EmulationStation system with its .keys file, the
# given images and its gamelist entry. <launcher> is a full path such as
# /userdata/roms/ports/Foo.sh; images are file names in that system's
# images folder.
bua_remove_game() {
    local launcher="$1"
    shift
    local dir="${launcher%/*}" file="${launcher##*/}"
    local system="${dir##*/}" gamelist="${dir}/gamelist.xml" image

    # ES keeps a played game's stats in memory and writes them back to
    # gamelist.xml on the next reload, which brings back the entry removed
    # below. Removing the game through ES first drops it from memory.
    curl -s -X POST "${BUA_ES_API}/removegames/${system}" \
        -d "<gameList><game><path>${launcher}</path></game></gameList>" >/dev/null 2>&1

    rm -f "${launcher}" "${launcher}.keys"
    for image in "$@"; do
        [ -n "${image}" ] && rm -f "${dir}/images/${image}"
    done

    # On Batocera 43 removegames removes nothing (ES answers 204 "No game
    # removed"; fixed after 43.1), so ES still lists the game. A reload
    # without the launcher makes ES write out what it holds and drop the
    # game; wait for that before deleting the entry, so nothing writes it back.
    if bua_es_lists "${system}" "${launcher}"; then
        bua_reload_games_and_wait "${system}" "${launcher}"
    fi

    # Entries name the launcher relative to the system (./Foo.sh) or, from a
    # few installers, by its full path
    if [ -f "${gamelist}" ] && grep -qF -e "./${file}<" -e ">${launcher}<" "${gamelist}"; then
        xmlstarlet ed -d "/gameList/game[path='./${file}' or path='${launcher}']" "${gamelist}" > "${gamelist}.tmp" \
            && mv "${gamelist}.tmp" "${gamelist}"
    fi
    rm -f "${gamelist}.tmp"
    return 0
}

# bua_remove_boot_line <text>...
# Removes every custom.sh line that contains one of the texts (matched as
# plain text, not a pattern), such as the add-on's restore script.
bua_remove_boot_line() {
    local text
    [ -f "${BUA_CUSTOM_SH}" ] || return 0
    for text in "$@"; do
        [ -n "${text}" ] || continue
        grep -vF -- "${text}" "${BUA_CUSTOM_SH}" > "${BUA_CUSTOM_SH}.tmp"
        # grep exits 1 when every line matched; the file is then empty
        cat "${BUA_CUSTOM_SH}.tmp" > "${BUA_CUSTOM_SH}"
        rm -f "${BUA_CUSTOM_SH}.tmp"
    done
    return 0
}

# bua_remove_desktop_entry <file.desktop> [persistent copy]...
# Removes the F1 Applications entry from /usr/share/applications and the
# copies an add-on keeps to restore it at boot.
bua_remove_desktop_entry() {
    local name="$1"
    shift
    [ -n "${name}" ] && rm -f "/usr/share/applications/${name}"
    [ $# -gt 0 ] && rm -f "$@"
    return 0
}

# bua_remove_service <name>
# Stops and disables a Batocera service and removes its script.
bua_remove_service() {
    local name="$1"
    [ -n "${name}" ] || return 0
    if [ -f "/userdata/system/services/${name}" ]; then
        batocera-services stop "${name}" >/dev/null 2>&1
        batocera-services disable "${name}" >/dev/null 2>&1
        rm -f "/userdata/system/services/${name}"
    fi
    return 0
}

# bua_remove_container <container> [image]...
# Stops and removes a Docker container, then the given images (Docker keeps
# an image another container still uses). Leaves Docker itself and the
# folders the container used. Returns 1 if Docker isn't running, so the
# container couldn't be checked.
bua_remove_container() {
    local name="$1" image
    shift
    [ -n "${name}" ] || return 0
    command -v docker >/dev/null 2>&1 || return 0
    if ! docker info >/dev/null 2>&1; then
        echo "Docker isn't running, so the ${name} container and its image were left."
        echo "Start Docker and uninstall again to remove them."
        return 1
    fi
    if docker ps -a --format '{{.Names}}' | grep -qxF -- "${name}"; then
        echo "Removing the ${name} container..."
        docker rm -f "${name}" >/dev/null 2>&1
    fi
    for image in "$@"; do
        [ -n "${image}" ] || continue
        docker image inspect "${image}" >/dev/null 2>&1 || continue
        docker rmi "${image}" >/dev/null 2>&1 && echo "Removed the ${image} image."
    done
    return 0
}

# Where Batocera's Flatpak apps keep their data: ~/.var/app/<app id>, with
# Flatpak's home in /userdata/saves/flatpak/data
BUA_FLATPAK_DATA="/userdata/saves/flatpak/data/.var/app"

# bua_remove_flatpak <app id> <data description> [old entry]...
# Uninstalls a Flatpak app and removes its launcher in Batocera's flatpak
# system (the .flatpak file holding the app id, with its image and gamelist
# entry; batocera-flatpak-update never removes those). [old entry] names
# .flatpak entries older installers added by hand. The app's data folder is
# deleted only if the user says Yes when asked.
bua_remove_flatpak() {
    local id="$1" what="$2"
    shift 2
    local data="${BUA_FLATPAK_DATA}/${id}" dir="/userdata/roms/flatpak" file entry
    [ -n "${id}" ] || return 0
    if command -v flatpak >/dev/null 2>&1 && flatpak info "${id}" >/dev/null 2>&1; then
        echo "Removing the ${id} Flatpak..."
        flatpak uninstall --system -y "${id}" >/dev/null 2>&1 \
            || flatpak uninstall -y "${id}" >/dev/null 2>&1
    fi
    for file in "${dir}"/*.flatpak; do
        [ -f "${file}" ] && [ "$(head -n 1 "${file}")" = "${id}" ] || continue
        entry="${file##*/}"
        bua_remove_game "${file}" "${entry%.flatpak}.png"
    done
    for entry in "$@"; do
        [ -n "${entry}" ] && bua_remove_game "${dir}/${entry}"
    done
    if [ -d "${data}" ] && bua_ask "${what:-${id}}" \
        "Also delete ${what:-its data}?\n\n${data}"; then
        rm -rf "${data:?}"
    fi
    return 0
}

# bua_remove_empty_dirs <dir>...
# Removes each folder only if it is empty, deepest first as given.
bua_remove_empty_dirs() {
    local dir
    for dir in "$@"; do
        [ -n "${dir}" ] && rmdir "${dir}" 2>/dev/null
    done
    return 0
}

bua_reload_games() {
    curl -s "${BUA_ES_API}/reloadgames" >/dev/null 2>&1
    return 0
}

# bua_es_lists <system> <launcher>
# True if EmulationStation is running and lists <launcher> (a full path) in
# <system>.
bua_es_lists() {
    curl -s --max-time 5 "${BUA_ES_API}/systems/$1/games" 2>/dev/null | grep -qF "\"$2\""
}

# bua_reload_games_and_wait <system> <launcher>
# Reloads the game lists and waits until the reload is done and ES no longer
# lists <launcher>. While ES reloads, /systems answers an empty list. A
# reload can take minutes when the ROMs are on a network share, so this gives
# up after 5 minutes.
bua_reload_games_and_wait() {
    local waited=0
    echo "Waiting for EmulationStation to reload its game lists (this can take a few minutes)..."
    # "command": in the BUA app, curl is a function that puts reloads off
    # until BUA closes, and this would wait the full 5 minutes for nothing
    command curl -s "${BUA_ES_API}/reloadgames" >/dev/null 2>&1
    while [ "${waited}" -lt 300 ]; do
        sleep 5
        waited=$((waited + 5))
        curl -s --max-time 5 "${BUA_ES_API}/systems" 2>/dev/null | grep -q '"name"' || continue
        bua_es_lists "$1" "$2" || return 0
    done
    return 0
}

# bua_ask <title> <question>
# Asks a yes/no question in the BUA app (or a terminal). Returns 0 for Yes;
# No, a 60-second timeout and no terminal all count as No. With
# --ignore-warning every question is answered Yes without asking.
bua_ask() {
    [ "${BUA_IGNORE_WARNING}" = "true" ] && return 0
    command -v dialog >/dev/null 2>&1 || return 1
    dialog --title "$1" --clear --defaultno --timeout 60 --yesno "$2" 0 0
}

# bua_kept <what> <dir>...
# Tells the user which of their data was kept, for the folders that are
# still there.
bua_kept() {
    local what="$1" dir shown=false
    shift
    for dir in "$@"; do
        [ -e "${dir}" ] || continue
        if [ "${shown}" = false ]; then
            echo "Your ${what} were kept in:"
            shown=true
        fi
        echo "  ${dir}"
    done
    [ "${shown}" = true ] && echo "Delete what you no longer need to free the space, or reinstall to use it again."
    return 0
}

# bua_ask_data <title> <what> <path>...
# For the user's own data (saves, settings, logins): asks once whether to
# delete the paths that exist. No keeps them and prints where they are.
bua_ask_data() {
    local title="$1" what="$2" path list="" found=()
    shift 2
    for path in "$@"; do
        [ -n "${path}" ] && [ -e "${path}" ] || continue
        found+=("${path}")
        list="${list}\n${path}"
    done
    [ "${#found[@]}" -gt 0 ] || return 0
    if bua_ask "${title}" "Also delete your ${what}?\n${list}"; then
        rm -rf "${found[@]}"
    else
        bua_kept "${what}" "${found[@]}"
    fi
    return 0
}

# bua_remove_program_files <add-on folder> [name to keep]...
# For an add-on that uses its own folder as its home folder: removes the
# program files and caches, and leaves the user's data, which is everything
# hidden (.config, .mozilla...) and the usual personal folders. Ask about
# what is left with bua_ask_data.
bua_remove_program_files() {
    local dir="$1" item name keep
    shift
    [ -n "${dir}" ] && [ -d "${dir}" ] || return 0
    for item in "${dir}"/*; do
        [ -e "${item}" ] || [ -L "${item}" ] || continue
        name="${item##*/}"
        for keep in Desktop Documents Downloads Music Pictures Videos "$@"; do
            [ "${name}" = "${keep}" ] && continue 2
        done
        rm -rf "${item}"
    done
    rm -rf "${dir}/.cache"
    bua_remove_empty_dirs "${dir}"
}
