#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Ejecuta el laboratorio pre-publicación de ecoflow-reader dentro de Docker efímero non-root (Rule Zero).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd -P)"
cd "${REPO_ROOT}"

QA_UID="${QA_UID:-$(id -u)}"
QA_GID="${QA_GID:-$(id -g)}"
LAB_IMAGE="${ECOFLOW_LAB_IMAGE:-ecoflow-reader-lab:local}"

MODE="live"
WITH_INTEGRATION=0
ENV_FILE_ARG=""
PASSTHROUGH_ARGS=()

print_help() {
  cat <<'EOF'
Uso: ./lab/run_lab.sh [OPCIONES] [-- opciones de lab.run_lab]

Modos:
  (por defecto)        Ejecuta el laboratorio vivo contra el EcoFlow real en Docker non-root.
  --self-test          Ejecuta las pruebas unitarias offline del laboratorio (--network none).
  --wheel-smoke        Construye el .whl, lo instala en un venv limpio y ejecuta el lab contra el .whl real.
  --with-integration   Además del laboratorio vivo, ejecuta pytest -m integration --no-cov.
  --env-file RUTA      Ruta explícita al archivo .env (por defecto lab/.env o ./.env).
  -h, --help           Muestra esta ayuda.

Cualquier opción adicional (--region, --probe-regions, --skip-negative, --skip-cli, --no-report, --json)
se reenvía directamente a: python -m lab.run_lab
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --self-test)
      MODE="self-test"
      shift
      ;;
    --wheel-smoke)
      MODE="wheel-smoke"
      shift
      ;;
    --with-integration)
      WITH_INTEGRATION=1
      shift
      ;;
    --env-file)
      if [ "$#" -lt 2 ]; then
        echo "ERROR: --env-file requiere una ruta." >&2
        exit 1
      fi
      ENV_FILE_ARG="$2"
      shift 2
      ;;
    -h | --help)
      print_help
      exit 0
      ;;
    --)
      shift
      while [ "$#" -gt 0 ]; do
        PASSTHROUGH_ARGS+=("$1")
        shift
      done
      ;;
    *)
      PASSTHROUGH_ARGS+=("$1")
      shift
      ;;
  esac
done

ensure_lab_image() {
  echo "🐳 Construyendo/verificando imagen endurecida non-root (${LAB_IMAGE})..."
  docker build --target test -t "${LAB_IMAGE}" "${REPO_ROOT}" >/dev/null
}

resolve_host_env_file() {
  if [ -n "${ENV_FILE_ARG}" ]; then
    if [ ! -f "${ENV_FILE_ARG}" ]; then
      echo "ERROR: Archivo .env no encontrado: ${ENV_FILE_ARG}" >&2
      exit 1
    fi
    realpath "${ENV_FILE_ARG}"
    return 0
  fi
  if [ -f "${REPO_ROOT}/lab/.env" ]; then
    printf '%s\n' "${REPO_ROOT}/lab/.env"
    return 0
  fi
  if [ -f "${REPO_ROOT}/.env" ]; then
    printf '%s\n' "${REPO_ROOT}/.env"
    return 0
  fi
  printf '\n'
}

warn_if_env_perms_open() {
  local target_file="$1"
  [ -f "${target_file}" ] || return 0
  local perms=""
  perms="$(stat -c '%a' "${target_file}" 2>/dev/null || true)"
  if [ -n "${perms}" ] && [ "${perms}" != "600" ] && [ "${perms}" != "400" ]; then
    echo "⚠️  Aviso de seguridad: ${target_file} tiene permisos ${perms}; se recomienda: chmod 600 ${target_file}" >&2
  fi
}

run_self_test() {
  ensure_lab_image
  echo "🧪 Ejecutando pruebas unitarias offline del laboratorio (--network none)..."
  docker run --rm --restart=no \
    --network none \
    --read-only \
    --cap-drop=ALL \
    --security-opt=no-new-privileges:true \
    --memory=1g \
    --cpus=2.0 \
    --pids-limit=256 \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=128M \
    -u "${QA_UID}:${QA_GID}" \
    -e HOME=/tmp \
    -e PYTHONDONTWRITEBYTECODE=1 \
    -e PYTHONPATH=/app:/app/src \
    -e PYTEST_ADDOPTS="-o cache_dir=/tmp/pytest-cache" \
    -v "${REPO_ROOT}/src:/app/src:ro" \
    -v "${REPO_ROOT}/tests:/app/tests:ro" \
    -v "${REPO_ROOT}/lab:/app/lab:ro" \
    -v "${REPO_ROOT}/pyproject.toml:/app/pyproject.toml:ro" \
    -w /app \
    "${LAB_IMAGE}" \
    pytest lab/tests --no-cov -v
}

build_common_live_docker_args() {
  local host_env_file="$1"
  mkdir -p "${REPO_ROOT}/lab/reports"
  DOCKER_ARGS=(
    --rm --restart=no
    --read-only
    --cap-drop=ALL
    --security-opt=no-new-privileges:true
    --memory=1g
    --cpus=2.0
    --pids-limit=256
    --tmpfs "/tmp:rw,noexec,nosuid,nodev,size=256M"
    -u "${QA_UID}:${QA_GID}"
    -e HOME=/tmp
    -e TZ="${TZ:-UTC}"
    -e PYTHONDONTWRITEBYTECODE=1
    -e PYTHONPATH=/app:/app/src
    -e PYTEST_ADDOPTS="-o cache_dir=/tmp/pytest-cache"
    -v "${REPO_ROOT}/src:/app/src:ro"
    -v "${REPO_ROOT}/tests:/app/tests:ro"
    -v "${REPO_ROOT}/lab:/app/lab:ro"
    -v "${REPO_ROOT}/lab/reports:/app/lab/reports:rw"
    -v "${REPO_ROOT}/pyproject.toml:/app/pyproject.toml:ro"
    -w /app
  )
  if [ -n "${host_env_file}" ]; then
    warn_if_env_perms_open "${host_env_file}"
    DOCKER_ARGS+=(-v "${host_env_file}:/app/.env:ro")
  fi
  for env_key in ECOFLOW_API_KEY ECOFLOW_API_SECRET ECOFLOW_DEVICE_SN ECOFLOW_REGION; do
    if [ -n "${!env_key:-}" ]; then
      DOCKER_ARGS+=(-e "${env_key}")
    fi
  done
}

run_live_mode() {
  local host_env_file=""
  host_env_file="$(resolve_host_env_file)"
  ensure_lab_image
  build_common_live_docker_args "${host_env_file}"

  echo "🔬 Ejecutando laboratorio pre-publicación en vivo contra EcoFlow real (100% solo lectura)..."
  docker run "${DOCKER_ARGS[@]}" "${LAB_IMAGE}" \
    python -m lab.run_lab ${PASSTHROUGH_ARGS[@]+"${PASSTHROUGH_ARGS[@]}"}

  echo "🔎 Verificando binario instalado ecoflow-cli (--version y --help)..."
  docker run "${DOCKER_ARGS[@]}" "${LAB_IMAGE}" \
    bash -euo pipefail -c 'ecoflow-cli --version && ecoflow-cli --help >/dev/null'

  if [ "${WITH_INTEGRATION}" -eq 1 ]; then
    echo "🧪 Ejecutando suite pytest -m integration --no-cov..."
    docker run "${DOCKER_ARGS[@]}" "${LAB_IMAGE}" \
      pytest -m integration --no-cov -v
  fi
}

run_wheel_smoke_mode() {
  local host_env_file=""
  host_env_file="$(resolve_host_env_file)"
  ensure_lab_image
  mkdir -p "${REPO_ROOT}/dist" "${REPO_ROOT}/lab/reports"

  echo "📦 Construyendo artefacto .whl offline antes de validar con el EcoFlow real..."
  QA_UID="${QA_UID}" QA_GID="${QA_GID}" docker compose --profile build run --rm build

  local wheel_args=(
    --rm --restart=no
    --read-only
    --cap-drop=ALL
    --security-opt=no-new-privileges:true
    --memory=1g
    --cpus=2.0
    --pids-limit=256
    --tmpfs "/tmp:rw,noexec,nosuid,nodev,size=256M"
    -u "${QA_UID}:${QA_GID}"
    -e HOME=/tmp
    -e TZ="${TZ:-UTC}"
    -e PYTHONDONTWRITEBYTECODE=1
    -v "${REPO_ROOT}/lab:/app/lab:ro"
    -v "${REPO_ROOT}/lab/reports:/app/lab/reports:rw"
    -v "${REPO_ROOT}/dist:/app/dist:ro"
    -w /app
  )
  if [ -n "${host_env_file}" ]; then
    warn_if_env_perms_open "${host_env_file}"
    wheel_args+=(-v "${host_env_file}:/app/.env:ro")
  fi
  for env_key in ECOFLOW_API_KEY ECOFLOW_API_SECRET ECOFLOW_DEVICE_SN ECOFLOW_REGION; do
    if [ -n "${!env_key:-}" ]; then
      wheel_args+=(-e "${env_key}")
    fi
  done

  echo "🚀 Instalando el .whl en directorio aislado (/tmp/wheel-site) y ejecutando el laboratorio vivo..."
  docker run "${wheel_args[@]}" "${LAB_IMAGE}" \
    bash -euo pipefail -c '
      wheel_file="$(ls -t /app/dist/ecoflow_reader-*.whl | head -n 1)"
      uv pip install --offline --no-deps --target /tmp/wheel-site "${wheel_file}" >/dev/null
      export PYTHONPATH="/tmp/wheel-site:/app"
      python -c "import pathlib, ecoflow_reader; p = pathlib.Path(ecoflow_reader.__file__); assert str(p).startswith(\"/tmp/wheel-site/\"), p; assert (p.parent / \"py.typed\").is_file(); print(f\"Wheel verificado: {p} (v{ecoflow_reader.__version__})\")"
      python -m ecoflow_reader.cli --version
      python -m ecoflow_reader.cli --help >/dev/null
      python -m lab.run_lab "$@"
    ' _ ${PASSTHROUGH_ARGS[@]+"${PASSTHROUGH_ARGS[@]}"}
}

case "${MODE}" in
  self-test)
    run_self_test
    ;;
  wheel-smoke)
    run_wheel_smoke_mode
    ;;
  live)
    run_live_mode
    ;;
esac
