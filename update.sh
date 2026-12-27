#!/usr/bin/env bash
# Users Analyzer — VPS install/update script (GitHub clone/pull + deps + restart)
# Usage:
#   bash update.sh             -> clone/pull + install + restart (systemd or nohup)
#   bash update.sh --service   -> additionally install & enable systemd service (sudo)
# Env overrides: INSTALL_DIR, PORT, BRANCH
set -euo pipefail

REPO_URL="https://github.com/VathanarubanShayarukshan/Users-Analyzer.git"
BRANCH="${BRANCH:-main}"
INSTALL_DIR="${INSTALL_DIR:-$HOME/Users-Analyzer}"
PORT="${PORT:-5000}"
USE_SERVICE=0
[ "${1:-}" = "--service" ] && USE_SERVICE=1

echo "==> Users Analyzer update"
echo "    repo : $REPO_URL"
echo "    dir  : $INSTALL_DIR"
echo "    port : $PORT"

if ! command -v git >/dev/null 2>&1; then
  echo "!! git not found. Install: sudo apt install -y git" >&2
  exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
  echo "!! python3 not found. Install: sudo apt install -y python3 python3-venv" >&2
  exit 1
fi

if [ -d "$INSTALL_DIR/.git" ]; then
  echo "==> git pull..."
  git -C "$INSTALL_DIR" pull --ff-only origin "$BRANCH"
else
  echo "==> git clone..."
  git clone --branch "$BRANCH" "$REPO_URL" "$INSTALL_DIR"
fi
cd "$INSTALL_DIR"

if [ ! -d venv ]; then
  echo "==> Creating venv..."
  python3 -m venv venv
fi
echo "==> Installing dependencies..."
./venv/bin/pip install --quiet --upgrade pip
./venv/bin/pip install --quiet -r requirements.txt

if [ "$USE_SERVICE" = "1" ]; then
  echo "==> Installing systemd service (sudo required)..."
  sed "s|__INSTALL_DIR__|$INSTALL_DIR|g; s|__USER__|$(whoami)|g; s|__PORT__|$PORT|g" \
    users-analyzer.service | sudo tee /etc/systemd/system/users-analyzer.service >/dev/null
  sudo systemctl daemon-reload
  sudo systemctl enable users-analyzer
  sudo systemctl restart users-analyzer
  sleep 2
  systemctl is-active users-analyzer
else
  if command -v systemctl >/dev/null 2>&1 && systemctl list-unit-files 2>/dev/null | grep -q '^users-analyzer\.service'; then
    echo "==> Restarting systemd service..."
    sudo systemctl restart users-analyzer
    sleep 2
    systemctl is-active users-analyzer
  else
    echo "==> Restarting server (nohup)..."
    if [ -f server.pid ] && kill -0 "$(cat server.pid)" 2>/dev/null; then
      kill "$(cat server.pid)" 2>/dev/null || true
      sleep 2
    fi
    nohup ./venv/bin/python analyzer.py serve --host 0.0.0.0 --port "$PORT" >> server.log 2>&1 &
    echo $! > server.pid
    sleep 2
    if ! kill -0 "$(cat server.pid)" 2>/dev/null; then
      echo "!! Server failed to start — last log lines:" >&2
      tail -n 20 server.log >&2
      exit 1
    fi
  fi
fi

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo "==> Update complete!"
echo "==> Dashboard: http://${IP:-localhost}:$PORT/"
