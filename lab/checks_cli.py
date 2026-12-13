# SPDX-License-Identifier: GPL-2.0-only
"""Verificaciones del CLI (ecoflow-cli / run_cli) en vivo y aislamiento de entorno."""

from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import tempfile
import time
from collections.abc import Iterator
from importlib.metadata import entry_points
from pathlib import Path

from ecoflow_reader import __version__
from ecoflow_reader.cli import ALLOWED_ENV_KEYS, ClientFactory, run_cli
from ecoflow_reader.client import EcoFlowClient
from lab.config import LabTarget
from lab.reporting import RESULT_FAIL, RESULT_OK, CheckResult, CheckStatus

_CATEGORY = "cli"
_EXPECTED_CLI_HEADERS: tuple[str, ...] = (
    "=== ESTADO DEL EQUIPO ECOFLOW ===",
    "--- ENTRADA DE ENERGÍA ---",
    "--- SALIDA DE ENERGÍA ---",
    "Batería:",
)


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000.0


def _build_optional_factory(target: LabTarget) -> ClientFactory | None:
    """Devuelve None en modo real (usa fábrica real de cli.py) y factory local en self-tests."""
    if not target.allow_insecure_http and target.allowed_hosts is None:
        return None

    def _local_factory(api_key: str, api_secret: str, _base_url: str) -> EcoFlowClient:
        return EcoFlowClient.from_config(api_key, api_secret, target.make_client_config(max_retries=0))

    return _local_factory


@contextlib.contextmanager
def _isolated_ecoflow_env() -> Iterator[dict[str, str | None]]:
    """Limpia temporalmente variables ECOFLOW_* de os.environ y las restaura en finally."""
    saved = {key: os.environ.pop(key, None) for key in ALLOWED_ENV_KEYS}
    try:
        yield saved
    finally:
        for key in ALLOWED_ENV_KEYS:
            os.environ.pop(key, None)
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value


@contextlib.contextmanager
def _temporary_env_file(target: LabTarget) -> Iterator[Path]:
    """Escribe un archivo .env efímero 0600 dentro de un directorio temporal."""
    with tempfile.TemporaryDirectory(prefix="ecoflow-lab-") as tmp_dir:
        env_path = Path(tmp_dir) / ".env"
        content = (
            f'ECOFLOW_API_KEY="{target.api_key}"\n'
            f'ECOFLOW_API_SECRET="{target.api_secret}"\n'
            f'ECOFLOW_DEVICE_SN="{target.sn}"\n'
            f'ECOFLOW_REGION="{target.region}"\n'
        )
        env_path.write_text(content, encoding="utf-8")
        env_path.chmod(0o600)
        yield env_path


def _run_argparse_flag(flag: str) -> tuple[bool, str]:
    stdout_buf = io.StringIO()
    with contextlib.redirect_stdout(stdout_buf):
        try:
            run_cli([flag])
        except SystemExit as exc:
            return exc.code == 0, stdout_buf.getvalue()
    return False, stdout_buf.getvalue()


def _status_for(ok: bool) -> CheckStatus:
    return RESULT_OK if ok else RESULT_FAIL


def check_cli_metadata_and_flags() -> CheckResult:
    """Valida el entrypoint ecoflow-cli, --version, --help y no mutación del root logger."""
    started = time.perf_counter()
    handlers_before = list(logging.getLogger().handlers)
    has_entrypoint = any(ep.name == "ecoflow-cli" for ep in entry_points(group="console_scripts"))
    ver_ok, ver_out = _run_argparse_flag("--version")
    help_ok, help_out = _run_argparse_flag("--help")
    logger_untouched = logging.getLogger().handlers == handlers_before
    ok = all((ver_ok, __version__ in ver_out, help_ok, "--raw" in help_out, logger_untouched))
    summary = (
        f"CLI --version (v{__version__}), --help y logger OK (entrypoint registrado={has_entrypoint})."
        if ok
        else "Fallo en --version, --help o mutación inesperada del root logger."
    )
    return CheckResult(
        check_id="CLI-01",
        category=_CATEGORY,
        title="Entrypoint ecoflow-cli, --version, --help y root logger",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"entrypoint_registered": has_entrypoint, "logger_untouched": logger_untouched},
    )


def check_cli_formatted_live(target: LabTarget) -> CheckResult:
    """Ejecuta run_cli con --env-file y --region en vivo verificando salida y aislamiento."""
    started = time.perf_counter()
    stdout_buf = io.StringIO()
    factory = _build_optional_factory(target)
    with _isolated_ecoflow_env(), _temporary_env_file(target) as env_path:
        with contextlib.redirect_stdout(stdout_buf):
            code = run_cli(["--env-file", str(env_path), "--region", target.region], client_factory=factory)
        env_untouched = all(key not in os.environ for key in ALLOWED_ENV_KEYS)
    output = stdout_buf.getvalue()
    headers_ok = all(header in output for header in _EXPECTED_CLI_HEADERS)
    no_secret_leak = all(secret not in output for secret in target.secrets_to_redact)
    ok = all((code == 0, headers_ok, env_untouched, no_secret_leak))
    summary = (
        "run_cli formateado OK (exit=0, secciones completas, os.environ intacto, 0 secretos en stdout)."
        if ok
        else f"Fallo en run_cli formateado (exit={code}, headers={headers_ok}, env={env_untouched})."
    )
    return CheckResult(
        check_id="CLI-02",
        category=_CATEGORY,
        title="CLI modo resumen formateado en vivo (--env-file + --region)",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={
            "exit_code": code,
            "headers_ok": headers_ok,
            "env_untouched": env_untouched,
            "no_secret_leak": no_secret_leak,
        },
    )


def _extract_raw_cli_keys(output: str) -> tuple[bool, int]:
    parsed = _safe_parse_json_dict(output)
    if parsed is None or parsed.get("code") != "0":
        return False, 0
    data = parsed.get("data")
    if not isinstance(data, dict):
        return False, 0
    return True, len(data)


def check_cli_raw_live(target: LabTarget) -> CheckResult:
    """Ejecuta run_cli --raw en vivo verificando JSON válido y ausencia de API key/secret."""
    started = time.perf_counter()
    stdout_buf = io.StringIO()
    factory = _build_optional_factory(target)
    with _isolated_ecoflow_env(), _temporary_env_file(target) as env_path:
        with contextlib.redirect_stdout(stdout_buf):
            code = run_cli(["--raw", "--env-file", str(env_path), "--region", target.region], client_factory=factory)
        env_untouched = all(key not in os.environ for key in ALLOWED_ENV_KEYS)
    output = stdout_buf.getvalue()
    valid_json_ok, keys_count = _extract_raw_cli_keys(output)
    no_cred_leak = all((target.api_key not in output, target.api_secret not in output))
    ok = all((code == 0, valid_json_ok, env_untouched, no_cred_leak))
    summary = (
        f"run_cli --raw OK (exit=0, JSON válido con {keys_count} claves, 0 credenciales expuestas)."
        if ok
        else f"Fallo en run_cli --raw (exit={code}, json_ok={valid_json_ok}, env={env_untouched})."
    )
    return CheckResult(
        check_id="CLI-03",
        category=_CATEGORY,
        title="CLI modo JSON crudo en vivo (--raw)",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"exit_code": code, "keys_count": keys_count},
    )


def _safe_parse_json_dict(raw_text: str) -> dict[str, object] | None:
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def check_cli_missing_env_error() -> CheckResult:
    """Valida que run_cli aborte con código 1 ante un --env-file inexistente sin entorno."""
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="ecoflow-lab-missing-") as tmp_dir, _isolated_ecoflow_env():
        missing_file = Path(tmp_dir) / "does-not-exist.env"
        code = run_cli(["--env-file", str(missing_file)])
    ok = code == 1
    summary = (
        "run_cli devolvió exit=1 limpiamente ante archivo .env ausente."
        if ok
        else f"Código de salida inesperado ante .env ausente: {code}."
    )
    return CheckResult(
        check_id="CLI-04",
        category=_CATEGORY,
        title="CLI manejo de error ante credenciales faltantes (exit=1)",
        status=RESULT_OK if ok else RESULT_FAIL,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"exit_code": code},
    )


def run_cli_checks(target: LabTarget) -> list[CheckResult]:
    """Ejecuta toda la suite de validación CLI del laboratorio."""
    return [
        check_cli_metadata_and_flags(),
        check_cli_formatted_live(target),
        check_cli_raw_live(target),
        check_cli_missing_env_error(),
    ]
