#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

SERVER_DIR="${ROOT_DIR}/server"
SERVER_ENTRY="${SERVER_DIR}/index.js"
PID_FILE="${ROOT_DIR}/run/yachtfinder-server.pid"
LOG_FILE="${ROOT_DIR}/logs/yachtfinder-server.log"

usage() {
  cat <<EOF
Usage:
  $(basename "$0") start [port]
  $(basename "$0") stop
  $(basename "$0") restart [port]
  $(basename "$0") status

Notes:
  - Uses PID file: ${PID_FILE}
  - Logs to: ${LOG_FILE}
  - Optional [port] sets PORT for the server process
EOF
}

ensure_dirs() {
  mkdir -p "$(dirname "${PID_FILE}")" "$(dirname "${LOG_FILE}")"
}

read_pid() {
  if [[ ! -f "${PID_FILE}" ]]; then
    return 1
  fi

  local pid
  pid="$(cat "${PID_FILE}" 2>/dev/null || true)"
  if [[ -z "${pid}" ]]; then
    return 1
  fi
  if [[ ! "${pid}" =~ ^[0-9]+$ ]]; then
    return 1
  fi

  printf "%s" "${pid}"
}

is_running() {
  local pid="$1"
  kill -0 "${pid}" >/dev/null 2>&1
}

find_python() {
  local venv_python="${ROOT_DIR}/.venv/bin/python"
  if [[ -x "${venv_python}" ]]; then
    printf "%s" "${venv_python}"
    return 0
  fi

  if command -v python3 >/dev/null 2>&1; then
    printf "%s" "python3"
    return 0
  fi

  if command -v python >/dev/null 2>&1; then
    printf "%s" "python"
    return 0
  fi

  return 1
}

start_server() {
  local port="${1:-}"

  if [[ -n "${port}" ]]; then
    if [[ ! "${port}" =~ ^[0-9]+$ ]]; then
      echo "Invalid port: ${port}" >&2
      exit 2
    fi
    export PORT="${port}"
  fi

  if [[ ! -f "${SERVER_ENTRY}" ]]; then
    echo "Server entrypoint not found: ${SERVER_ENTRY}" >&2
    exit 1
  fi

  if ! command -v node >/dev/null 2>&1; then
    echo "node is not installed or not on PATH" >&2
    exit 1
  fi

  if [[ ! -d "${SERVER_DIR}/node_modules" ]]; then
    echo "Missing ${SERVER_DIR}/node_modules. Run: (cd ${SERVER_DIR} && npm install)" >&2
    exit 1
  fi

  ensure_dirs

  local pid
  if pid="$(read_pid)"; then
    if is_running "${pid}"; then
      echo "Server already running (PID ${pid})"
      return 0
    fi
    rm -f "${PID_FILE}"
  fi

  touch "${LOG_FILE}"

  local python
  python="$(find_python || true)"
  if [[ -n "${python}" ]]; then
    pid="$(
      "${python}" - "${ROOT_DIR}" "${LOG_FILE}" node "${SERVER_ENTRY}" <<'PY'
import os
import subprocess
import sys

root_dir = sys.argv[1]
log_path = sys.argv[2]
cmd = sys.argv[3:]

env = os.environ.copy()
with open(log_path, "ab", buffering=0) as log:
    proc = subprocess.Popen(
        cmd,
        cwd=root_dir,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=log,
        start_new_session=True,
        env=env,
    )
    sys.stdout.write(str(proc.pid))
PY
    )"
  else
    nohup node "${SERVER_ENTRY}" >>"${LOG_FILE}" 2>&1 &
    pid="$!"
  fi
  printf "%s" "${pid}" >"${PID_FILE}"

  sleep 0.2
  if ! is_running "${pid}"; then
    rm -f "${PID_FILE}"
    echo "Server failed to start. Check logs: ${LOG_FILE}" >&2
    exit 1
  fi

  echo "Server started (PID ${pid})"
}

stop_server() {
  local pid
  if ! pid="$(read_pid)"; then
    echo "Server not running (no PID file)"
    return 0
  fi

  if ! is_running "${pid}"; then
    rm -f "${PID_FILE}"
    echo "Server not running (stale PID ${pid})"
    return 0
  fi

  if kill -TERM -- "-${pid}" >/dev/null 2>&1; then
    :
  else
    kill -TERM "${pid}" >/dev/null 2>&1 || true
  fi

  local waited=0
  while is_running "${pid}"; do
    if [[ "${waited}" -ge 50 ]]; then
      break
    fi
    sleep 0.2
    waited=$((waited + 1))
  done

  if is_running "${pid}"; then
    if kill -KILL -- "-${pid}" >/dev/null 2>&1; then
      :
    else
      kill -KILL "${pid}" >/dev/null 2>&1 || true
    fi
  fi

  rm -f "${PID_FILE}"
  echo "Server stopped"
}

status_server() {
  local pid
  if ! pid="$(read_pid)"; then
    echo "Server not running"
    return 1
  fi

  if is_running "${pid}"; then
    echo "Server running (PID ${pid})"
    return 0
  fi

  echo "Server not running (stale PID ${pid})"
  return 1
}

cmd="${1:-}"
shift || true

case "${cmd}" in
  start)
    start_server "${1:-}"
    ;;
  stop | shutdown)
    stop_server
    ;;
  restart)
    stop_server
    start_server "${1:-}"
    ;;
  status)
    status_server
    ;;
  -h | --help | help | "")
    usage
    exit 0
    ;;
  *)
    echo "Unknown command: ${cmd}" >&2
    usage >&2
    exit 2
    ;;
esac
