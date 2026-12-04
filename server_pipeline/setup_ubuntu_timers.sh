#!/usr/bin/env bash
# ==============================================================================
# ONE-CLICK UBUNTU SERVER INSTALLER FOR KEMENPU 24/7 AUTO-PIPELINE
# Server: chickuro@100.71.56.44 (Core i7, 32GB RAM, Ubuntu LTS)
# Schedules:
#   1. kemenpu-fast30.timer  -> Tiap 30 menit (News + X + FB + IndoBERT + Publish)
#   2. kemenpu-daily00.timer -> Tiap jam 00:00 WIB (YT + IG + Threads + TikTok + SNA + Publish)
#   3. kemenpu-retrain.timer -> Tiap Minggu jam 02:00 WIB (Fine-Tuning IndoBERT Active Learning)
# ==============================================================================
set -euo pipefail

APP_DIR="${APP_DIR:-$HOME/SNA-KEMENPU}"
VENV_PY="$APP_DIR/.venv/bin/python"
USER_NAME="$(whoami)"
REAL_HOME="$HOME"
ROOM_HOME="${ROOM_HOME:-$REAL_HOME/rooms/pu}"
ROOM_TMP="$ROOM_HOME/tmp"
LOCKS_DIR="$REAL_HOME/rooms/_locks"
HF_CACHE_DIR="$REAL_HOME/.cache/huggingface"

mkdir -p "$ROOM_HOME" "$ROOM_TMP" "$LOCKS_DIR" "$HF_CACHE_DIR" "$ROOM_HOME/.config" "$ROOM_HOME/.cache" "$ROOM_HOME/.local/share"
for prof in .tw_scraper_profile .tiktok_scraper_profile .ig_scraper_profile .threads_scraper_profile .facebook_scraper_profile; do
    if [ -d "$REAL_HOME/$prof" ] && [ ! -d "$ROOM_HOME/$prof" ]; then
        mv "$REAL_HOME/$prof" "$ROOM_HOME/$prof" && echo "[MIGRATED] $prof -> $ROOM_HOME/$prof" || true
    fi
done
if [ -d "$REAL_HOME/.local/share/undetected_chromedriver" ] && [ ! -d "$ROOM_HOME/.local/share/undetected_chromedriver" ]; then
    cp -a "$REAL_HOME/.local/share/undetected_chromedriver" "$ROOM_HOME/.local/share/" || true
fi

echo "[1/5] Memastikan timezone Asia/Jakarta (WIB) & paket sistem headless browser..."
sudo timedatectl set-timezone Asia/Jakarta
sudo apt-get update -y
sudo apt-get install -y wget gnupg ca-certificates unzip xvfb

# Install Google Chrome Stable (dibutuhkan oleh Selenium X/Threads/TikTok headless)
if ! command -v google-chrome >/dev/null 2>&1; then
    echo "Menginstal Google Chrome Stable untuk headless scraping..."
    wget -q -O /tmp/google-chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
    sudo apt-get install -y /tmp/google-chrome.deb
    rm -f /tmp/google-chrome.deb
fi

echo "[2/5] Menginstal paket Python scraper & Playwright Chromium di .venv..."
"$APP_DIR/.venv/bin/pip" install -q python-dotenv requests beautifulsoup4 lxml feedparser selenium webdriver-manager undetected-chromedriver playwright nest_asyncio scikit-learn
"$APP_DIR/.venv/bin/playwright" install chromium
sudo "$APP_DIR/.venv/bin/playwright" install-deps chromium || true

echo "[3/5] Menginisialisasi SQLite Master Warehouse & cabang data-live..."
cd "$APP_DIR"
"$VENV_PY" -m server_pipeline.orchestrator --mode init

echo "[4/5] Mendaftarkan Systemd Services & Timers..."

# --- A. Siklus 30 Menit (News, X, Facebook) ---
sudo tee /etc/systemd/system/kemenpu-fast30.service > /dev/null << EOF
[Unit]
Description=KemenPU 30-Minute Auto Scraper & IndoBERT Labeler (News, X, FB)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=${USER_NAME}
WorkingDirectory=${APP_DIR}
Environment="HOME=${ROOM_HOME}"
Environment="TMPDIR=${ROOM_TMP}"
Environment="XDG_CONFIG_HOME=${ROOM_HOME}/.config"
Environment="XDG_CACHE_HOME=${ROOM_HOME}/.cache"
Environment="XDG_DATA_HOME=${ROOM_HOME}/.local/share"
Environment="HF_HOME=${HF_CACHE_DIR}"
Environment="SNA_ROOM_HOME=${ROOM_HOME}"
Environment="SNA_ROOM_LOCK_DIR=${LOCKS_DIR}"
PrivateTmp=yes
ExecStart=/usr/bin/xvfb-run -a --server-args="-screen 0 1920x1080x24" ${VENV_PY} -m server_pipeline.orchestrator --mode fast30
TimeoutStartSec=1800
EOF

sudo tee /etc/systemd/system/kemenpu-fast30.timer > /dev/null << 'EOF'
[Unit]
Description=Run KemenPU Fast Scraper every 30 minutes (06:00 - 23:30 WIB)

[Timer]
OnCalendar=*-*-* 06,07,08,09,10,11,12,13,14,15,16,17,18,19,20,21,22,23:00,30:00
Persistent=false
RandomizedDelaySec=15

[Install]
WantedBy=timers.target
EOF

# --- B. Siklus Harian 00:00 WIB (YouTube, IG, Threads, TikTok + Full SNA) ---
sudo tee /etc/systemd/system/kemenpu-daily00.service > /dev/null << EOF
[Unit]
Description=KemenPU Daily 00:00 WIB Scraper & SNA Rebuilder (YT, IG, Threads, TikTok)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=${USER_NAME}
WorkingDirectory=${APP_DIR}
Environment="HOME=${ROOM_HOME}"
Environment="TMPDIR=${ROOM_TMP}"
Environment="XDG_CONFIG_HOME=${ROOM_HOME}/.config"
Environment="XDG_CACHE_HOME=${ROOM_HOME}/.cache"
Environment="XDG_DATA_HOME=${ROOM_HOME}/.local/share"
Environment="HF_HOME=${HF_CACHE_DIR}"
Environment="SNA_ROOM_HOME=${ROOM_HOME}"
Environment="SNA_ROOM_LOCK_DIR=${LOCKS_DIR}"
PrivateTmp=yes
ExecStart=/usr/bin/xvfb-run -a --server-args="-screen 0 1920x1080x24" ${VENV_PY} -m server_pipeline.orchestrator --mode daily00
TimeoutStartSec=10500
EOF

sudo tee /etc/systemd/system/kemenpu-daily00.timer > /dev/null << 'EOF'
[Unit]
Description=Run KemenPU Overnight Social Scraper (00:00 - ~02:55 WIB)

[Timer]
OnCalendar=*-*-* 00:00:00
Persistent=true

[Install]
WantedBy=timers.target
EOF

# --- C. Siklus Mingguan Minggu 02:00 WIB (IndoBERT Active-Learning Retrain) ---
sudo tee /etc/systemd/system/kemenpu-retrain.service > /dev/null << EOF
[Unit]
Description=KemenPU Weekly IndoBERT Active-Learning Fine-Tuning
After=network-online.target

[Service]
Type=oneshot
User=${USER_NAME}
WorkingDirectory=${APP_DIR}
Environment="HOME=${ROOM_HOME}"
Environment="TMPDIR=${ROOM_TMP}"
Environment="XDG_CONFIG_HOME=${ROOM_HOME}/.config"
Environment="XDG_CACHE_HOME=${ROOM_HOME}/.cache"
Environment="XDG_DATA_HOME=${ROOM_HOME}/.local/share"
Environment="HF_HOME=${HF_CACHE_DIR}"
Environment="SNA_ROOM_HOME=${ROOM_HOME}"
Environment="SNA_ROOM_LOCK_DIR=${LOCKS_DIR}"
PrivateTmp=yes
ExecStart=${VENV_PY} -m server_pipeline.orchestrator --mode retrain
TimeoutStartSec=14400
EOF

sudo tee /etc/systemd/system/kemenpu-retrain.timer > /dev/null << 'EOF'
[Unit]
Description=Run KemenPU Weekly IndoBERT Retraining every Sunday at 02:45 WIB

[Timer]
OnCalendar=Sun *-*-* 02:45:00
Persistent=true

[Install]
WantedBy=timers.target
EOF

echo "[5/5] Mengaktifkan seluruh jadwal otomatis..."
sudo systemctl daemon-reload
sudo systemctl enable --now kemenpu-fast30.timer kemenpu-daily00.timer kemenpu-retrain.timer

echo "=================================================================="
echo "SUKSES! Jadwal Otomatis Server KemenPU Aktif:"
systemctl list-timers --all | grep kemenpu || true
echo "=================================================================="
