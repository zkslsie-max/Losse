#!/bin/bash
cd "$(dirname "$0")"
if [ -d "venv" ]; then
  source venv/bin/activate
fi
echo "تشغيل البوت..."
exec python3 main.py
