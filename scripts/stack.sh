#!/usr/bin/env bash
# Start, stop and check the scanscribe-mcp Docker stack.
#
#   scripts/stack.sh start [paddle|docling] [--build]     default engine: the last one used, else paddle
#   scripts/stack.sh stop                                 volumes are kept
#   scripts/stack.sh restart [paddle|docling] [--build]
#   scripts/stack.sh status                               container, engine, HTTP and GPU
#   scripts/stack.sh logs                                 follow the logs
#
# --build puts code changes into the image. Without it, start uses the image that exists.
# One server runs one engine: starting the other engine replaces the container, which forgets
# running jobs and upload links.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

usage() { sed -n '2,10s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; }

container() { docker compose ps -aq scanscribe; }

# The engine of the existing container, running or not; empty without one.
current_engine() {
  local id
  id=$(container)
  [[ -n $id ]] || return 0
  if docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$id" |
    grep -x 'SCANSCRIBE_MCP_ENGINE=docling' >/dev/null; then
    echo docling
  else
    echo paddle
  fi
}

# Host address of the running container's port 8302; empty when it isn't running.
address() { docker compose port scanscribe 8302 2>/dev/null | sed 's/^0\.0\.0\.0/127.0.0.1/' || true; }

# The server is up when it answers /upload/health with its 404 page (as the healthcheck does).
answers() {
  local addr
  addr=$(address)
  [[ -n $addr ]] &&
    [[ $(curl -s -o /dev/null -m 3 -w '%{http_code}' "http://$addr/upload/health") == 404 ]]
}

start() {
  local engine='' arg build=()
  for arg in "$@"; do
    if [[ $arg == --build ]]; then build=(--build); else engine=$arg; fi
  done
  engine=${engine:-$(current_engine)}
  engine=${engine:-paddle}
  local files=(-f docker-compose.yml)
  case $engine in
    paddle) ;;
    docling) files+=(-f docker-compose.docling.yml) ;;
    *) echo "unknown engine: $engine (paddle or docling)" >&2; exit 2 ;;
  esac
  echo "Starting with $engine..."
  docker compose "${files[@]}" up -d "${build[@]}"
  for _ in {1..60}; do
    if answers; then status; return; fi
    sleep 1
  done
  echo "The server didn't answer within 60 s. Last logs:" >&2
  docker compose logs --tail 30 scanscribe >&2
  exit 1
}

status() {
  local id state
  id=$(container)
  if [[ -z $id ]]; then echo "MCP:    not created"; return 1; fi
  state=$(docker inspect -f '{{.State.Status}}' "$id")
  echo "MCP:    $state"
  echo "Engine: $(current_engine) (loads at the first job)"
  [[ $state == running ]] || return 1
  # Asks the container itself, so it also shows that the engine can reach the GPU.
  echo "GPU:    $(docker exec "$id" nvidia-smi --query-gpu=name,memory.used,memory.total \
    --format=csv,noheader 2>/dev/null || echo 'not reachable from the container')"
  if answers; then
    echo "HTTP:   up at http://$(address)/mcp"
  else
    echo "HTTP:   not answering"
    return 1
  fi
}

case ${1:-} in
  start) start "${@:2}" ;;
  stop) docker compose stop ;;
  restart) docker compose stop && start "${@:2}" ;;
  status) status ;;
  logs) docker compose logs -f --tail 100 scanscribe ;;
  *) usage; exit 2 ;;
esac
