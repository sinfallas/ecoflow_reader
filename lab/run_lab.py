# SPDX-License-Identifier: GPL-2.0-only
"""Orquestador CLI del laboratorio pre-publicación de ecoflow_reader."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from ecoflow_reader import REGION_BASE_URLS, __version__
from lab.checks_cli import run_cli_checks
from lab.checks_core import run_core_checks
from lab.checks_live import LiveRunOptions, run_live_checks
from lab.config import DEFAULT_REPORT_DIR, LabTarget, build_lab_target
from lab.reporting import (
    LabReport,
    render_console_summary,
    sanitize_report_payload,
    write_report_files,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m lab.run_lab",
        description="Laboratorio pre-publicación para validar ecoflow_reader contra un EcoFlow real.",
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help="Ruta opcional al archivo .env (por defecto busca lab/.env y luego ./.env).",
    )
    parser.add_argument(
        "--region",
        choices=tuple(REGION_BASE_URLS.keys()),
        default=None,
        help="Región oficial EcoFlow (global, eu, us). Sobrescribe ECOFLOW_REGION.",
    )
    parser.add_argument(
        "--probe-regions",
        action="store_true",
        help="Sondea los 3 endpoints regionales oficiales (global, eu, us) en modo solo lectura.",
    )
    parser.add_argument(
        "--skip-negative",
        action="store_true",
        help="Omite pruebas negativas en vivo (SN inválido, secreto inválido, corte anti-OOM).",
    )
    parser.add_argument(
        "--skip-cli",
        action="store_true",
        help="Omite la batería de pruebas de ecoflow-cli.",
    )
    parser.add_argument(
        "--report-dir",
        default=str(DEFAULT_REPORT_DIR),
        help="Directorio donde escribir los informes sanitizados JSON y Markdown.",
    )
    parser.add_argument(
        "--no-report",
        action="store_true",
        help="No persiste archivos de reporte en disco.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Imprime el informe sanitizado en formato JSON por stdout.",
    )
    return parser


def execute_lab_suite(
    target: LabTarget,
    *,
    live_options: LiveRunOptions | None = None,
    include_cli: bool = True,
) -> LabReport:
    """Ejecuta las suites core, live y cli devolviendo un LabReport estructurado."""
    results = run_core_checks(target)
    results.extend(run_live_checks(target, options=live_options))
    if include_cli:
        results.extend(run_cli_checks(target))
    generated_at = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return LabReport(
        generated_at=generated_at,
        package_version=__version__,
        region=target.region,
        base_url=target.base_url,
        masked_sn=target.masked_sn,
        results=tuple(results),
    )


def _emit_output(report: LabReport, target: LabTarget, as_json: bool) -> None:
    if as_json:
        sanitized = sanitize_report_payload(report.to_dict(), target.secrets_to_redact)
        print(json.dumps(sanitized, indent=2, ensure_ascii=False))
        return
    print(render_console_summary(report))


def _persist_if_requested(report: LabReport, target: LabTarget, args: argparse.Namespace) -> None:
    if args.no_report:
        return
    json_path, md_path = write_report_files(report, Path(args.report_dir), target.secrets_to_redact)
    if not args.json:
        print(f"Informes sanitizados guardados en: {md_path} y {json_path}")


def run_lab_cli(argv: Sequence[str] | None = None, repo_root: Path | None = None) -> int:
    """Punto de entrada programático del laboratorio (retorna 0 si GO, 1 si NO_GO/error)."""
    args = _build_parser().parse_args(argv)
    root = repo_root if repo_root is not None else Path.cwd()
    try:
        target = build_lab_target(env_file=args.env_file, region_override=args.region, repo_root=root)
    except ValueError as exc:
        print(f"ERROR DE CONFIGURACIÓN DEL LABORATORIO: {exc}", file=sys.stderr)
        return 1

    live_opts = LiveRunOptions(probe_all_regions=args.probe_regions, skip_negative=args.skip_negative)
    report = execute_lab_suite(target, live_options=live_opts, include_cli=not args.skip_cli)
    _persist_if_requested(report, target, args)
    _emit_output(report, target, as_json=args.json)
    return 0 if report.verdict == "GO" else 1


def main() -> None:
    """Ejecuta el laboratorio desde línea de comandos."""
    sys.exit(run_lab_cli())


if __name__ == "__main__":
    main()
