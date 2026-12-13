# Estrategia de Pruebas (Testing — QA-11X)

En `ecoflow_reader` todas las pruebas, linters y auditorías estáticas se ejecutan dentro de contenedores Docker efímeros sin privilegios (`Rule Zero`), garantizando reproducibilidad determinista desde `uv.lock` y cero contaminación del sistema anfitrión.

## 1. Arquitectura de Pruebas

### A. Pruebas Unitarias y de Cable Local (`-m "not integration"`)
- **Propósito:** Validar de forma hermética y 100% offline (`--network none`) el cliente HTTP firmado con HMAC-SHA256, los 25 alias de `models.py`, el CLI (`ecoflow-cli`), la seguridad de transporte y los contratos Pact V4.
- **Sin sobre-mocking:** Las pruebas de cliente y CLI (`tests/test_client.py`, `tests/test_cli.py`) ejecutan tráfico HTTP real contra un servidor `ThreadingHTTPServer` efímero en `127.0.0.1`, verificando:
  - Vectores criptográficos HMAC-SHA256 deterministas y orden de parámetros `_get_qstring` en el cable.
  - Bloqueo real de redirecciones `302` (`allow_redirects=False`) sin fuga de cabeceras `accessKey`/`sign`.
  - Errores HTTP reales (`raise_for_status`), sanitización anti-Log Injection (`CWE-117`), truncado y aserciones `caplog` verificando ausencia de secretos y `sn`.
  - Reintentos en capa de aplicación ante `429`/`503` regenerando firmas HMAC frescas por intento.
  - Protección anti-OOM (`max_response_bytes`), deadline total anti-*slow-drip*, cortes de socket y concurrencia con `ThreadPoolExecutor`.
  - Validación de subproceso real (`--help`, `--version`, flags inválidos, `exit 1` + `stderr` y aislamiento ante `.env` hostil).
- **Aislamiento garantizado:** `tests/conftest.py` limpia automáticamente las variables `ECOFLOW_*` y `UV_PUBLISH_TOKEN` del entorno en cada prueba unitaria, y `tests/test_integration.py` no ejecuta `load_dotenv()` en tiempo de importación.

### B. Pruebas de Integración Viva (`-m integration`)
- **Propósito:** Validar la comunicación real contra la API de producción de EcoFlow sobre una única respuesta viva, comprobando que `data` no está vacío, que existe coincidencia con los alias mapeados en `DeviceQuota` y que el modelo parsea correctamente el payload real.
- **Requisitos:** Credenciales reales (nunca los placeholders de `env.example`) y ejecución explícita bajo el perfil `integration`.

### C. Laboratorio Pre-Publicación con EcoFlow Real (`lab/`)
- **Propósito:** Validar antes de publicar en PyPI la batería completa de funciones públicas (`EcoFlowClient`, `EcoFlowClientConfig`, `DeviceQuota`, cobertura de los 25 alias, concurrencia, controles negativos y `ecoflow-cli`) en modo 100% solo lectura (`GET`) contra un dispositivo EcoFlow real, generando informes sanitizados en `lab/reports/`.
- **Ejecución endurecida (Docker non-root):**
  - `./lab/run_lab.sh` (batería viva completa)
  - `./lab/run_lab.sh --wheel-smoke` (construye el `.whl` y valida el laboratorio usando el paquete instalado)
  - `./lab/run_lab.sh --self-test` (auto-pruebas offline del laboratorio con `--network none`)
  - `docker compose --profile lab run --rm lab` (atajo Compose)

## 2. Puertas de Calidad (QA-11X)

- **Lint, Formato y Seguridad:** `ruff check` + `ruff format --check` sobre `src/` y `tests/` (reglas `E`, `F`, `I`, `S`, `B`, `UP`, `C90`, `PLR`), `bandit -c pyproject.toml -r src/` y `pip-audit`.
- **Tipado Estricto:** `mypy --strict` sobre `src/` y `tests/` con `python_version = "3.10"`, `types-requests` instalado y sin `ignore_missing_imports`.
- **Complejidad:** `radon cc --min B src/` (`CC <= 5`, Grado A) y `radon mi --min B src/` (`MI >= A`).
- **Cobertura:** `>= 95%` de cobertura de líneas y ramas (`--cov-branch --cov-fail-under=95`) exigida en `make qa-unit`, `tox` y CI (desactivada con `--no-cov` en pruebas de integración).
- **Matriz Multi-Versión y Humo `.whl`:** GitHub Actions (`.github/workflows/ci.yml`) ejecuta lint, `shellcheck`, matriz Python `3.10–3.14` y prueba de humo instalando el `.whl` construido en un entorno virtual limpio.

## 3. Comandos de Ejecución (Docker Efímero)

### A. Pipeline QA-11X Completo Local (`Makefile` + `docker-compose.qa.yml`)
```bash
# Lint + mypy --strict (src y tests) + radon + bandit + pip-audit
make qa-lint

# Pruebas unitarias offline con cobertura >= 95% (líneas y ramas)
make qa-unit

# Paridad 1:1 con CI (lint + unit)
make qa-ci

# Certificación pre-commit 11X y limpieza segura de cachés
make certify
make clean
```

### B. Contenedor Hermético de Desarrollo (`docker-compose.yml`)
```bash
# Construir imagen endurecida desde uv.lock y correr pruebas unitarias sin red
docker compose run --rm test

# Ejecutar solo pruebas de integración viva (requiere .env real)
docker compose --profile integration run --rm integration

# Construir artefactos sdist y wheel sin publicar
docker compose --profile build run --rm build
```

### C. Matriz Multi-Versión Local con `tox`
```bash
UV_PYTHON_DOWNLOADS=automatic tox
```
