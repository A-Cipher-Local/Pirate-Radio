#!/usr/bin/env bash
pkill -9 -f "pirate_radio.py" 2>/dev/null || true
pkill -9 -f "cloudflared tunnel" 2>/dev/null || true
echo "[*] Stopped pirate radio server and Cloudflare tunnel."
