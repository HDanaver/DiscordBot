#!/bin/bash
BOT_DIR=/home/emperror/Documents/DiscordBot
BOT_USER=emperror
PIP="$BOT_DIR/venv/bin/pip"
LOG=/var/log/botupdate.log

# Minden pip install betartja a rögzített verziókat (davey)
export PIP_CONSTRAINT="$BOT_DIR/constraints.txt"

exec >> "$LOG" 2>&1
echo "=== $(date) ==="
export DEBIAN_FRONTEND=noninteractive

# Mentés a visszaállításhoz, ha egy frissítés elrontana valamit
"$PIP" freeze > "$BOT_DIR/requirements.backup.txt"

# 1. yt-dlp minden nap
OLD=$("$PIP" show yt-dlp | grep '^Version')
runuser -u "$BOT_USER" -- "$PIP" install -U "yt-dlp[default]"
NEW=$("$PIP" show yt-dlp | grep '^Version')

# 1b. davey verzió ellenőrzése, ha eltér, visszaállítjuk
# 1b. davey verzió ellenőrzése, ha eltér, visszaállítjuk
DAVEY=$("$PIP" show davey | grep '^Version')
if [ "$DAVEY" != "Version: 0.1.7" ]; then
  echo "davey verzió eltért ($DAVEY), visszaállítás 0.1.7-re."
  runuser -u "$BOT_USER" -- "$PIP" install "davey==0.1.7"
  NEW="$NEW (davey javítva)"   # ettől a bot újraindul
fi

# 2. Vasárnap: teljes frissítés + újraindítás
if [ "$(date +%u)" = "7" ]; then
  apt-get update
  apt-get -y -o Dpkg::Options::="--force-confold" upgrade
  apt-get -y autoremove
  runuser -u "$BOT_USER" -- "$PIP" install -U "discord.py[voice]" python-dotenv spotipy "davey==0.1.7"
  echo "Heti frissítés kész, a Pi újraindul."
  reboot
  exit 0
fi

# 3. Hétköznap csak akkor indítjuk újra a botot, ha valami tényleg frissült
if [ "$OLD" != "$NEW" ]; then
  echo "Változás ($OLD -> $NEW), a bot újraindul."
  systemctl restart discordbot
fi