#!/usr/bin/env bash
set -e
cd ~/pirate-radio
git remote set-url origin git@github.com:A-Cipher-Local/pirate-radio.git

if ssh -T -o BatchMode=yes git@github.com 2>&1 | grep -q "successfully authenticated"; then
  echo "[+] SSH auth OK — pushing to A-Cipher-Local/pirate-radio..."
  git push -u origin main
else
  echo "[!] SSH key is not yet added to GitHub."
  echo "Add this public key under GitHub -> Settings -> SSH and GPG keys:"
  cat ~/.ssh/id_ed25519.pub
  echo ""
  echo "[*] Checking local pirate_radio.py status on 127.0.0.1:8765..."
  curl -s http://127.0.0.1:8765/status || echo "Local server not running; start with: python3 ~/pirate-radio/pirate_radio.py &"
fi
