# Opens the SSH tunnel to the server's Dozzle and dashboard. Local keeps 8888 and 8501, so both can be open.
# Needs an admin SSH login (the team key cannot forward these ports).
#   powershell -ExecutionPolicy Bypass -File platform\vps_view.ps1              # host "aqp-vps" in ~/.ssh/config
#   powershell -ExecutionPolicy Bypass -File platform\vps_view.ps1 user@server
param([string]$Server = "aqp-vps")

Write-Host "VPS Dozzle:    http://localhost:8889"
Write-Host "VPS dashboard: http://localhost:8502"
Write-Host "Keep this window open. Ctrl+C closes the tunnel."

# ExitOnForwardFailure: if 8889 or 8502 is taken, stop with an error, do not leave the browser on another page
ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 `
    -L 127.0.0.1:8889:127.0.0.1:8888 -L 127.0.0.1:8502:127.0.0.1:8501 $Server
