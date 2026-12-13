# Changelog

Todos los cambios notables de **ecoflow-reader** se documentan en este archivo (formato Keep a Changelog / SemVer).

## [Unreleased]

### Añadido
- Laboratorio de validación pre-publicación en `lab/` (`lab/run_lab.py`, `lab/run_lab.sh`, perfil `lab` en `docker-compose.yml` y auto-pruebas offline en `lab/tests/test_lab.py`) para ejercitar 100% en modo solo lectura (`GET`) todas las funciones públicas de `ecoflow_reader` contra un dispositivo EcoFlow real (contrato público, HMAC con y sin parámetros, `DeviceQuota`, cobertura de los 25 alias, concurrencia thread-safe, casos negativos anti-OOM/firma/SN, `ecoflow-cli` y prueba de humo sobre el `.whl` construido), generando informes sanitizados en `lab/reports/` (ignorado por Git y excluido del `sdist`).

### Planificado (0.3.0 — breaking semver)
- Migrar `EcoFlowClient` de retorno `None` a jerarquía de excepciones tipadas `EcoFlowError` sanitizadas.
- Migrar los 25 campos de telemetría en `models.py` de `default=0` a `| None = None` con actualización atómica de `cli.py`, documentación y pruebas.

## [0.2.0] - 2026-12-13

### Seguridad
- Endurecimiento de `EcoFlowClient`: `allow_redirects=False` para evitar fuga de cabeceras firmadas (`accessKey`/`sign`), validación estricta de `base_url` (`https://` obligatorio + allowlist oficial `OFFICIAL_ECOFLOW_HOSTS` extensible vía `EcoFlowClientConfig`), validación de `path` y `sn`, sanitización/truncado anti-Log Injection (`CWE-117`) ocultando `?sn=`, límite anti-OOM de respuesta HTTP (`<= 2 MB`), deadline total anti-*slow-drip* y generación de `nonce` con CSPRNG (`secrets.randbelow`).
- Reemplazo de `load_dotenv()` global en `cli.py` por lectura selectiva con `dotenv_values()` limitada únicamente a claves `ECOFLOW_*` en el archivo objetivo sin búsqueda ascendente ni mutación de `os.environ`.
- Remediación de infraestructura: `Dockerfile` multi-stage non-root pineado por digest `@sha256:...` con `uv.lock`, `.dockerignore` excluyendo `.env`/`.git`, `docker-compose.yml` endurecido (`read_only`, `cap_drop: [ALL]`, `no-new-privileges`, `network_mode: none` en `test`, perfiles `integration`/`build`/`release`), permisos `0755` y eliminación de `root`/`docker system prune -af` en `limpieza.sh`.
- Fijación de rangos seguros en `pyproject.toml` (`requests>=2.32.3,<3` cerrando CVE-2023-32681 y CVE-2024-35195, `pydantic>=2.10,<3`, `python-dotenv>=1.0.1,<2`, `hatchling>=1.25,<2`).

### Añadido
- Adopción completa de gobernanza QA-11X (tier `standard`: `AGENTS.md`, `.qa-11x.json`, `Makefile`, `docker-compose.qa.yml`, `SECURITY.md`, `ROADMAP.md`, `lefthook.yml`, scripts base y workflow CI en `.github/workflows/ci.yml`), manteniendo la publicación a PyPI exclusivamente desde local con perfiles `build`/`release` en `docker-compose.yml`.
- `EcoFlowClient.from_config(...)`, soporte de context manager (`__enter__`/`__exit__`/`close()`), `requests.Session` thread-safe por hilo sin cookies, reintentos acotados en capa de aplicación con re-firma HMAC por intento y `@typing.overload` en `get_device_quota`.
- Flags `--region {global,eu,us}`, `--env-file` y `--version` en `ecoflow-cli`, más exportación de `__version__` y `logging.NullHandler()` en `ecoflow_reader`.
- Propiedad `PowerOut.dc_usb_watts`, coerción controlada de decimales finitos del firmware en campos enteros y logs `WARNING` estructurados ante valores anómalos de firmware.
- Suite de pruebas reales contra servidor HTTP local (`127.0.0.1`), vectores HMAC-SHA256, 25/25 alias no-cero, pruebas de subproceso CLI, aislamiento de `.env` hostil, `caplog` sin fuga de secretos y contrato Pact V4 de EcoFlow.

### Corregido
- `cli.py` ahora termina con código de salida `1` y mensajes en `stderr` ante cualquier fallo (modo normal y `--raw`), rechaza credenciales vacías/espacios, suma explícitamente los puertos DC/USB modelados sin atribuir pérdidas del inversor AC, filtra tiempos centinela (`5939`/`-5938`) y mueve `logging.basicConfig` dentro de `main()`.
- `client.py` valida en runtime que el payload JSON sea `dict` (eliminando `AttributeError` ante JSON no-objeto), registra `code`/`message` sanitizados cuando `code != "0"`, rechaza `data` vacío o `None` y filtra valores `None` en `_get_qstring`.
- `models.py` almacena copia defensiva `dict(data_dict)` en `raw_data`.
- `.gitignore` corrige `!env.example`, `[tool.hatch.build.targets.wheel]` apunta a `src/ecoflow_reader`, `sdist` excluye scripts/archivos operativos preservando `tests/`, `mypy --strict` incorpora `types-requests` sin `ignore_missing_imports`, y `test_integration.py` aísla la carga de credenciales en una fixture descartando placeholders.

## [0.1.7] - 2026-12-13

### Añadido
- Línea base inicial de `ecoflow-reader` con modelos Pydantic v2, cliente HMAC-SHA256 y CLI básica.
