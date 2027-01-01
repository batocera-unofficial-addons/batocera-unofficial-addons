#!/bin/bash
export $(cat /proc/1/environ | tr '\0' '\n')

echo "Installing Tailscale..."
mkdir -p /userdata/temp
cd /userdata/temp || exit 1

ARCH=$(uname -m)

# Map uname -m → JSON arch key
case "$ARCH" in
  x86_64)
    TS_ARCH_KEY="amd64"
    ;;
  armv7l|armv6l)
    TS_ARCH_KEY="arm"
    ;;
  aarch64)
    TS_ARCH_KEY="arm64"
    ;;
  *)
    dialog --title "Tailscale" --msgbox "Unsupported architecture: $ARCH" 8 60
    exit 1
    ;;
esac

echo "Detected architecture: $ARCH ($TS_ARCH_KEY)"

META_URL="https://pkgs.tailscale.com/stable/?mode=json"
echo "Fetching metadata from $META_URL ..."

JSON=$(wget -qO- "$META_URL") || {
  dialog --title "Tailscale" --msgbox "Failed to download version metadata." 8 60
  exit 1
}

# Extract the tarball filename
FILE=$(printf '%s\n' "$JSON" \
  | grep -o "\"$TS_ARCH_KEY\" *: *\"tailscale_[^\"]*\.tgz\"" \
  | sed 's/.*": "\(.*\)".*/\1/')

if [ -z "$FILE" ]; then
  dialog --title "Tailscale" --msgbox "Could not parse Tailscale tarball for arch '$TS_ARCH_KEY'" 8 60
  exit 1
fi

echo "Latest version tarball: $FILE"
echo "Downloading..."
wget -q "https://pkgs.tailscale.com/stable/${FILE}" || {
  dialog --title "Tailscale" --msgbox "Failed to download Tailscale tarball." 8 60
  exit 1
}

echo "Extracting..."
tar -xf "$FILE"
DIR="${FILE%.tgz}"
cd "$DIR" || exit 1

mkdir -p /userdata/system/add-ons/tailscale
# On an update: stop the running version before replacing it
pkill -f "^/userdata/system/add-ons/tailscale/tailscaled"
sleep 1
rm -rf /userdata/system/add-ons/tailscale/systemd

mv systemd /userdata/system/add-ons/tailscale/systemd
mv tailscale /userdata/system/add-ons/tailscale/tailscale
mv tailscaled /userdata/system/add-ons/tailscale/tailscaled

# Cleanup temporary files
cd /userdata || exit 1
rm -rf /userdata/temp

# Configure Tailscale as a service
echo "Configuring Tailscale service..."
mkdir -p /userdata/system/services
cat << 'EOF' > /userdata/system/services/tailscale
#!/bin/bash

TS_DIR="/userdata/system/add-ons/tailscale"

case "$1" in
  start) ;;
  stop) pkill -f "^$TS_DIR/tailscaled"; exit 0 ;;
  status) pgrep -f "^$TS_DIR/tailscaled" >/dev/null && echo "started" || echo "stopped"; exit 0 ;;
  *) exit 0 ;;
esac

if pgrep -f "^$TS_DIR/tailscaled" >/dev/null; then
  exit 0
fi

# Ensure /dev/net/tun exists
if [ ! -d /dev/net ]; then
  mkdir -p /dev/net
  mknod /dev/net/tun c 10 200
  chmod 600 /dev/net/tun
fi

# Configure IP forwarding
sysctl_config="/etc/sysctl.conf"
temp_sysctl_config="/tmp/sysctl.conf"

# Backup existing sysctl.conf (if needed)
if [ -f "$sysctl_config" ]; then
  cp "$sysctl_config" "${sysctl_config}.bak"
fi

# Apply new configurations
cat <<EOL > "$temp_sysctl_config"
net.ipv4.ip_forward = 1
net.ipv6.conf.all.forwarding = 1
EOL

mv "$temp_sysctl_config" "$sysctl_config"
sysctl -p "$sysctl_config"

# Start Tailscale daemon
"$TS_DIR/tailscaled" -state "$TS_DIR/state" > "$TS_DIR/tailscaled.log" 2>&1 &

# tailscaled reconnects by itself with the settings it saved, so "up" is only
# for the first login. Change settings (subnet routes, exit node...) with
# "tailscale set"; they are kept.
for _ in $(seq 30); do
  state=$("$TS_DIR/tailscale" status --json 2>/dev/null | grep -o '"BackendState": *"[^"]*"' | cut -d'"' -f4)
  case "$state" in
    NeedsLogin) "$TS_DIR/tailscale" up; break ;;
    Running|Stopped|NeedsMachineAuth) break ;;
  esac
  sleep 1
done
EOF

chmod +x /userdata/system/services/tailscale

# Enable and start the Tailscale service
batocera-services enable tailscale
batocera-services start tailscale
