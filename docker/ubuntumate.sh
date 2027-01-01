#!/bin/bash

# Set the application name
APPNAME="Ubuntu MATE"

# Base directory for Ubuntu MATE data
data_dir="/userdata/system/add-ons/${APPNAME,,}"

# Function to check if a port is in use
is_port_in_use() {
    lsof -i:$1 &> /dev/null
}

# Function to find the next available port starting from 3001 (HTTPS)
find_available_port() {
    local start_port=3001
    local port=$start_port

    # Get a list of all host ports used by Docker (running or not)
    local used_ports=$(docker ps -a --format '{{.Ports}}' | grep -oP '\d+(?=->)' | sort -u)

    while :; do
        if ! echo "$used_ports" | grep -q "^$port$" && ! lsof -i:"$port" &> /dev/null; then
            echo "$port"
            return
        fi
        port=$((port + 1))
    done
}

# Dynamically get the next free port
HOST_PORT=$(find_available_port)

# Check for Docker and install if missing
if ! command -v docker &> /dev/null || ! docker info &> /dev/null; then
    dialog --title "Docker Required" --infobox "Docker is not installed or the service is not running. Installing Docker..." 10 50
    curl -fsSL https://github.com/batocera-unofficial-addons/batocera-unofficial-addons/raw/refs/heads/main/docker/docker.sh | bash

    if ! command -v docker &> /dev/null || ! docker info &> /dev/null; then
        dialog --title "Docker Error" --msgbox "Docker installation failed or the service did not start. Please install Docker manually." 10 50
        clear
        exit 1
    fi
fi

# Create Ubuntu MATE data and home directories
mkdir -p "$data_dir"
mkdir -p "$data_dir/home"

# Start Ubuntu MATE Docker container
dialog --title "Starting ${APPNAME}" --infobox "Launching ${APPNAME} (Webtop - MATE) using Docker..." 10 50
if docker container inspect ubuntu-mate &> /dev/null; then
    # Already installed. Programs and apps added to it live in the container,
    # so it is started again, never replaced.
    docker start ubuntu-mate
    HOST_PORT=$(docker port ubuntu-mate 3001/tcp | head -n1 | sed 's/.*://')
    NOTE="\n\n${APPNAME} was already installed, so its container was kept. For a newer version, uninstall ${APPNAME} and install it again."
else
    docker run -d \
      --name=ubuntu-mate \
      -e PUID=$(id -u) \
      -e PGID=$(id -g) \
      -e TZ=$(cat /etc/timezone) \
      -e SUBFOLDER=/ \
      -p ${HOST_PORT}:3001 \
      -v "$data_dir:/config" \
      -v "$data_dir/home:/home/ubuntu" \
      --shm-size="2gb" \
      --restart unless-stopped \
      lscr.io/linuxserver/webtop:ubuntu-mate
fi

# Final message
if [ -n "$(docker ps -q -f name=^ubuntu-mate$)" ]; then
    MSG="${APPNAME} container has been started successfully.\n\nAccess it via: https://<your-ip>:${HOST_PORT}\n\nHTTPS is required (plain HTTP no longer works).\nYour browser will warn about a self-signed certificate - accept it to continue.${NOTE}"
else
    MSG="Failed to start ${APPNAME}. Please check Docker logs for troubleshooting."
fi

dialog --title "${APPNAME} Setup" --msgbox "$MSG" 20 70
clear
