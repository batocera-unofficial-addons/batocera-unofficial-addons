#!/bin/bash
# Uninstaller for Xenia Manager (BUA / SBUA add-on). Runs Xenia Manager's own uninstaller.
# Removes Xenia Manager, its service and links, and Xenia Netplay if it installed it.
# Kept: your games, saves, Xenia itself, profiles (/userdata/system/configs/xenia-manager),
# save backups (/userdata/saves/xenia-manager) and the drop folder (/userdata/xbox360-content).

echo "========================================="
echo "Uninstalling: Xenia Manager"
echo "========================================="

local_uninstaller="/userdata/system/xenia-manager/uninstall.sh"
if [ -f "$local_uninstaller" ]; then
    bash "$local_uninstaller" --yes
else
    # The program folder is gone already: the repository's uninstaller still
    # removes the service, links and menu entries.
    curl -fsSL --retry 3 --connect-timeout 20 \
        "https://raw.githubusercontent.com/rmach89/xenia-manager-es/main/uninstall.sh" | bash -s -- --yes
fi
status=$?

echo "========================================="
echo "Uninstallation complete: Xenia Manager"
echo "========================================="
exit $status
