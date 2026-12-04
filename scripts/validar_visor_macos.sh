#!/bin/sh
# Chrome efímero bajo bloqueo de salida IP; no cambia el navegador del usuario.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
OUT=${1:?Indica un directorio de salida}
mkdir -p "$OUT"
OUT=$(CDPATH= cd -- "$OUT" && pwd)
PORT=${2:-18792}
CHROME=${CHROME:-"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"}
PYTHON=${PYTHON:-python3.11}
SANDBOX="$ROOT/scripts/solo_loopback_macos.sb"
CHROME_PID= SERVER_PID=
cleanup() {
  if [ -n "$CHROME_PID" ]; then kill "$CHROME_PID" 2>/dev/null || true; wait "$CHROME_PID" 2>/dev/null || true; fi
  if [ -n "$SERVER_PID" ]; then kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT INT TERM
export PYTHONDONTWRITEBYTECODE=1
/usr/bin/sandbox-exec -f "$SANDBOX" "$PYTHON" -m frioporturnos.webapp --port "$PORT" >"$OUT/servidor-visor.log" 2>&1 &
SERVER_PID=$!
for MODE in webgl svg; do
  PROFILE=$(mktemp -d "${TMPDIR:-/tmp}/FrioPorTurnos-Chrome.XXXXXX")
  if [ "$MODE" = webgl ]; then
    set -- --enable-webgl --enable-unsafe-swiftshader
  else
    set -- --disable-webgl
  fi
  # Chrome no inicializa su sandbox interno si ya se ejecuta bajo sandbox-exec.
  # --no-sandbox aplica solo a este proceso efímero de pruebas: el bloqueo externo
  # y la CSP de la aplicación permanecen activos. No usar con sitios externos.
  /usr/bin/sandbox-exec -f "$SANDBOX" "$CHROME" --headless=new --no-sandbox "$@" \
    --user-data-dir="$PROFILE" --remote-debugging-port=0 --disable-background-networking \
    --no-first-run --no-default-browser-check about:blank >"$OUT/chrome-$MODE.log" 2>&1 &
  CHROME_PID=$!
  count=0
  while [ ! -s "$PROFILE/DevToolsActivePort" ]; do
    kill -0 "$CHROME_PID" || exit 1
    count=$((count+1))
    if [ "$count" -ge 60 ]; then echo "Chrome efímero no arrancó" >&2; exit 1; fi
    sleep .2
  done
  /usr/bin/sandbox-exec -f "$SANDBOX" node scripts/comprobar_visor.mjs "$PROFILE" "$PORT" "$OUT/$MODE" "$MODE"
  /usr/bin/sandbox-exec -f "$SANDBOX" "$PYTHON" -m frioporturnos.verify_search "$OUT/$MODE/frioporturnos-new-custom.json" \
    --replay --export "$OUT/$MODE/replay.json"
  kill "$CHROME_PID" 2>/dev/null || true; wait "$CHROME_PID" 2>/dev/null || true
  CHROME_PID=
done
