#!/usr/bin/env bash
nohup python3 -u ~/pirate-radio/pirate_radio.py > ~/pirate-radio/radio.log 2>&1 &
exec ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=30 -i ~/.ssh/id_ed25519 -R 80:localhost:8765 localhost.run
