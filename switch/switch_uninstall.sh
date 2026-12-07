#!/bin/bash
# Uninstaller for Switch, installed by switch.sh with foclabroc's Switch pack
# (github.com/foclabroc/New-batocera-switch, installed by newswitch.sh).
# The pack has no uninstaller of its own; this removes what newswitch.sh
# installs and what its "remove previous installations" step cleans up:
#   - the emulators and launch scripts (/userdata/system/switch)
#   - the switch system in EmulationStation (es_systems/es_features), its
#     evmapy keys and the batocera.conf settings newswitch.sh adds (your
#     own switch settings, such as a game's emulator, stay)
#   - the pack's entries in the switch and Ports lists (the *_config
#     launchers, the Home menu and the AppImages updater) with their images
#     and gamelist entries
#   - the emulators' desktop entries and caches
#   - the pack's block in custom_service / custom.sh and its labwc window
#     rules, and the /usr/bin/xmlstarlet link it points at its own copy
#
# Kept unless you say Yes when asked (--ignore-warning answers Yes): your
# saves, mods, keys, firmware and the emulators' settings. Your Switch games,
# updates and DLC in /userdata/roms are never deleted.
#
# custom_service is Batocera's own boot script (it replaces custom.sh on
# 43+), and BUA's custom_service_handler moves it back to custom.sh at boot,
# so the pack's block can be in either file. Only the block between the
# pack's markers is removed; the rest of both files is left as it is.
# Other Switch-like add-ons (switch2: Eglantine) are not touched.

BUA_RAW="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main"
helpers="$(curl -fsSL "${BUA_RAW}/app/bua_uninstall_helpers.sh")" \
    || { echo "Could not download BUA's uninstall helpers; nothing was removed."; exit 1; }
eval "${helpers}"

SWITCH_DIR="/userdata/system/switch"
ROMS="/userdata/roms/switch"
CUSTOM_SERVICE="/userdata/system/services/custom_service"
BATOCERA_CONF="/userdata/system/batocera.conf"
RC_XML="/userdata/system/.config/labwc/rc.xml"
MARK_START="# >>> FOCLABROC LABWC WINDOW RULES >>>"
MARK_END="# <<< FOCLABROC LABWC WINDOW RULES <<<"
EMULATORS="yuzu yuzu-early-access citron eden Ryujinx sudachi suyu"

# Removes the pack's marked block from a boot script, leaving every other
# line. Does nothing unless both markers are there, so a damaged block never
# takes the rest of the file with it.
remove_switch_block() {
    local file="$1"
    [ -f "${file}" ] || return 0
    grep -qxF "${MARK_START}" "${file}" || return 0
    if ! grep -qxF "${MARK_END}" "${file}"; then
        echo "The Switch block in ${file} has no end marker; left it for you to remove."
        return 0
    fi
    awk -v start="${MARK_START}" -v end="${MARK_END}" \
        '$0 == start { skip = 1; next } $0 == end { skip = 0; next } !skip' \
        "${file}" > "${file}.tmp" && cat "${file}.tmp" > "${file}"
    rm -f "${file}.tmp"
}

main() {
    bua_uninstall_args "$@"
    echo "Uninstalling Switch..."

    bua_stop "${SWITCH_DIR}/"

    # The pack points /usr/bin/xmlstarlet at its own copy in SWITCH_DIR.
    # Point it back at BUA's copy first, so the list edits below don't
    # depend on the pack's.
    case "$(readlink /usr/bin/xmlstarlet 2>/dev/null)" in
        "${SWITCH_DIR}"/*)
            [ -x /userdata/system/add-ons/.dep/xmlstarlet ] \
                && ln -sf /userdata/system/add-ons/.dep/xmlstarlet /usr/bin/xmlstarlet
            ;;
    esac

    local launcher
    for launcher in ryujinx_config.xci_config citron_config.xci_config eden_config.xci_config \
        eden_qlaunch.xci_config _Switch-Home-menu.xci; do
        bua_remove_game "${ROMS}/${launcher}"
    done
    rm -f "${ROMS}/_info.txt"
    rm -f "${ROMS}/images/"{_Switch-Home-menu,citron_config,ryujinx_config,yuzu_config}{,_logo,_screen,-box,-logo,-screen}.png
    for launcher in "Switch AppImages Updater.sh" "Switch Updater.sh" "Switch Updater40.sh" \
        "Sudachi Qlauncher.sh" "Suyu Qlauncher.sh" ryujinx_config.sh yuzu_config.sh citron_config.sh \
        updateyuzu.sh updateyuzuEA.sh updateryujinx.sh updateryujinxavalonia.sh \
        batocera-switch-installer.sh batocera-switch-updater.sh; do
        bua_remove_game "${BUA_PORTS_DIR}/${launcher}"
    done
    rm -f "${BUA_PORTS_DIR}/_delete_me.txt" "${BUA_PORTS_DIR}/images/"updater_app{,_logo,_screen}.png \
        "${BUA_PORTS_DIR}/images/"{citron,ryujinx,yuzu}_config{,_logo,_screen}.png
    rm -f /userdata/roms/switch_update/dlc/_info.txt /userdata/roms/switch_update/update/_info.txt

    # The window rules the pack's block adds to labwc (only those exact
    # rules: same identifier and serverDecoration="yes")
    if [ -f "${RC_XML}" ] && grep -qE 'identifier="(eden|Ryujinx|\*citron\*)"' "${RC_XML}"; then
        xmlstarlet ed -d '//windowRule[@serverDecoration="yes" and (@identifier="eden" or @identifier="Ryujinx" or @identifier="*citron*") and not(*)]' \
            "${RC_XML}" > "${RC_XML}.tmp" && cat "${RC_XML}.tmp" > "${RC_XML}"
        rm -f "${RC_XML}.tmp"
        pgrep -x labwc >/dev/null && labwc --reconfigure >/dev/null 2>&1
    fi

    # Boot scripts: the pack's block in either file, and the old startup line
    remove_switch_block "${CUSTOM_SERVICE}"
    remove_switch_block "${BUA_CUSTOM_SH}"
    bua_remove_boot_line "${SWITCH_DIR}/extra/batocera-switch-startup"
    # A custom_service with nothing left in it would replace custom.sh with
    # an empty file at the next boot (BUA's custom_service_handler)
    if [ -f "${CUSTOM_SERVICE}" ] && ! grep -qvE '^(#!.*|[[:space:]]*)$' "${CUSTOM_SERVICE}"; then
        rm -f "${CUSTOM_SERVICE}"
    fi
    bua_remove_service foclaswitch

    # Only the settings newswitch.sh adds: your own switch settings (such as
    # a game's emulator or renderer) stay, and so do other systems' (switch2
    # is Eglantine's)
    [ -f "${BATOCERA_CONF}" ] && sed -i -E \
        -e '/^switch\.bezel=none$/d' \
        -e '/^switch\["(ryujinx_config|citron_config|eden_config|eden_qlaunch)\.xci_config"\]\.(core|emulator)=/d' \
        "${BATOCERA_CONF}"
    rm -f /userdata/system/configs/emulationstation/es_systems_switch.cfg \
        /userdata/system/configs/emulationstation/es_features_switch.cfg \
        /userdata/system/configs/evmapy/switch.keys

    local emu
    for emu in yuzu ryujinx eden citron suyu sudachi; do
        rm -f /usr/share/applications/*"${emu}"*.desktop /userdata/system/.local/share/applications/*"${emu}"*.desktop
    done
    for emu in ${EMULATORS}; do
        rm -rf "/userdata/system/.cache/${emu}"
    done

    # Still the pack's xmlstarlet (no BUA copy to point at): the link would
    # point at nothing once SWITCH_DIR is gone
    case "$(readlink /usr/bin/xmlstarlet 2>/dev/null)" in
        "${SWITCH_DIR}"/*) rm -f /usr/bin/xmlstarlet ;;
    esac
    rm -rf "${SWITCH_DIR:?}"

    # Your data: saves, mods, keys, firmware and emulator settings
    local data=() dir
    for dir in /userdata/bios/switch /userdata/saves/switch \
        /userdata/saves/{yuzu,citron,Ryujinx,eden} \
        /userdata/system/configs/{yuzu,citron,Ryujinx,sudachi,suyu,eden} \
        /userdata/system/.config/{Ryujinx,yuzu,yuzu-early-access,citron,eden} \
        /userdata/system/.local/share/{eden,yuzu,yuzu-early-access}; do
        [ -e "${dir}" ] && data+=("${dir}")
    done
    if [ "${#data[@]}" -gt 0 ] && bua_ask "Switch" \
        "Also delete your Switch saves, mods, keys, firmware and emulator settings?\n\n$(printf '%s\n' "${data[@]}")\n\nYour games are kept either way."; then
        rm -rf "${data[@]}"
    fi
    bua_remove_empty_dirs "${ROMS}/images" "${ROMS}" \
        /userdata/roms/switch_update/dlc /userdata/roms/switch_update/update /userdata/roms/switch_update

    bua_reload_games
    echo "Switch uninstalled. Restart EmulationStation to remove the Switch system from it."
    bua_kept "Switch saves, keys, firmware and settings" "${data[@]}"
}

main "$@"
