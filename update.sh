#!/bin/bash
BOT_DIR=/home/emperror/Documents/DiscordBot
BOT_USER=emperror
PIP="$BOT_DIR/venv/bin/pip"
LOG=/var/log/botupdate.log

exec >> "$LOG" 2>&1
echo "=== $(date) ==="
export DEBIAN_FRONTEND=noninteractive

# Mentés a visszaállításhoz, ha egy frissítés elrontana valamit
"$PIP" freeze > "$BOT_DIR/requirements.backup.txt"

# 1. yt-dlp minden nap
OLD=$("$PIP" show yt-dlp | grep '^Version')
runuser -u "$BOT_USER" -- "$PIP" install -U "yt-dlp[default]"
NEW=$("$PIP" show yt-dlp | grep '^Version')

# 2. Vasárnap: teljes frissítés + újraindítás
if [ "$(date +%u)" = "7" ]; then
  apt-get update
  apt-get -y -o Dpkg::Options::="--force-confold" upgrade
  apt-get -y autoremove
  runuser -u "$BOT_USER" -- "$PIP" install -U "discord.py[voice]" python-dotenv spotipy
  echo "Heti frissítés kész, a Pi újraindul."
  reboot
  exit 0
fi

# 3. Hétköznap csak akkor indítjuk újra a botot, ha a yt-dlp tényleg frissült
if [ "$OLD" != "$NEW" ]; then
  echo "yt-dlp frissült ($OLD -> $NEW), a bot újraindul."
  systemctl restart discordbot
fi
