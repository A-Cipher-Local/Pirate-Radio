#!/usr/bin/env bash
cd ~/pirate-radio

pkill -9 -f "pirate_radio.py" 2>/dev/null || true
pkill -9 -f "cloudflared tunnel" 2>/dev/null || true
fuser -k 8765/tcp 2>/dev/null || true
sleep 1

nohup python3 -u pirate_radio.py > radio.log 2>&1 &
nohup cloudflared tunnel --url http://127.0.0.1:8765 > tunnel.log 2>&1 &

echo "[*] Booting server and tunnel..."
for i in {1..15}; do
    URL=$(grep -o 'https://[-a-zA-Z0-9]*\.trycloudflare\.com' tunnel.log | head -n 1)
    if [ -n "$URL" ]; then
        echo "[+] Live URL: $URL"
        exit 0
    fi
    fuser -k 8765/tcp 2>/dev/null || true
sleep 1
done

echo "[!] Timed out waiting for URL. Check tunnel.log"
