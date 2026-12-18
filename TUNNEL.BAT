@echo off
title Cloudflare Tunnel - Port 8080

echo Starting Cloudflare Tunnel...
echo Forwarding public URL to localhost:8080
echo.

cloudflared tunnel --url http://localhost:8080

pause