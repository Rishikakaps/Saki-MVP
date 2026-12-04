#!/bin/sh
# macOS supports a double-click on .command files. Linux users can run this with sh.
set -eu
cd "$(dirname "$0")"
if ! docker compose version >/dev/null 2>&1; then
    echo "Install Docker with the Compose plugin, then run this launcher again."
    exit 1
fi
if ! docker info >/dev/null 2>&1; then
    echo "Start Docker Desktop or your Docker engine and wait for it to say Running, then run this launcher again."
    exit 1
fi
docker compose up --build --detach --wait
url="http://127.0.0.1:8000"
echo "SAKI is ready at $url. To stop it, run 'docker compose stop' in this folder."
case "$(uname -s)" in
    Darwin) open "$url" ;;
    Linux) if command -v xdg-open >/dev/null 2>&1; then xdg-open "$url" >/dev/null 2>&1 || true; fi ;;
esac
