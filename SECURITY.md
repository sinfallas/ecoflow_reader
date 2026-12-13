# 🔒 Política de Seguridad — ecoflow-reader

## Versiones Soportadas

| Versión | Soportada |
| :--- | :--- |
| `0.2.0` | ✅ Sí |
| `<= 0.1.7` | ❌ No (actualizar a `>= 0.2.0`) |

## Controles Activos (QA-11X / DISA STIG V6R5 / OWASP ASVS 5.0)
- **Transporte y autenticación HMAC:** `allow_redirects=False`, validación `https://` y allowlist oficial extensible (`OFFICIAL_ECOFLOW_HOSTS`), reintentos en capa de aplicación con re-firma HMAC por intento y `nonce` vía CSPRNG (`secrets`), límite de respuesta `<= 2 MB` y deadline anti-*slow-drip*.
- **Aislamiento de secretos y entorno:** Lectura selectiva `dotenv_values()` limitada a `ECOFLOW_*` (sin mutar `os.environ`), segregación de `UV_PUBLISH_TOKEN` fuera de `.env` (variable efímera de shell o `.env.publish` `0600` solo para publicación local con `--profile release`), cero secretos en repositorio (`SEC-10`, escaneo pre-commit) y sanitización anti-Log Injection (`CWE-117`).
- **Contenedores efímeros sin privilegios (`Rule Zero`):** `Dockerfile` multi-stage non-root pineado por digest `@sha256:...` + `uv.lock`, `cap_drop: [ALL]`, `no-new-privileges:true`, `read_only: true` y `network_mode: none` en pruebas unitarias.
- **Certificación pre-commit (`QA-GIT-GATE-01`):** `ruff` (incluyendo regla `S`), `mypy --strict`, `radon`, `bandit`, `pip-audit` y `certify_11x_gate`.

## Reporte de Vulnerabilidades
Reporta vulnerabilidades de forma privada al equipo responsable (`@sinfallas`) antes de abrir incidencias públicas.
