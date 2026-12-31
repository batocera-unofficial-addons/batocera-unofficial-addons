#!/usr/bin/env bash

# Define App Info
APPNAME=java
APPHOME=azul.com/downloads
APPPATH=/userdata/system/add-ons/$APPNAME/$APPNAME.AppImage
REPO_URL="https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/main/${APPNAME}"

# Define Launcher Command
COMMAND='mkdir -p /userdata/system/add-ons/'$APPNAME'/home /userdata/system/add-ons/'$APPNAME'/config /userdata/system/add-ons/'$APPNAME'/roms 2>/dev/null; \
HOME=/userdata/system/add-ons/'$APPNAME'/home XDG_CONFIG_HOME=/userdata/system/add-ons/'$APPNAME'/config QT_SCALE_FACTOR="1" GDK_SCALE="1" XDG_DATA_HOME=/userdata/system/add-ons/'$APPNAME'/home DISPLAY=:0.0 /userdata/system/add-ons/'$APPNAME'/'$APPNAME'.AppImage --no-sandbox'

# Prepare Paths and Files
mkdir -p /userdata/system/add-ons/$APPNAME/extra
echo "$COMMAND" > /userdata/system/add-ons/$APPNAME/extra/command

# Download Necessary Files
curl -s -Lo /userdata/system/add-ons/$APPNAME/extra/icon.png \
    "${REPO_URL}/extra/icon.png" || { dialog --title "Java" --msgbox "Download failed! Exiting..." 8 60; exit 1; }

# Check System Compatibility
# x86_64 gets the BUA-hosted Java (Azul Zulu JDK 19, split into parts);
# aarch64 gets the same Zulu JDK 19 for ARM straight from Azul.
JAVA_AARCH64_URL="https://cdn.azul.com/zulu/bin/zulu19.32.13-ca-jdk19.0.2-linux_aarch64.tar.gz"
arch=$(uname -m)
if [ "$arch" != "x86_64" ] && [ "$arch" != "aarch64" ]; then
    dialog --title "Java" --msgbox "ERROR: SYSTEM NOT SUPPORTED (${arch}). You need Batocera x86_64 or aarch64." 8 60
    exit 1
fi

# Download Java Runtime
mkdir -p /userdata/system/add-ons/$APPNAME/extra/downloads
cd /userdata/system/add-ons/$APPNAME/extra/downloads

if [ "$arch" == "x86_64" ]; then
    for part in java.tar.bz2.partaa java.tar.bz2.partab; do
        curl -f --progress-bar --remote-name --location \
            "${REPO_URL}/extra/${part}" || { dialog --title "Java" --msgbox "Download failed! Exiting..." 8 60; exit 1; }
    done

    # Merge Java Files
    cat java.tar.bz2.parta* > java.tar.gz
else
    curl -f --progress-bar --location -o java-aarch64.tar.gz \
        "$JAVA_AARCH64_URL" || { rm -f java-aarch64.tar.gz; dialog --title "Java" --msgbox "Download failed! Exiting..." 8 60; exit 1; }
fi

mkdir -p /userdata/system/add-ons/java

# Older versions of this script extracted Java one level too deep, into java/java.
# Move an existing install up to where PATH and JAVA_HOME point.
if [ -d "/userdata/system/add-ons/${APPNAME}/java/bin" ]; then
    echo "Moving existing Java out of /userdata/system/add-ons/${APPNAME}/java..."
    for item in "/userdata/system/add-ons/${APPNAME}/java/"*; do
        [ -e "${item}" ] || continue
        rm -rf "/userdata/system/add-ons/${APPNAME}/${item##*/}"
        mv "${item}" "/userdata/system/add-ons/${APPNAME}/"
    done
    rmdir "/userdata/system/add-ons/${APPNAME}/java"
fi

# Extract Java Files (bin, lib, ... straight into /userdata/system/add-ons/java)
if [ "$arch" == "x86_64" ]; then
    tar -xjf java.tar.gz --strip-components=2 -C /userdata/system/add-ons/java || { rm -f java.tar.gz java.tar.bz2.partaa java.tar.bz2.partab; dialog --title "Java" --msgbox "Extracting Java failed! Exiting..." 8 60; exit 1; }
    rm -f java.tar.gz java.tar.bz2.partaa java.tar.bz2.partab
else
    tar -xzf java-aarch64.tar.gz --strip-components=1 -C /userdata/system/add-ons/java || { dialog --title "Java" --msgbox "Extracting Java failed! Exiting..." 8 60; exit 1; }
    rm -f java-aarch64.tar.gz
fi

# Update Profile and Bashrc
for file in /userdata/system/.profile /userdata/system/.bashrc; do
    if [[ -f "$file" ]]; then
        grep -qxF 'export PATH=/userdata/system/add-ons/java/bin:$PATH && export JAVA_HOME=/userdata/system/add-ons/java' "$file" || \
        echo 'export PATH=/userdata/system/add-ons/java/bin:$PATH && export JAVA_HOME=/userdata/system/add-ons/java' >> "$file"
    else
        echo 'export PATH=/userdata/system/add-ons/java/bin:$PATH && export JAVA_HOME=/userdata/system/add-ons/java' >> "$file"
    fi
done

# Create Launcher Script
LAUNCHER=/userdata/system/add-ons/$APPNAME/Launcher
cat <<EOF > $LAUNCHER
#!/bin/bash
export PATH=/userdata/system/add-ons/java/bin:\$PATH
export JAVA_HOME=/userdata/system/add-ons/java

if command -v java &> /dev/null; then
    java --version
else
    echo "Java not found! Installation might have failed."
fi
EOF
chmod +x $LAUNCHER

# Create Application Shortcut
DESKTOP_ENTRY=/userdata/system/add-ons/$APPNAME/extra/$APPNAME.desktop
cat <<EOF > $DESKTOP_ENTRY
[Desktop Entry]
Version=1.0
Icon=/userdata/system/add-ons/$APPNAME/extra/icon.png
Exec=/userdata/system/add-ons/$APPNAME/Launcher
Terminal=false
Type=Application
Categories=Game;batocera.linux;
Name=$APPNAME
EOF
chmod +x $DESKTOP_ENTRY
cp $DESKTOP_ENTRY /usr/share/applications/ 2>/dev/null

# Puts the shortcut back at boot: /usr is reset at every start
cat <<EOF > /userdata/system/add-ons/$APPNAME/extra/startup
#!/bin/bash
[ -f /usr/share/applications/$APPNAME.desktop ] || cp $DESKTOP_ENTRY /usr/share/applications/
EOF
chmod +x /userdata/system/add-ons/$APPNAME/extra/startup

# Auto-run on Boot
CUSTOM_SH=/userdata/system/custom.sh
if ! grep -q "/userdata/system/add-ons/$APPNAME/extra/startup" "$CUSTOM_SH"; then
    echo -e "\n/userdata/system/add-ons/$APPNAME/extra/startup" >> "$CUSTOM_SH"
fi
chmod +x "$CUSTOM_SH"

# Final Output
echo "$APPNAME installation complete."
