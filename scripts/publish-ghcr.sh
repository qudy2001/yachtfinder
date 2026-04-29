#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

REGISTRY="${GHCR_REGISTRY:-ghcr.io}"
DEFAULT_OWNER="qudy2001"
DEFAULT_PROJECT="yachtfinder"
OWNER="${GHCR_OWNER:-${GITHUB_REPOSITORY_OWNER:-${DEFAULT_OWNER}}}"
PROJECT="${GHCR_PROJECT:-${DEFAULT_PROJECT}}"
VERSION="${GHCR_VERSION:-}"
SERVER_IMAGE_NAME="${GHCR_SERVER_IMAGE:-}"
UI_IMAGE_NAME="${GHCR_UI_IMAGE:-}"
SERVICE="all"
PUSH_LATEST="true"
DRY_RUN="false"

usage() {
  cat <<EOF
Usage:
  $(basename "$0") [options]

Options:
  --owner OWNER          GHCR owner/namespace. Defaults to qudy2001 unless
                         overridden by GHCR_OWNER, GITHUB_REPOSITORY_OWNER,
                         or the git origin owner.
  --project NAME         Base project name. Defaults to yachtfinder unless
                         overridden by GHCR_PROJECT or the git origin repo.
  --version TAG          Version tag to publish. Defaults to GHCR_VERSION,
                         latest git tag, or the current short commit SHA.
  --server-image NAME    Server image name. Defaults to <project>-server.
  --ui-image NAME        UI image name. Defaults to <project>-ui.
  --service NAME         One of: all, server, ui. Default: all.
  --no-latest            Do not also push the :latest tag.
  --dry-run              Print the docker commands without executing them.
  -h, --help             Show this help.

Environment:
  GHCR_OWNER             Default owner/namespace.
  GHCR_PROJECT           Default base project name.
  GHCR_VERSION           Default version tag.
  GHCR_SERVER_IMAGE      Default server image name.
  GHCR_UI_IMAGE          Default UI image name.
  GHCR_USERNAME          Username for an optional docker login step.
  GHCR_TOKEN             Token for an optional docker login step.
  GHCR_REGISTRY          Registry hostname. Default: ghcr.io

Examples:
  $(basename "$0") --version v0.1.0
  GHCR_TOKEN=... GHCR_USERNAME=qudy2001 $(basename "$0")
  $(basename "$0") --service server --version v0.1.0
EOF
}

lowercase() {
  printf "%s" "$1" | tr '[:upper:]' '[:lower:]'
}

normalize_image_component() {
  printf "%s" "$1" \
    | tr '[:upper:]' '[:lower:]' \
    | sed -E 's/[^a-z0-9._-]+/-/g; s/^-+//; s/-+$//'
}

extract_remote_parts() {
  local remote_url
  remote_url="$(git -C "${ROOT_DIR}" config --get remote.origin.url 2>/dev/null || true)"
  if [[ -z "${remote_url}" ]]; then
    return 1
  fi

  local owner repo
  case "${remote_url}" in
    git@github.com:*)
      owner="${remote_url#git@github.com:}"
      ;;
    https://github.com/*)
      owner="${remote_url#https://github.com/}"
      ;;
    ssh://git@github.com/*)
      owner="${remote_url#ssh://git@github.com/}"
      ;;
    *)
      return 1
      ;;
  esac

  owner="${owner%.git}"
  repo="${owner##*/}"
  owner="${owner%/*}"

  if [[ -z "${owner}" || -z "${repo}" || "${owner}" == "${repo}" ]]; then
    return 1
  fi

  printf "%s\n%s\n" "${owner}" "${repo}"
}

default_version() {
  local tag
  tag="$(git -C "${ROOT_DIR}" describe --tags --abbrev=0 2>/dev/null || true)"
  if [[ -n "${tag}" ]]; then
    printf "%s" "${tag}"
    return 0
  fi
  git -C "${ROOT_DIR}" rev-parse --short HEAD
}

run_cmd() {
  if [[ "${DRY_RUN}" == "true" ]]; then
    printf '+'
    printf ' %q' "$@"
    printf '\n'
    return 0
  fi
  "$@"
}

docker_login_if_configured() {
  if [[ -z "${GHCR_TOKEN:-}" ]]; then
    return 0
  fi

  local username
  username="${GHCR_USERNAME:-${OWNER}}"
  if [[ -z "${username}" ]]; then
    echo "GHCR_TOKEN is set, but no username was provided." >&2
    echo "Set GHCR_USERNAME or pass --owner." >&2
    exit 1
  fi

  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "+ docker login ${REGISTRY} -u ${username} --password-stdin"
    return 0
  fi

  printf "%s" "${GHCR_TOKEN}" | docker login "${REGISTRY}" -u "${username}" --password-stdin
}

build_and_push() {
  local dockerfile="$1"
  local image="$2"
  local version_ref="${REGISTRY}/${OWNER}/${image}:${VERSION}"
  local latest_ref="${REGISTRY}/${OWNER}/${image}:latest"

  echo "Building ${version_ref}"
  run_cmd docker build -f "${dockerfile}" -t "${version_ref}" "${ROOT_DIR}"

  if [[ "${PUSH_LATEST}" == "true" && "${VERSION}" != "latest" ]]; then
    run_cmd docker tag "${version_ref}" "${latest_ref}"
  fi

  echo "Pushing ${version_ref}"
  run_cmd docker push "${version_ref}"

  if [[ "${PUSH_LATEST}" == "true" && "${VERSION}" != "latest" ]]; then
    echo "Pushing ${latest_ref}"
    run_cmd docker push "${latest_ref}"
  fi
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --owner)
      OWNER="$2"
      shift 2
      ;;
    --project)
      PROJECT="$2"
      shift 2
      ;;
    --version)
      VERSION="$2"
      shift 2
      ;;
    --server-image)
      SERVER_IMAGE_NAME="$2"
      shift 2
      ;;
    --ui-image)
      UI_IMAGE_NAME="$2"
      shift 2
      ;;
    --service)
      SERVICE="$2"
      shift 2
      ;;
    --no-latest)
      PUSH_LATEST="false"
      shift
      ;;
    --dry-run)
      DRY_RUN="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ! command -v docker >/dev/null 2>&1; then
  echo "docker is required but not installed." >&2
  exit 1
fi

remote_owner=""
remote_project=""
if remote_output="$(extract_remote_parts 2>/dev/null || true)"; then
  if [[ -n "${remote_output}" ]]; then
    remote_owner="$(printf "%s\n" "${remote_output}" | sed -n '1p')"
    remote_project="$(printf "%s\n" "${remote_output}" | sed -n '2p')"
  fi
fi

if [[ "${OWNER}" == "${DEFAULT_OWNER}" && -n "${remote_owner}" ]]; then
  OWNER="${remote_owner}"
fi
if [[ "${PROJECT}" == "${DEFAULT_PROJECT}" && -n "${remote_project}" ]]; then
  PROJECT="${remote_project}"
fi

if [[ -z "${OWNER}" ]]; then
  echo "Could not determine a GHCR owner." >&2
  echo "Pass --owner OWNER or set GHCR_OWNER." >&2
  exit 1
fi

if [[ -z "${VERSION}" ]]; then
  VERSION="$(default_version)"
fi

OWNER="$(lowercase "${OWNER}")"
PROJECT="$(normalize_image_component "${PROJECT}")"
SERVER_IMAGE_NAME="$(normalize_image_component "${SERVER_IMAGE_NAME:-${PROJECT}-server}")"
UI_IMAGE_NAME="$(normalize_image_component "${UI_IMAGE_NAME:-${PROJECT}-ui}")"

case "${SERVICE}" in
  all|server|ui)
    ;;
  *)
    echo "Invalid service: ${SERVICE}. Expected all, server, or ui." >&2
    exit 2
    ;;
esac

docker_login_if_configured

echo "Registry: ${REGISTRY}"
echo "Owner: ${OWNER}"
echo "Version: ${VERSION}"

if [[ "${SERVICE}" == "all" || "${SERVICE}" == "server" ]]; then
  build_and_push "${ROOT_DIR}/server/Dockerfile" "${SERVER_IMAGE_NAME}"
fi

if [[ "${SERVICE}" == "all" || "${SERVICE}" == "ui" ]]; then
  build_and_push "${ROOT_DIR}/ui/Dockerfile" "${UI_IMAGE_NAME}"
fi

echo "Publish complete."
