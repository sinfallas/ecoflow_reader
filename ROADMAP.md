# 🗺️ Hoja de Ruta Viva — ecoflow-reader

> **Política Patrón A (Roadmap Vivo):** conserva únicamente hitos en curso o planificados. Al cerrar un hito al `100%`, resume los cambios orientados al usuario bajo `## [Unreleased]` en [`CHANGELOG.md`](CHANGELOG.md) y retíralo de este archivo (`verify_roadmap_consistency.py --graduate <N> --apply`).

| Hito | Alcance | Prioridad | Estado | Progreso |
| :--- | :--- | :--- | :--- | :--- |
| **Hito 2** | Release `0.2.0` (breaking semver: excepciones `EcoFlowError` y campos opcionales `None`) | Alta | ⏳ Pendiente | `0%` |

## Hito 2: Release `0.2.0` (breaking semver atómico)
- [ ] Introducir jerarquía de excepciones tipadas `EcoFlowError` (`EcoFlowTransportError`, `EcoFlowHTTPError`, `EcoFlowAPIError`, `EcoFlowValidationError`) con mensajes sanitizados.
- [ ] Migrar los 25 campos de telemetría en `models.py` de `default=0` a `| None = None` (`bool | None` en interruptores) con actualización coordinada de `cli.py`, `README.md`, `TESTING.md` y tests.
- [ ] Evaluar soporte opcional de `--base-url` (sin lectura desde `.env`) y `--redact` opt-in según decisiones humanas sobre `DISC-01` y `DISC-02`.
