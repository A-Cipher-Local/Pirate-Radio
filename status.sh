#!/usr/bin/env bash
URL=$(grep -o 'https://[-a-zA-Z0-9]*\.trycloudflare\.com' ~/pirate-radio/tunnel.log 2>/dev/null | head -n 1)
if pgrep -f "pirate_radio.py" >/dev/null && pgrep -f "cloudflared tunnel" >/dev/null; then
    echo "[+] Status: ONLINE"
    echo "[+] Public URL: ${URL:-Pending...}"
    echo "[+] Latest Broadcast:"
    tail -n 1 ~/pirate-radio/radio.log
else
    echo "[-] Status: OFFLINE (Run 'radio-up' to start)"
fi
