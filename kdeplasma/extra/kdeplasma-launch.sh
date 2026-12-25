#!/bin/bash
# Starts the KDE Plasma Desktop add-on (F1 in EmulationStation, or Ports).
# Plasma runs from its Arch Linux container inside Batocera's labwc: KWin
# runs nested as a full-screen window, and logging out of Plasma (or
# Hotkey+Start from Ports) returns to EmulationStation.
root=/userdata/system/add-ons/kdeplasma/rootfs
log=/userdata/system/logs/kdeplasma.log
exec > "$log" 2>&1
echo "== $(date) Plasma start"

if [ ! -x "$root/usr/bin/startplasma-wayland" ]; then
    echo "Plasma is not installed in $root. Reinstall KDE Plasma Desktop from BUA."
    exit 1
fi
if ! pgrep -x labwc >/dev/null || [ ! -S /run/wayland-0 ]; then
    echo "KDE Plasma Desktop needs Batocera's Wayland desktop (labwc)."
    exit 1
fi

# Already running (F1 pressed twice): do nothing
if pgrep -f '^/usr/bin/startplasma-waylan[d]' >/dev/null; then
    echo "Plasma is already running."
    exit 0
fi

# Full screen: KWin's window is titled "KDE Wayland Compositor ...".
# Batocera rewrites labwc's rc.xml at every boot, so add the rule each time.
labwc_rc="/userdata/system/.config/labwc/rc.xml"
if [ -f "$labwc_rc" ] && ! grep -q 'title="KDE Wayland Compositor\*"' "$labwc_rc"; then
    xmlstarlet ed -L \
        -s "/labwc_config/windowRules" -t elem -n "windowRule" -v "" \
        -s "/labwc_config/windowRules/windowRule[last()]" -t attr -n "title" -v "KDE Wayland Compositor*" \
        -s "/labwc_config/windowRules/windowRule[last()]" -t attr -n "serverDecoration" -v "no" \
        -s "/labwc_config/windowRules/windowRule[last()]" -t elem -n "action" -v "" \
        -s "/labwc_config/windowRules/windowRule[last()]/action" -t attr -n "name" -v "ToggleFullscreen" \
        "$labwc_rc" \
        && LABWC_PID=$(pgrep -o -x labwc) labwc --reconfigure
fi

install_dir=/userdata/system/add-ons/kdeplasma
nsfile=/run/kdeplasma.mntns
# Runs a command inside the container: its own mounts (a few devices,
# read-only /sys, Plasma's sockets from Batocera's /run as /host-run,
# /userdata ID-mapped, Batocera's Flatpak apps) and pivot_root, see
# kdeplasma-enter.py. Never chroot into the container directly: without its
# /dev mounted, writes to /dev/null would create a plain file there.
enter() { python3 "$install_dir/kdeplasma-enter.py" "$root" "$nsfile" "$@"; }

# Plasma's home belongs to the plasma user, so this script (root) changes
# things in it as that user: a link placed there by a program in Plasma
# then cannot redirect a write into Batocera's own files. Runs a command
# in that home folder (use relative paths: the user cannot reach it
# through the add-on's folder, which only root may open).
home="$root/home/plasma"
as_plasma() {
    python3 -c 'import os, sys; os.chdir(sys.argv[1]); os.setgroups([]); os.setgid(1000); os.setuid(1000); os.execvp(sys.argv[2], sys.argv[2:])' "$home" "$@"
}

# No root inside the container: older versions gave the plasma user
# password-free sudo. Installing and updating Plasma runs as root from
# Batocera's side (kdeplasma-build.sh), not from inside.
rm -f "$root/etc/sudoers.d/wheel"
if grep -qE '^wheel:[^:]*:[^:]*:(.*,)?plasma(,|$)' "$root/etc/group"; then
    enter /usr/bin/gpasswd -d plasma wheel >/dev/null
fi

cp -L /etc/resolv.conf "$root/etc/resolv.conf"
# Batocera's time zone, so the clock matches
zone=$(readlink /etc/localtime | sed 's|.*/zoneinfo/||')
if [ -n "$zone" ] && [ -f "$root/usr/share/zoneinfo/$zone" ]; then
    ln -sfn "/usr/share/zoneinfo/$zone" "$root/etc/localtime"
    echo "$zone" > "$root/etc/timezone"
fi

# Plasma runs as the "plasma" user (uid 1000); let it use labwc and PipeWire
chmod 0777 /run/wayland-0 /run/pipewire-0 2>/dev/null
[ -S /run/pulse/native ] && { chmod 0711 /run/pulse; chmod 0777 /run/pulse/native; }

# Its own runtime folder (KWin makes its own Wayland socket here)
rundir="$root/run/user/1000"
mkdir -p "$rundir"
chmod 0755 "$root/run/user"
chown 1000:1000 "$rundir"
chmod 0700 "$rundir"

# Not started by systemd here, so Plasma has to start its services itself
as_plasma sh -c 'mkdir -p .config; grep -q systemdBoot .config/startkderc 2>/dev/null || printf "[General]\nsystemdBoot=false\n" > .config/startkderc'

# The on-screen keyboard (plasma-keyboard) for handhelds like the Legion Go
# and Steam Deck: selected once, so it opens when a text box is tapped on a
# touchscreen (Plasma's default) and from its taskbar icon. Picking another
# one, or None, in System Settings > Keyboard > Virtual Keyboard is kept.
# (Firefox-based Flatpaks run through X11, see below: there it opens from
# the taskbar icon only.)
if [ -f "$root/usr/share/applications/org.kde.plasma.keyboard.desktop" ]; then
    as_plasma python3 -c '
import os
f = ".config/kwinrc"
os.makedirs(".config", exist_ok=True)
text = open(f).read() if os.path.exists(f) else ""
lines = text.splitlines()
if not any(l.startswith("InputMethod=") for l in lines):
    entry = "InputMethod=/usr/share/applications/org.kde.plasma.keyboard.desktop"
    if "[Wayland]" in lines:
        lines.insert(lines.index("[Wayland]") + 1, entry)
    else:
        lines += (["", "[Wayland]"] if lines else ["[Wayland]"]) + [entry]
    open(f, "w").write("\n".join(lines) + "\n")
'
fi

# No lock screen and no screen dimming or switching off: this is a TV box,
# and Batocera handles the screen. The plasma user has no password, so if
# the screen does lock, Enter (empty password) unlocks it; the lock screen
# checks it through PAM's "kde" service, which Arch does not include.
kcfg() { enter /usr/bin/runuser -u plasma -- /usr/bin/env -i HOME=/home/plasma PATH=/usr/bin kwriteconfig6 "$@"; }
kcfg --file kscreenlockerrc --group Daemon --key Autolock false
kcfg --file kscreenlockerrc --group Daemon --key LockOnResume false
kcfg --file powerdevilrc --group AC --group Display --key DimDisplayWhenIdle false
kcfg --file powerdevilrc --group AC --group Display --key TurnOffDisplayWhenIdle false
kcfg --file powerdevilrc --group AC --group SuspendAndShutdown --key AutoSuspendAction 0
# No file indexer (Baloo): little to search on a TV box, and it costs CPU
# and disk while it scans
kcfg --file baloofilerc --group "Basic Settings" --key "Indexing-Enabled" false
# ...and don't let the search's file plugin wake it up
kcfg --file krunnerrc --group Plugins --key baloosearchEnabled false
as_plasma rm -rf .local/share/baloo
# Package downloads left by installing or updating something by hand
rm -rf "$root/var/cache/pacman/pkg/"*

# Plasma in Batocera's language (set in EmulationStation). Its translations
# come with the install; after changing Batocera's language, reinstall KDE
# Plasma Desktop from BUA to get the new ones.
lang=$(batocera-settings-get system.language 2>/dev/null || true)
[ -n "$lang" ] || lang=en_US
if grep -q "^${lang}.UTF-8 UTF-8" "$root/etc/locale.gen" 2>/dev/null; then
    plasma_lang="${lang}.UTF-8"
else
    plasma_lang="C.UTF-8"
    echo "Batocera's language $lang is not set up in Plasma yet; reinstall KDE Plasma Desktop to add it."
fi
# Plasma takes its language from its own regional settings over LANG, so
# keep those in step with Batocera
kcfg --file plasma-localerc --group Formats --key LANG "$plasma_lang"
kcfg --file plasma-localerc --group Translations --key LANGUAGE "${lang}:${lang%%_*}:en"
[ -f "$root/etc/pam.d/kde" ] || printf '#%%PAM-1.0\nauth     include system-login\naccount  include system-login\npassword include system-login\nsession  include system-login\n' > "$root/etc/pam.d/kde"
grep -q '^plasma::' "$root/etc/shadow" || enter /usr/bin/passwd -d plasma >/dev/null

# Discover: only Flathub and the KDE Store. Its PackageKit (Arch packages)
# and firmware backends need a system D-Bus this setup doesn't have and only
# show connection errors; Plasma itself is updated by reinstalling from BUA.
if [ -f "$root/usr/share/applications/org.kde.discover.desktop" ]; then
    sed 's|^Exec=plasma-discover|Exec=plasma-discover --backends flatpak-backend,kns-backend|' \
        "$root/usr/share/applications/org.kde.discover.desktop" \
        | as_plasma sh -c 'mkdir -p .local/share/applications && cat > .local/share/applications/org.kde.discover.desktop'
fi
# Flatpak apps are Batocera's (Steam and the rest, in
# /userdata/saves/flatpak): Plasma uses Batocera's Flatpak store and app
# data (see kdeplasma-enter.py), so Discover installs where Batocera does
# and EmulationStation lists those apps. The folders it needs:
mkdir -p /userdata/saves/flatpak/binaries/overrides /userdata/saves/flatpak/data/.var/app \
    /userdata/saves/flatpak/data/.cache/.flatpak-helper/monitor
as_plasma mkdir -p .local/share/flatpak .local/share/flatpak-plasma-overrides .var
# Firefox-based Flatpaks (Firefox, Zen, LibreWolf...) draw only black on
# Wayland inside this nested KWin; through X11 (KWin's Xwayland) they work.
# MOZ_ENABLE_WAYLAND only affects Mozilla apps; the rest keep Wayland. Saved
# in Plasma's own overrides, so the apps run from EmulationStation as before.
[ -x "$root/usr/bin/flatpak" ] && enter /usr/bin/runuser -u plasma -- /usr/bin/env -i HOME=/home/plasma PATH=/usr/bin \
    flatpak --user override --socket=x11 --env=MOZ_ENABLE_WAYLAND=0 2>/dev/null

# Batocera's folders in Dolphin's Places, and Dolphin starting in /userdata
# (both write there as the plasma user)
python3 "$install_dir/kdeplasma-places.py" "$home" || true
# F1 > Applications as a "Batocera" folder in Plasma's app menu
python3 "$install_dir/kdeplasma-apps.py" menu "$home" || true

# Batocera's side while Plasma runs (fileactions/fileactions.py, as root):
# answers Plasma's requests through one pipe, so F1's apps from the
# Batocera menu, Dolphin's Batocera actions, the network and Bluetooth tray
# icons and Batocera Settings work. Its files in Plasma (Dolphin entries,
# tray icons, the Settings app) are written first, so they are there at login.
fileactions="$install_dir/fileactions/fileactions.py"
pkill -f 'fileactions.py serv[e]' 2>/dev/null       # one left by a crashed session
pkill -f 'kdeplasma-apps.py serv[e]' 2>/dev/null    # an older version's
rm -f /run/kdeplasma-apps.fifo
if [ -f "$fileactions" ]; then
    python3 "$fileactions" install >/dev/null || true
    python3 "$fileactions" serve </dev/null >>/userdata/system/logs/kdeplasma-fileactions.log 2>&1 &
    fileactions_pid=$!
fi

# Plasma's display scale: a nested KWin takes it from labwc, so set the
# saved one there (Batocera Settings > Display); put back on exit
python3 "$install_dir/kdeplasma-apps.py" scale apply || true

# Batocera hides the mouse cursor for EmulationStation (labwc's HideCursor);
# show it for the desktop and hide it again afterwards, like F1's file manager
batocera-mouse show

enter /usr/bin/runuser -u plasma -- /usr/bin/env -i \
    HOME=/home/plasma USER=plasma LOGNAME=plasma SHELL=/bin/bash \
    PATH=/usr/local/bin:/usr/bin \
    LANG="$plasma_lang" LANGUAGE="${lang}:${lang%%_*}:en" \
    XDG_RUNTIME_DIR=/run/user/1000 \
    XDG_SESSION_TYPE=wayland \
    XDG_DATA_DIRS=/home/plasma/.local/share/flatpak/exports/share:/var/lib/flatpak/exports/share:/usr/local/share:/usr/share \
    WAYLAND_DISPLAY=/host-run/wayland-0 \
    PIPEWIRE_REMOTE=/host-run/pipewire-0 \
    PULSE_SERVER=unix:/host-run/pulse/native \
    /usr/bin/dbus-run-session /usr/bin/startplasma-wayland
status=$?
[ -n "$fileactions_pid" ] && kill "$fileactions_pid" 2>/dev/null
python3 "$install_dir/kdeplasma-apps.py" scale restore || true
batocera-mouse hide
echo "== $(date) Plasma exited ($status)"

# Close anything still running in the container. Its mounts belong to its
# own namespace and disappear with the last program in it.
ns=$(cat "$nsfile" 2>/dev/null)
if [ -n "$ns" ]; then
    in_container() {
        for pid in $(ls /proc | grep -E '^[0-9]+$'); do
            [ "$(readlink /proc/$pid/ns/mnt 2>/dev/null)" = "$ns" ] && echo "$pid"
        done
    }
    kill $(in_container) 2>/dev/null
    sleep 2
    kill -9 $(in_container) 2>/dev/null
fi
rm -f "$nsfile"
echo "== $(date) cleaned up"

# Flatpak apps installed or removed in Plasma's Discover: EmulationStation's
# Flatpak list follows (Batocera's own update adds new apps; entries of apps
# no longer installed are removed here)
if [ -d /userdata/roms/flatpak ] && command -v batocera-flatpak-update >/dev/null; then
    removed=0
    for entry in /userdata/roms/flatpak/*.flatpak; do
        [ -f "$entry" ] || continue
        app=$(head -n1 "$entry")
        case "$app" in *.*.*) ;; *) continue ;; esac  # only app ids, as Batocera writes them
        if ! flatpak info --system "$app" >/dev/null 2>&1; then
            echo "Flatpak $app is no longer installed: removing it from EmulationStation"
            name=$(basename "$entry" .flatpak)
            rm -f "$entry" "/userdata/roms/flatpak/images/$name.png"
            xmlstarlet ed -L -d "/gameList/game[path='./$name.flatpak']" /userdata/roms/flatpak/gamelist.xml 2>/dev/null
            removed=1
        fi
    done
    batocera-flatpak-update
    [ "$removed" = 1 ] && curl -s http://127.0.0.1:1234/reloadgames >/dev/null
    echo "== $(date) EmulationStation's Flatpak list updated"
fi
