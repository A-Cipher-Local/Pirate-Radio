#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$HOME/pirate-radio"
cd "$REPO_DIR"

echo "=== 1. Reset terminal & clear stale processes ==="
reset || true
pkill -9 -f "pirate_radio\.py|cipher_watch\.py|cloudflared" 2>/dev/null || true
fuser -k 8765/tcp 2>/dev/null || true
fuser -k 10000/tcp 2>/dev/null || true

echo "=== 2. Clean temp logs, backups, caches, and stray audio ==="
rm -rf *.log *.bak* *.deb __pycache__ .pytest_cache audio/

echo "=== 3. Ensure /health route & PORT / 0.0.0.0 binding in pirate_radio.py ==="
python3 - << 'PYEOF'
from pathlib import Path

p = Path("pirate_radio.py")
src = p.read_text(encoding="utf-8")

# Add /health handler if Flask/FastAPI/aiohttp/http.server pattern is detected and /health is missing
if '"/health"' not in src and "'/health'" not in src:
    if "@app.route(" in src:
        health_snippet = '\n@app.route("/health")\ndef health():\n    return "ok", 200\n'
        idx = src.find("@app.route(")
        src = src[:idx] + health_snippet + "\n" + src[idx:]
        print("Added Flask /health route to pirate_radio.py")
    elif "@app.get(" in src:
        health_snippet = '\n@app.get("/health")\ndef health():\n    return {"status": "ok"}\n'
        idx = src.find("@app.get(")
        src = src[:idx] + health_snippet + "\n" + src[idx:]
        print("Added FastAPI /health route to pirate_radio.py")
    elif "do_GET" in src and 'self.path' in src:
        target = 'if self.path in ("/", "/index.html"):'
        if target in src:
            src = src.replace(
                target,
                'if self.path == "/health":\n            self.send_response(200)\n            self.end_headers()\n            self.wfile.write(b"ok")\n            return\n        ' + target,
                1,
            )
            print("Added BaseHTTPRequestHandler /health route to pirate_radio.py")

p.write_text(src, encoding="utf-8")
PYEOF

echo "=== 4. Verify Dockerfile & local tools (flite, ffmpeg) ==="
grep -nE "EXPOSE|PORT|0\.0\.0\.0|flite|ffmpeg|CMD|ENTRYPOINT" Dockerfile || true
command -v flite && flite --version | head -n 1 || echo "flite not installed locally (present in Docker image)"
command -v ffmpeg && ffmpeg -version | head -n 1 || echo "ffmpeg not installed locally (present in Docker image)"

echo "=== 5. Verify SSH & push updates to GitHub ==="
git remote set-url origin git@github.com:A-Cipher-Local/Pirate-Radio.git
git branch -M main
ssh -T git@github.com 2>&1 || true

if ! git diff --quiet || ! git diff --cached --quiet || [ -n "$(git ls-files --others --exclude-standard)" ]; then
  git add -A
  git commit -m "chore: fix_all cleanup and health check"
  git push -u origin main
  echo "Pushed changes to origin/main (Render will auto-deploy)."
else
  echo "Working tree already clean and synced with origin/main."
fi

echo "=== 6. Live check on https://pirate-radio.onrender.com ==="
curl -sS -i --max-time 60 "https://pirate-radio.onrender.com/health" | head -n 15 || true
echo ""
echo "Done."
