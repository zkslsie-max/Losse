#!/bin/bash
set -e
echo "=========================================="
echo "  تثبيت بوت الحماية (VPS)"
echo "=========================================="

cd "$(dirname "$0")"
PROJECT_DIR="$(pwd)"
echo "المجلد: $PROJECT_DIR"

# حزم النظام الأساسية فقط (بدون ffmpeg)
if command -v apt >/dev/null 2>&1; then
  sudo apt update -y
  sudo apt install -y python3 python3-pip python3-venv
fi

if [ ! -d "venv" ]; then
  python3 -m venv venv
fi
source venv/bin/activate

pip install -U pip wheel
pip install -r requirements.txt

# ميوزك الكول (اختياري)
pip install -U pyrogram tgcrypto 2>/dev/null || true
pip install -U py-tgcalls 2>/dev/null || true

echo ""
echo "=========================================="
echo "  تم التثبيت"
echo "  تشغيل تجريبي:  bash run.sh"
echo "  تشغيل دائم:   bash install_service.sh"
echo "=========================================="
