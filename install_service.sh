#!/bin/bash
set -e
cd "$(dirname "$0")"
DIR="$(pwd)"
SERVICE_NAME="telegram-bot"

if [ -d "venv" ]; then
  PY="$DIR/venv/bin/python3"
else
  PY="$(command -v python3)"
fi

sudo tee /etc/systemd/system/${SERVICE_NAME}.service >/dev/null <<EOF
[Unit]
Description=Telegram Protection Bot
After=network.target

[Service]
Type=simple
WorkingDirectory=$DIR
ExecStart=$PY $DIR/main.py
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable ${SERVICE_NAME}
sudo systemctl restart ${SERVICE_NAME}
sudo systemctl status ${SERVICE_NAME} --no-pager
echo "تم: systemctl status ${SERVICE_NAME}"
