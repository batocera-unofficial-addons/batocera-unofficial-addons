#!/bin/bash
# Removes the previous Switch pack (installed by this add-on's earlier
# versions, in /userdata/system/switch), keeping your data.
#
# Sourced by switch.sh (before installing, so the pack's emulators, launchers
# and boot block don't run next to the add-on's) and by switch_uninstall.sh,
# after they load BUA's uninstall helpers (bua_uninstall_helpers.sh).
#
# Removed: the pack's program folder (/userdata/system/switch), its entries in
# the Switch and Ports lists (the *_config launchers, the Home menu, the
# AppImages updater) with their images and gamelist entries, its block in
# custom_service / custom.sh and its labwc window rules, the /usr/bin/xmlstarlet
# link it points at its own copy, its emulators' desktop entries, the
# batocera.conf lines it adds for those launchers, and the caches of emulators
# the pack used (yuzu, Citron, Sudachi, Suyu).
#
# Kept: keys and firmware (/userdata/bios/switch), saves (/userdata/saves/switch),
# Eden's and Ryujinx's folders (/userdata/system/configs/yuzu, eden, Ryujinx;
# the installer then moves them where the add-on keeps them) and your games,
# updates and DLC.

OLD_SWITCH_DIR="/userdata/system/switch"
# The previous pack's own marker lines, matched as they are
OLD_MARK_START="# >>> FOCLABROC LABWC WINDOW RULES >>>"
OLD_MARK_END="# <<< FOCLABROC LABWC WINDOW RULES <<<"

# True if the pack (or what's left of it) is there
old_switch_pack_present() {
    [ -d "${OLD_SWITCH_DIR}" ] && return 0
    grep -qs "${OLD_SWITCH_DIR}/" /userdata/system/configs/emulationstation/es_systems_switch.cfg && return 0
    grep -qsxF "${OLD_MARK_START}" /userdata/system/services/custom_service /userdata/system/custom.sh && return 0
    grep -qsF "${OLD_SWITCH_DIR}/extra/batocera-switch-startup" /userdata/system/services/custom_service /userdata/system/custom.sh && return 0
    ls /userdata/roms/switch/*_config.xci_config >/dev/null 2>&1 && return 0
    return 1
}

# Removes the pack's marked block from a boot script, leaving every other
# line. Does nothing unless both markers are there, so a damaged block never
# takes the rest of the file with it. Written back in place: custom.sh can be
# a link to custom_service.
_old_pack_remove_block() {
    local file="$1"
    [ -f "${file}" ] || return 0
    grep -qxF "${OLD_MARK_START}" "${file}" || return 0
    if ! grep -qxF "${OLD_MARK_END}" "${file}"; then
        echo "The old Switch pack's block in ${file} has no end marker; left it for you to remove."
        return 0
    fi
    awk -v start="${OLD_MARK_START}" -v end="${OLD_MARK_END}" \
        '$0 == start { skip = 1; next } $0 == end { skip = 0; next } !skip' \
        "${file}" > "${file}.tmp" && cat "${file}.tmp" > "${file}"
    rm -f "${file}.tmp"
}

remove_old_switch_pack() {
    local roms="/userdata/roms/switch" conf="/userdata/system/batocera.conf"
    local rc_xml="/userdata/system/.config/labwc/rc.xml"
    local custom_service="/userdata/system/services/custom_service"
    local launcher emu

    old_switch_pack_present || return 0
    echo "Removing the previous Switch pack, keeping your keys, firmware, saves and settings..."

    bua_stop "${OLD_SWITCH_DIR}/"

    # The pack points /usr/bin/xmlstarlet at its own copy. Point it back at
    # BUA's first, so the list edits below don't depend on the pack's.
    case "$(readlink /usr/bin/xmlstarlet 2>/dev/null)" in
        "${OLD_SWITCH_DIR}"/*)
            if [ -x /userdata/system/add-ons/.dep/xmlstarlet ]; then
                ln -sf /userdata/system/add-ons/.dep/xmlstarlet /usr/bin/xmlstarlet
            else
                # Still usable until the folder goes: copy it out first
                cp -f "$(readlink -f /usr/bin/xmlstarlet)" /tmp/xmlstarlet 2>/dev/null \
                    && ln -sf /tmp/xmlstarlet /usr/bin/xmlstarlet
            fi
            ;;
    esac

    # Its launchers in the Switch and Ports lists
    for launcher in ryujinx_config.xci_config citron_config.xci_config eden_config.xci_config \
        eden_qlaunch.xci_config _Switch-Home-menu.xci; do
        bua_remove_game "${roms}/${launcher}"
    done
    rm -f "${roms}/_info.txt"
    rm -f "${roms}/images/"{_Switch-Home-menu,citron_config,ryujinx_config,yuzu_config,eden_config}{,_logo,_screen,-box,-logo,-screen}.png
    for launcher in "Switch AppImages Updater.sh" "Switch Updater.sh" "Switch Updater40.sh" \
        "Sudachi Qlauncher.sh" "Suyu Qlauncher.sh" ryujinx_config.sh yuzu_config.sh citron_config.sh \
        updateyuzu.sh updateyuzuEA.sh updateryujinx.sh updateryujinxavalonia.sh \
        batocera-switch-installer.sh batocera-switch-updater.sh; do
        bua_remove_game "${BUA_PORTS_DIR}/${launcher}"
    done
    rm -f "${BUA_PORTS_DIR}/_delete_me.txt" "${BUA_PORTS_DIR}/images/"updater_app{,_logo,_screen}.png \
        "${BUA_PORTS_DIR}/images/"{citron,ryujinx,yuzu}_config{,_logo,_screen}.png
    rm -f /userdata/roms/switch_update/dlc/_info.txt /userdata/roms/switch_update/update/_info.txt
    # Its pad keys (Hotkey+Start killing its emulators by name, Start as
    # Enter for its launchers): Batocera's own hotkeys do it now
    grep -qs "citron-emu\|eden-emu\.Appimage\|ryujinx-emu\.AppImage" /userdata/system/configs/evmapy/switch.keys \
        && rm -f /userdata/system/configs/evmapy/switch.keys

    # Its labwc window rules (only those exact rules)
    if [ -f "${rc_xml}" ] && grep -qE 'identifier="(eden|Ryujinx|\*citron\*)"' "${rc_xml}"; then
        xmlstarlet ed -d '//windowRule[@serverDecoration="yes" and (@identifier="eden" or @identifier="Ryujinx" or @identifier="*citron*") and not(*)]' \
            "${rc_xml}" > "${rc_xml}.tmp" && cat "${rc_xml}.tmp" > "${rc_xml}"
        rm -f "${rc_xml}.tmp"
        pgrep -x labwc >/dev/null && labwc --reconfigure >/dev/null 2>&1
    fi

    # Its boot block, in either file, and its old startup line
    _old_pack_remove_block "${custom_service}"
    _old_pack_remove_block "${BUA_CUSTOM_SH}"
    bua_remove_boot_line "${OLD_SWITCH_DIR}/extra/batocera-switch-startup"
    BUA_CUSTOM_SH="${custom_service}" bua_remove_boot_line "${OLD_SWITCH_DIR}/extra/batocera-switch-startup"
    # A custom_service with nothing left in it would replace custom.sh with
    # an empty file at the next boot (BUA's custom_service_handler)
    if [ -f "${custom_service}" ] && ! grep -qvE '^(#!.*|[[:space:]]*)$' "${custom_service}"; then
        rm -f "${custom_service}"
    fi
    bua_remove_service foclaswitch

    # Its settings for its launchers. A game's emulator chosen in ES stays;
    # Eden PGO is what the add-on's Eden is, and
    # Eden Nightly and Citron are now the add-on's.
    if [ -f "${conf}" ]; then
        sed -i -E \
            -e '/^switch\["(ryujinx_config|citron_config|eden_config|eden_qlaunch)\.xci_config"\]\.(core|emulator)=/d' \
            -e 's/^(switch(\["[^"]*"\])?\.(core|emulator))=eden-pgo$/\1=eden-emu/' \
            -e 's/^(switch(\["[^"]*"\])?\.(core|emulator))=eden-nightly$/\1=eden-nightly-emu/' \
            "${conf}"
    fi

    # Its emulators' desktop entries (not the add-on's, switch-*.desktop)
    for emu in yuzu ryujinx eden citron suyu sudachi; do
        find /usr/share/applications /userdata/system/.local/share/applications -maxdepth 1 \
            -iname "*${emu}*.desktop" ! -name 'switch-*.desktop' -delete 2>/dev/null
    done
    for emu in yuzu yuzu-early-access citron sudachi suyu; do
        rm -rf "/userdata/system/.cache/${emu}"
    done

    # Still the pack's xmlstarlet: the link would point at nothing
    case "$(readlink /usr/bin/xmlstarlet 2>/dev/null)" in
        "${OLD_SWITCH_DIR}"/*) rm -f /usr/bin/xmlstarlet ;;
    esac
    rm -rf "${OLD_SWITCH_DIR:?}"
    bua_remove_empty_dirs /userdata/roms/switch_update/dlc /userdata/roms/switch_update/update /userdata/roms/switch_update
    echo "Removed the old Switch pack."
    return 0
}
