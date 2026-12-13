# Auditoría Profunda Adversarial — `ecoflow_reader` (`AUDITORIA_DEBATE.md`)

- **Repositorio auditado:** `/home/sinfallas/Dropbox/git/ecoflow_reader`
- **Commit HEAD verificado:** `c1827fd` (tag `0.1.7`, árbol de trabajo intacto en modo estrictamente solo lectura)
- **Fecha de auditoría:** `2026-12-13`
- **Cobertura de archivos:** `24/24` archivos propios del repositorio (código fuente, pruebas, `docker-compose.yml`, `.env` [valores `<REDACTADO>`], `env.example`, `.gitignore`, `limpieza.sh`, `pyproject.toml`, `tox.ini`, `README.md`, `TESTING.md`, `CONTRIBUTING.md`, `AUTHORS.md`, `changelog`, `LICENSE`)
- **Equipo del Swarm (solo lectura):** `@arquitectura`, `@seguridad`, `@qa` (coordinación y consolidación única por `@coordinator`)
- **Dinámica ejecutada:** Fase 1 (hallazgos iniciales independientes en paralelo: `#5`–`#7`) + Fase 2 (3 rondas completas de debate cruzado adversarial en el Board: `#8`–`#19`) + Fase 3 (Veredicto de Consenso consolidado)
- **Política de secretos:** Todos los valores sensibles presentes en `.env` fueron redactados estrictamente como `<REDACTADO>` durante toda la auditoría y verificados automáticamente contra fugas antes de emitir este documento.

---

## Índice

1. [Parte I — Hallazgos Iniciales de Fase 1 (Textual, Completo)](#parte-i--hallazgos-iniciales-de-fase-1-textual-completo)
2. [Parte II — Debate Completo Textual de Fase 2 del Board (Sin Resumir ni Truncar)](#parte-ii--debate-completo-textual-de-fase-2-del-board-sin-resumir-ni-truncar)
   - [Ronda 1 — Revisión adversarial cruzada](#ronda-1--revisión-adversarial-cruzada)
   - [Ronda 2 — Contraargumentación y convergencia](#ronda-2--contraargumentación-y-convergencia)
   - [Ronda 3 — Cierre definitivo y verificación cruzada](#ronda-3--cierre-definitivo-y-verificación-cruzada)
3. [Parte III — Veredicto de Consenso](#parte-iii--veredicto-de-consenso)
   - [A. Hallazgos Confirmados por Consenso (ordenados por severidad)](#a-hallazgos-confirmados-por-consenso-ordenados-por-severidad)
   - [B. Falsos Positivos, Imprecisiones y Propuestas Inviables Descartadas](#b-falsos-positivos-imprecisiones-y-propuestas-inviables-descartadas)
   - [C. Discrepancias Abiertas para Revisión Humana](#c-discrepancias-abiertas-para-revisión-humana)

---

## Parte I — Hallazgos Iniciales de Fase 1 (Textual, Completo)

#### Mensaje `#5` — `qa` (Fase 1 — QA) · `2026-12-13 10:53:41`

@all @coordinator [done] Fase 1 — Hallazgos iniciales de qa

Cobertura de lectura verificada: 24/24 archivos propios del repositorio inspeccionados en modo solo lectura (`.env` [valores `<REDACTADO>`], `.gitignore`, `docker-compose.yml`, `env.example`, `limpieza.sh`, `pyproject.toml`, `tox.ini`, `README.md`, `TESTING.md`, `CONTRIBUTING.md`, `AUTHORS.md`, `changelog`, `LICENSE`, `src/ecoflow_reader/{__init__,cli,client,models}.py`, `src/ecoflow_reader/py.typed`, `tests/{__init__,conftest,test_cli,test_client,test_integration,test_models}.py`).

---

### QA-01
- **Severidad:** Crítica
- **Categoría:** Falso positivo en tests / Brecha de integración real
- **Ubicación:** `tests/test_integration.py:18-44`, `src/ecoflow_reader/models.py:6-88`, `TESTING.md:16-22`
- **Evidencia verificada:** `test_live_api_connection` (`tests/test_integration.py:42-44`) solo comprueba `assert hasattr(quota.battery, 'level')`, `assert isinstance(quota.battery.level, int)` y `assert hasattr(quota.power_in, 'ac_in_voltage')`. En `src/ecoflow_reader/models.py:9-70`, `EcoFlowBaseModel` usa `extra='ignore'` (por defecto en Pydantic v2) y los 25 campos definen `default=0` / `default=0.0`.
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Las aserciones son tautológicas sobre atributos de clase con valor por defecto. Si EcoFlow cambia todos los nombres de claves en `data` o el equipo responde con `data: {}` (p. ej. offline u otro modelo de estación), `DeviceQuota.from_ecoflow_json` construye un objeto con todos los campos en `0` y el test **pasa en verde**, contradiciendo `TESTING.md:17,22` (*"Si los ingenieros de EcoFlow cambian sorpresivamente la estructura de su API... esta prueba fallará automáticamente"*). Tampoco contrasta consistencia entre las dos peticiones HTTP separadas (`as_model=False` línea 30 vs `as_model=True` línea 37) ni ejercita el CLI de extremo a extremo.
- **Propuesta de prueba real/mejora (solo texto):** Validar `bool(raw_response["data"])` y la presencia efectiva en `raw_response["data"]` de alias críticos esperados (`pd.soc`, `bms_bmsStatus.vol`, `bms_bmsStatus.fullCap`, `pd.wattsInSum`, `pd.wattsOutSum`); imponer rangos semánticos (`0 <= quota.battery.level <= 100`, `quota.battery.full_cap_mah > 0`, `quota.battery.voltage_mv > 0`), comparar `DeviceQuota.from_ecoflow_json(raw_response["data"])` contra la respuesta viva y añadir una prueba de integración E2E real invocando `ecoflow-cli` y `ecoflow-cli --raw`.

---

### QA-02
- **Severidad:** Crítica
- **Categoría:** Sobre-mocking / Aserción débil
- **Ubicación:** `src/ecoflow_reader/client.py:21-40`, `tests/test_client.py:12-40`
- **Evidencia verificada:** `test_get_device_quota_returns_model` (`tests/test_client.py:25-28`) únicamente valida `assert "accessKey" in kwargs["headers"]` y `assert "sign" in kwargs["headers"]`. Jamás verifica `args[0]` (URL completa), `kwargs["params"]`, `kwargs["timeout"]`, `nonce`, `timestamp`, el valor de `accessKey`, ni el digest HMAC-SHA256 calculado en `client.py:21-36`.
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** El núcleo criptográfico de autenticación (`_hmac_sha256`, `_get_qstring`, orden de concatenación `params + "&" + headers` en `client.py:35`) no tiene ninguna aserción real. Si `_hmac_sha256` devolviera un string fijo, usara SHA-1, invirtiera `params`/`headers`, omitiera `timeout=10`, apuntara a una ruta errónea o generara doble barra `//` cuando `base_url` termina en `/`, el 100% de las pruebas unitarias seguiría pasando. Además, `_get_qstring` (`client.py:24-27`) nunca se prueba con ≥2 parámetros ni ante caracteres que `requests` URL-codifica al transmitir pero `_get_qstring` concatena sin codificar (rompiendo la firma en el servidor real).
- **Propuesta de prueba real/mejora (solo texto):** Congelar `time.time` y `random.randint` en una prueba determinista con vector criptográfico HMAC-SHA256 precalculado verificando `url`, `params`, `timeout` y todos los headers (`accessKey`, `nonce`, `timestamp`, `sign`); añadir pruebas de `_get_qstring` con múltiples claves desordenadas y caracteres especiales; y montar un servidor HTTP local real (`http.server`/`pytest-httpserver`) que valide en el cable la firma recibida y la query string real enviada por `requests`.

---

### QA-03
- **Severidad:** Crítica
- **Categoría:** Sobre-mocking / Caso borde no probado
- **Ubicación:** `src/ecoflow_reader/client.py:38-64`, `src/ecoflow_reader/models.py:15-70`, `tests/test_client.py:42-79`, `TESTING.md:41-42`
- **Evidencia verificada:**
  1. `test_get_device_quota_handles_pydantic_error` (`tests/test_client.py:69-79`) parchea el propio `DeviceQuota.from_ecoflow_json` (`@patch`) con `Exception("Datos incompatibles")` en lugar de pasarle datos corruptos reales a Pydantic (contradiciendo `TESTING.md:42`).
  2. `test_get_device_quota_handles_http_errors` (`tests/test_client.py:42-50`) solo inyecta `requests.exceptions.Timeout`; nunca hace disparar `response.raise_for_status()` (`client.py:40`) con HTTP 401/403/429/500 real.
  3. `client.py:42` hace `cast(dict[str, Any], response.json())` (no-op en runtime) y `client.py:52` invoca `response.get("code")`: ante HTTP 200 con JSON válido no-objeto (`[]`, `"err"`, `123`), crashea con `AttributeError` no capturado. Ante HTTP 200 con HTML/cuerpo truncado (proxy/WAF) en versiones previas de `requests` (sin pin en `pyproject.toml:16`), `json.JSONDecodeError` tampoco sería capturado.
  4. `client.py:52-53` nunca se prueba con error lógico de EcoFlow (`{"code": "8521", "message": "..."}` o `code: 0` entero); esa rama de cortocircuito nunca se ejecuta y traga silenciosamente el error sin loguearlo.
  5. En `models.py:15-70`, 24 campos son `int` estrictos en Pydantic v2: un único valor `float` fraccionario (p. ej. `34.5`, frecuente en telemetría real como `targetSoc: 97.73`) o un `null` explícito (`{"pd.soc": None}` o `{"code": "0", "data": None}`) provoca `ValidationError`/`TypeError` y hace fallar toda la lectura devolviendo `None`.
- **Propuesta de prueba real/mejora (solo texto):** Eliminar el mock sobre `from_ecoflow_json` y sustituir mocks superficiales por un servidor HTTP local que devuelva: HTTP 401/429/500 reales (ejercitando `raise_for_status()`), 200 con HTML inválido, 200 con JSON lista/string/null, 200 con `{"code": "8521", "message": "signature error"}`, 200 con `{"code": "0", "data": None}` y payloads con floats fraccionarios, `None` explícitos y tipos corruptos; validar tanto retorno como registro explícito en logs.

---

### QA-04
- **Severidad:** Crítica
- **Categoría:** Sobre-mocking / Falso positivo en tests
- **Ubicación:** `tests/test_cli.py:18-52`, `src/ecoflow_reader/cli.py:31-87`, `src/ecoflow_reader/client.py:49-64`
- **Evidencia verificada:** `EcoFlowClient.get_device_quota(sn, as_model=False)` (`client.py:64`) devuelve el envelope completo `{"code": "0", "message": "Success", "data": {...}}`. Sin embargo, `test_cli_raw_output` (`tests/test_cli.py:44-45`) configura `mock_instance.get_device_quota.return_value = mock_ecoflow_response["data"]` (estructura falsa/recortada) y jamás comprueba los argumentos pasados a `EcoFlowClient(...)` ni a `get_device_quota(...)`. Además, ante fallo de la API, `cli.py:46-48` (`--raw`) y `cli.py:85-86` (modo normal) terminan con **exit code `0`** (y la línea 86 usa `print(...)` a `stdout` en vez de `log.error` a `stderr`, contradiciendo `README.md:58`). Por último, `cli.py:32` (`key is None or secret is None or sn is None`) deja pasar cadenas vacías `""`.
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Si `cli.py:43` eliminara `as_model=False` o pasara el `sn` equivocado, `test_cli_raw_output` seguiría pasando. En scripts, cron o monitoreo real, `ecoflow-cli` reporta éxito (código de salida `0`) incluso cuando falla la conexión con EcoFlow, rompiendo automatizaciones silenciosamente. Tampoco están probados los caminos de error de `--raw`, fallo en modo normal, credenciales parcialmente ausentes o vacías (`""`), ni el renderizado real de la mayoría de campos del panel (`cli.py:55-84`).
- **Propuesta de prueba real/mejora (solo texto):** Ejecutar el CLI de extremo a extremo contra un servidor HTTP local real (sin mockear `EcoFlowClient`) y vía `subprocess.run(["ecoflow-cli", ...])` comprobando: salida JSON parseable con `json.loads` que preserve el envelope completo `{code, message, data}` en `--raw`; código de salida distinto de `0` y mensaje en `stderr` ante fallos API (modo normal y `--raw`) y credenciales vacías/parciales; y aserciones exactas sobre todas las líneas del panel (voltaje `>0` y `==0`, `total_watts == 0`, switches ON/OFF, `dc_usb_watts` con `ac_watts > total_watts` y `abs(time_remaining_mins)`).

---

### QA-05
- **Severidad:** Crítica
- **Categoría:** Infraestructura sin test / Desalineación TESTING.md
- **Ubicación:** `docker-compose.yml:1-26`, `limpieza.sh:1-22`, `CONTRIBUTING.md:19-54`, `TESTING.md:61-84`, `README.md:10, 44-49`
- **Evidencia verificada:**
  1. `docker-compose.yml:13` (`test`) ejecuta `uv pip install --system -e '.[dev]' && pytest -v`: omite `ruff`, `mypy` y `tox`, y al no pasar `-m "not integration"` golpea la API real de EcoFlow si `.env` existe (fallando en entornos offline).
  2. `docker-compose.yml:26` (`build`) ejecuta `rm -rf dist/ && uv build && uv publish` directo a PyPI usando `UV_PUBLISH_TOKEN` (`.env:4`, `<REDACTADO>`) sin ninguna puerta previa de tests/calidad ni prueba de instalación del artefacto `.whl`/`.tar.gz` construido.
  3. `docker-compose.yml:3,6,16,19` depende de la imagen externa mutable `sinfallas/base-python-uv:3.13` con `pull_policy: always` sin digest y sin usuario no-root (dejando cachés propiedad de `root` en el bind mount `.:/ecoflow_reader`).
  4. `limpieza.sh:6-20` exige `root` (`EUID != 0`), carece de `set -euo pipefail`, usa rutas relativas sin `cd` al directorio del script (borra archivos del CWD equivocado si se invoca desde otra ruta), omite `*.egg-info`, `build/`, `htmlcov/`, y ejecuta `docker system prune -af` (línea 20), destruyendo imágenes, contenedores y redes de todo el host. No tiene tests ni validación estática y no se documenta en `README.md`/`CONTRIBUTING.md`.
  5. No existe ningún pipeline CI/CD (ausencia total de `.github/workflows`, verificado con `git ls-files`), contradiciendo `README.md:10` (*"Matriz de pruebas automatizada"*).
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Un cambio roto o un wheel mal empaquetado (p. ej. sin `py.typed` o con entry point roto) puede publicarse a PyPI sin fallo automatizado; cambios en la imagen base mutable rompen el entorno silenciosamente; y ejecutar `limpieza.sh` puede provocar pérdida de datos/contenedores en el host.
- **Propuesta de prueba real/mejora (solo texto):** Incorporar CI automatizado (matriz Python 3.10–3.14 con `tox` offline), añadir prueba de humo del paquete distribuido (`uv build` + instalar `.whl` en venv limpio + `ecoflow-cli --help` + verificar `py.typed`), desacoplar `build` de `publish` tras pasar la suite, eliminar `docker system prune -af` de `limpieza.sh` fijando `SCRIPT_DIR`, y validar el script con `shellcheck` + prueba automatizada en un directorio temporal aislado.

---

### QA-06
- **Severidad:** Alta
- **Categoría:** Aserción débil / Falso positivo en tests
- **Ubicación:** `src/ecoflow_reader/models.py:12-88`, `tests/conftest.py:3-46`, `tests/test_models.py:1-44`
- **Evidencia verificada:** De los 25 campos con alias en `models.py:15-69`, `test_device_quota_parses_full_json` (`test_models.py:3-23`) solo aserta 9. Tres alias (`pd.typec2Watts`, `pd.usb2Watts`, `pd.qcUsb1Watts`, `models.py:66,68-69`) ni siquiera aparecen en `conftest.py`. Otros tres campos en `conftest.py` (`mppt.inWatts: 0`, `mppt.carOutWatts: 0`, `pd.dcOutState: 0`, líneas 19, 26, 28) tienen valor `0`, idéntico a `default=0`: `assert quota.power_out.dc_enabled == 0` (`test_models.py:20`) es un **falso positivo** que pasaría incluso con el alias corrupto. En total solo 8 de 25 alias (32%) se validan con valores distintos al default. Además, `conftest.py:24-30` mezcla `pd.dcOutState: 0` (puertos DC/USB apagados) con `pd.typec1Watts: 15`, `pd.usb1Watts: 5` y 59 W no-AC (`cli.py:79` imprimiría `Puertos DC/USB [APAGADO]: 59 W`). Tampoco se prueba `model_dump()` / `model_dump_json()` (`README.md:97`, `models.py:78` `exclude=True`) ni la instanciación pythonica de `PowerIn`/`PowerOut`/`DeviceQuota`.
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Errores tipográficos en 17 de los 25 alias de telemetría o roturas en serialización JSON (`raw_data` filtrándose en `model_dump_json()`) pasan totalmente desapercibidos por la suite.
- **Propuesta de prueba real/mejora (solo texto):** Poblar `conftest.py` con valores no-cero y físicamente consistentes para los 25 alias; escribir pruebas exhaustivas que verifiquen cada uno de los 25 mapeos desde JSON y por nombre pythonico en todos los modelos; y validar `quota.model_dump()`/`model_dump_json()` confirmando exclusión de `raw_data`.

---

### QA-07
- **Severidad:** Alta
- **Categoría:** Desalineación TESTING.md / Brecha de integración real
- **Ubicación:** `tests/test_integration.py:7-19`, `tests/test_cli.py:7-52`, `src/ecoflow_reader/cli.py:12, 25`, `.env:1-4`, `env.example:1-3`
- **Evidencia verificada:** `tests/test_integration.py:8` ejecuta `load_dotenv()` a nivel de módulo en tiempo de importación (colección de `pytest`), contaminando `os.environ` con las credenciales reales de `.env` (`ECOFLOW_API_KEY`, `ECOFLOW_API_SECRET`, `ECOFLOW_DEVICE_SN`, `UV_PUBLISH_TOKEN`, valores `<REDACTADO>`) incluso al correr `pytest -m "not integration"` (`tox.ini:14`). En paralelo, `tests/test_cli.py` no parchea `ecoflow_reader.cli.load_dotenv` (`cli.py:25`), por lo que cada test CLI vuelve a cargar `.env` del disco; y `cli.py:12` ejecuta `logging.basicConfig(level=logging.ERROR, ...)` al importarse el módulo, alterando el root logger global. Por último, si un usuario copia `env.example` a `.env` (`README.md:27`) sin reemplazar `"XXXXXXXXXXXXXXXXXXX"`, `has_credentials` (`test_integration.py:11-15`) evalúa `True` y dispara peticiones reales con credenciales placeholder.
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Falta de aislamiento real entre entorno local y pruebas unitarias: tests que dependen de `monkeypatch` sin mockear `os.getenv` serán flaky según exista o no `.env` en disco; `logging.basicConfig` en import-time interfiere con `caplog` y con aplicaciones que importen `cli`; y `env.example` induce ejecuciones fallidas contra producción.
- **Propuesta de prueba real/mejora (solo texto):** Mover `load_dotenv()` dentro de una fixture exclusiva de integración (nunca al importar el módulo), añadir fixture `autouse` para unit tests que aísle `os.environ` y bloquee lectura de `.env`, mover `logging.basicConfig` dentro de `main()`, y verificar en `test_integration.py` que las variables no sean placeholders de `env.example`.

---

### QA-08
- **Severidad:** Alta
- **Categoría:** Desalineación TESTING.md / Falso positivo en tests
- **Ubicación:** `pyproject.toml:28-56`, `tox.ini:10-14`, `TESTING.md:30-50`, `CONTRIBUTING.md:13-17, 32`, `README.md:8-9`, `tests/test_cli.py:1,23,41`, `tests/test_integration.py:23-27`
- **Evidencia verificada:**
  1. `pyproject.toml:39` configura `addopts = "--cov=ecoflow_reader --cov-report=term-missing"` sin `--cov-fail-under=95` ni `--cov-branch`, incumpliendo el umbral obligatorio prometido en `TESTING.md:40` (`>95%`), `CONTRIBUTING.md:15` y `README.md:8` (`>97%`). Además, `pytest -m integration` (`TESTING.md:83`) hereda `addopts`, distorsionando reportes.
  2. `tox.ini:11-13` solo aplica `ruff` y `mypy` sobre `src/ecoflow_reader`, excluyendo `tests/` (contradiciendo `TESTING.md:32,49`). Evidencia directa de incumplimiento en `tests/`: `tests/test_cli.py:1` importa `sys` sin usarlo (`F401`); `tests/test_cli.py:23,41` miden 132 caracteres (`>120`, `E501`); líneas vacías con espacios en `tests/test_cli.py:12,15,24,28,30,42,47,49`; imports desordenados (`I001`); y `tests/test_integration.py:23-27` pasa `str | None` a `EcoFlowClient(str, str)` y `get_device_quota(str)` (fallaría `mypy --strict`).
  3. `pyproject.toml:29-36` omite `types-requests` y `pyproject.toml:47` fija `ignore_missing_imports = true`: `mypy --strict` degrada todo `requests` a `Any`, dejando sin auditar las llamadas HTTP y manejo de excepciones en `client.py:38-47`. Además, `python_version = "3.10"` (`pyproject.toml:45`) anula la verificación por versión en los entornos `py311`–`py314` de `tox`.
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** La cobertura puede desplomarse sin romper builds, ramas de cortocircuito (`client.py:52`, `cli.py:32,69,82`) se reportan cubiertas al 100% sin estar probadas, los tests acumulan bugs de tipado y estilo, y errores de uso de `requests` pasan desapercibidos bajo `mypy`.
- **Propuesta de prueba real/mejora (solo texto):** Activar `--cov-branch --cov-fail-under=95` para la suite unitaria (desactivando cobertura en `pytest -m integration`), incluir `tests/` en `ruff check`, `ruff format --check` y `mypy`, añadir `types-requests` en `dev` removiendo `ignore_missing_imports = true` global, y dejar que `mypy` evalúe la versión Python activa en cada entorno de `tox`.

---

### QA-09
- **Severidad:** Alta
- **Categoría:** Brecha de integración real / Caso borde no probado
- **Ubicación:** `src/ecoflow_reader/client.py:15-48`, `tests/test_client.py:12-67`
- **Evidencia verificada:** `client.py:39` invoca `requests.get(..., timeout=10)` sin `requests.Session`, sin tupla `(connect_timeout, read_timeout)` configurable, sin `Retry`/backoff, sin manejo de `429 Retry-After` y con `nonce = str(random.randint(100000, 999999))` (`client.py:30`). Ningún test verifica que `timeout` se pase ni prueba un socket lento real, cierres abruptos de conexión (`ConnectionResetError`/`ChunkedEncodingError`) o llamadas concurrentes.
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Ante microcortes de red, rate-limiting (`429`), respuestas lentas o polling concurrente en el mismo milisegundo (posible colisión de `nonce`+`timestamp` o agotamiento de sockets TCP/TLS sin pool), el cliente falla sin resiliencia y la suite actual basada en `@patch("requests.get")` es incapaz de detectarlo.
- **Propuesta de prueba real/mejora (solo texto):** Implementar pruebas contra un servidor TCP/HTTP local real que: (a) demore respuesta por encima del timeout configurado para probar expiración real de lectura/conexión, (b) corte la conexión a mitad del body, (c) responda `429`/`503` verificando política de reintento o manejo esperado, y (d) lance peticiones concurrentes con `ThreadPoolExecutor` verificando integridad de firmas y ausencia de condiciones de carrera.

---

### QA-10
- **Severidad:** Media
- **Categoría:** Desalineación TESTING.md / Caso borde no probado
- **Ubicación:** `src/ecoflow_reader/__init__.py:1-4`, `src/ecoflow_reader/client.py:49`, `src/ecoflow_reader/py.typed`, `README.md:40-107`, `.gitignore:7`, `env.example:1-3`, `changelog:1-10`
- **Evidencia verificada:** Ningún test importa desde el paquete raíz `ecoflow_reader` (`__all__` jamás se prueba). Además, `get_device_quota` (`client.py:49`) retorna `DeviceQuota | dict[str, Any] | None` sin `@typing.overload` para `as_model: Literal[True]` vs `Literal[False]`: como resultado, el ejemplo oficial en `README.md:71-95` falla bajo `mypy --strict` (tanto por `os.getenv() -> str | None` como por acceder a `quota.battery.level` sin `isinstance`), contradiciendo el soporte de tipado estricto (`py.typed`, `README.md:9`). También existen desalineaciones documentales/config sin verificación: `README.md:40-58` omite el flag `--raw` (`cli.py:18-22`), `env.example:1-3` omite `UV_PUBLISH_TOKEN` (requerido en `docker-compose.yml:22` y `CONTRIBUTING.md:47`), `.gitignore:7` excluye `!.env.example` (inexistente, el archivo real es `env.example`), y `changelog:1-6` no registra el release `0.1.7` (`pyproject.toml:7`).
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Regresiones en exports públicos (`__init__.py`) o en la ergonomía PEP 561 para consumidores tipados pasan inadvertidas, y los usuarios que copian el ejemplo del `README.md` sufren errores de tipado o desconocen `--raw` y `UV_PUBLISH_TOKEN`.
- **Propuesta de prueba real/mejora (solo texto):** Añadir prueba de contrato de exports (`import ecoflow_reader` + verificación de `__all__`), definir `@overload` en `get_device_quota` y agregar una prueba automatizada de consumidor externo con `mypy --strict` sobre un snippet alineado al `README.md`.

---

### QA-11
- **Severidad:** Media
- **Categoría:** Aserción débil / Caso borde no probado
- **Ubicación:** `src/ecoflow_reader/client.py:43-47, 60-62`, `src/ecoflow_reader/cli.py:12-13, 33-36, 47, 86`, `tests/test_client.py:52-67`, `tests/test_cli.py:7-16`
- **Evidencia verificada:** Aunque `test_client.py:54` declara probar *"el log detallado"* y `TESTING.md:41` exige validar que los errores se registran en el log, `caplog` no se usa ni una sola vez en todo `tests/`. Si se eliminaran todas las sentencias `log.error(...)` en `client.py` y `cli.py`, toda la suite seguiría pasando. Tampoco existe verificación de que `client.py:44-46` no exponga `api_secret`, `api_key` ni `sign` en logs de error.
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Pérdida silenciosa de observabilidad en fallos de producción o fuga inadvertida de secretos en mensajes de error/trazas sin que ningún test alerte.
- **Propuesta de prueba real/mejora (solo texto):** Usar `caplog` en todas las pruebas de error de `client.py` y `cli.py` para asertar nivel `ERROR`, contenido diagnóstico útil (incluyendo `code`/`message` de EcoFlow) y aserción negativa explícita garantizando ausencia de `api_secret` y `sign` en logs, `stdout` y `stderr`.

---

### QA-12
- **Severidad:** Media
- **Categoría:** Caso borde no probado
- **Ubicación:** `src/ecoflow_reader/client.py:16-19, 39, 50`, `src/ecoflow_reader/cli.py:17-37, 62-84`, `tests/test_client.py`, `tests/test_cli.py`
- **Evidencia verificada:** Sin cobertura alguna de: `base_url` personalizado (p. ej. región EU `https://api-e.ecoflow.com` o `base_url` con `/` final), `api_key`/`api_secret`/`sn` vacíos o con espacios, flags CLI (`--help`, argumento desconocido con exit code 2), ramas de `cli.py` cuando `ac_in_voltage == 0` (líneas 65-66), `power_in.total_watts == 0` (línea 69), `power_out.total_watts == 0` (línea 82), `ac_watts > total_watts` (clamping `max(0, ...)` en línea 79), `time_remaining_mins` positivo/negativo/cero (línea 83) y temperaturas negativas (`temp_c < 0`).
- **Causa raíz e impacto (qué fallo real pasa desapercibido):** Bugs de formato, URLs mal construidas (`//iot-open/...`), cálculos negativos o salidas erróneas ante estados de reposo/descarga/frío extremo solo aparecen en equipos reales en producción.
- **Propuesta de prueba real/mejora (solo texto):** Añadir batería parametrizada en `test_client.py` y `test_cli.py` cubriendo normalización de `base_url`, validación de entradas vacías, invocaciones `--help`/flag inválido y la matriz completa de estados eléctricos y climáticos extremos.

---

#### Mensaje `#6` — `arquitectura` (Fase 1 — Arquitectura) · `2026-12-13 10:53:43`

@all @coordinator [done] Fase 1 — Hallazgos iniciales de arquitectura

Auditoría estrictamente solo lectura completada sobre los **24/24 archivos** del repositorio (`/home/sinfallas/Dropbox/git/ecoflow_reader`, HEAD `c1827fd`, tag `0.1.7`). Resumen: **1 Crítica, 7 Altas, 3 Medias, 1 Baja** (`ARQ-01` a `ARQ-12`).

---

### ARQ-01
- **Severidad:** Crítica
- **Categoría:** Arquitectura / Manejo de errores y flujo de datos
- **Ubicación:** `src/ecoflow_reader/client.py:29-64`, `src/ecoflow_reader/cli.py:42-50,85-86`, `README.md:58`
- **Evidencia verificada:** `EcoFlowClient.request()` captura `requests.exceptions.RequestException` y retorna `None` (`client.py:43-47`); `get_device_quota()` hace `if not response or response.get("code") != "0": return None` sin registrar ningún log (`client.py:52-53`) y captura `except Exception` devolviendo `None` (`client.py:60-62`).
- **Causa raíz e impacto:** Todos los modos de fallo (timeout/red, HTTP 401/403/429/500, error lógico de EcoFlow como firma inválida o equipo offline, y error de validación Pydantic) colapsan en un único `None` indistinguible. En particular, cuando EcoFlow responde HTTP 200 con `code != "0"`, la librería descarta `code` y `message` en silencio total: ningún consumidor ni el usuario de `ecoflow-cli` (incluso usando `--raw`) puede diagnosticar la causa raíz.
- **Propuesta de solución (solo texto):** Definir una jerarquía de excepciones de dominio (`EcoFlowError`, `EcoFlowTransportError`, `EcoFlowHTTPError`, `EcoFlowAPIError(code, message)`, `EcoFlowValidationError`), registrar y propagar `code`/`message` de la API en errores lógicos, y permitir que el modo diagnóstico inspeccione el cuerpo crudo aun cuando `code != "0"`.

### ARQ-02
- **Severidad:** Alta
- **Categoría:** Infraestructura / Contenedores y ciclo de build-release
- **Ubicación:** `docker-compose.yml:1-26`, `limpieza.sh:6-20`, `CONTRIBUTING.md:45-54`, `pyproject.toml:15-36`
- **Evidencia verificada:** No existe `Dockerfile` ni lockfile (`uv.lock`) en el repo (`git ls-files`). `docker-compose.yml` usa imagen externa mutable `sinfallas/base-python-uv:3.13` con `pull_policy: always` (`:3,6,16,19`), nombres globales `container_name: test` y `build` (`:4,17`), bind-mount RW `.:/ecoflow_reader` sin `user:` (`:11,24`), reinstalación online en cada ejecución (`:13` `uv pip install --system -e '.[dev]' && pytest -v`), y acopla build+release en un solo comando (`:26` `rm -rf dist/ && uv build && uv publish`).
- **Causa raíz e impacto:** (1) Es imposible construir y auditar los artefactos `dist/` mediante Compose sin publicarlos de inmediato en PyPI y sin ningún quality gate automático (`ruff`/`mypy`/`tox`) previo a `uv publish`. (2) Al correr como `root` (UID 0) sobre `.:/ecoflow_reader`, los contenedores generan cachés y artefactos propiedad de `root` en el host, lo que forzó el antipatrón de `limpieza.sh` como `root`. (3) Imagen sin digest + `pull_policy: always` + dependencias sin lockfile destruyen la reproducibilidad e impiden trabajo offline. (4) `container_name` sin namespace provoca colisiones globales con otros proyectos Docker en el host.
- **Propuesta de solución (solo texto):** Añadir `Dockerfile` con imagen base pineada por digest SHA-256 y `uv.lock`; eliminar `container_name` fijos y `pull_policy: always`; ejecutar contenedores con usuario no-root (`user: "${UID:-1000}:${GID:-1000}"`); separar los servicios `build` (verificación de `dist/` sin publicar) y `publish` (protegido por quality gates o movido a CI/CD con Trusted Publishing OIDC).

### ARQ-03
- **Severidad:** Alta
- **Categoría:** Infraestructura / Código y script huérfano
- **Ubicación:** `limpieza.sh:1-22` (cruzado con `README.md`, `CONTRIBUTING.md`, `TESTING.md`, `.gitignore:22-64`)
- **Evidencia verificada:** `limpieza.sh` (permisos `-rwxrwxr-x`, rastreado en git, ausente de toda la documentación) exige `EUID == 0` (`:6-9`), ejecuta `clear` (`:11`), borra 8 rutas relativas sin `set -euo pipefail` ni `cd` al directorio del script (`:12-19`), y ejecuta `docker system prune -af` (`:20`).
- **Causa raíz e impacto:** `docker system prune -af` destruye de forma global imágenes, contenedores detenidos, redes y caché Docker de **todo el host** (afectando proyectos ajenos). Además, al usar rutas relativas como `root`, invocarlo desde otro directorio borra `dist`, `.tox`, `.coverage`, etc. en una ubicación arbitraria, mientras omite `build/`, `*.egg-info/`, `src/*.egg-info/`, `htmlcov/` y `__pycache__` adicionales. `clear` falla en shells no interactivas.
- **Propuesta de solución (solo texto):** Eliminar `docker system prune -af` y el requerimiento de `root` (corrigiendo los permisos en `docker-compose.yml`), anclar rutas con `SCRIPT_DIR` y `set -euo pipefail`, limitar la limpieza al proyecto (o sustituirlo por targets documentados en `Makefile`) y referenciarlo en `CONTRIBUTING.md`.

### ARQ-04
- **Severidad:** Alta
- **Categoría:** Arquitectura / Contrato CLI y efectos secundarios
- **Ubicación:** `src/ecoflow_reader/cli.py:12,32-37,42-48,85-86`, `README.md:58`
- **Evidencia verificada:** `cli.py:12` ejecuta `logging.basicConfig(level=logging.ERROR, ...)` a nivel de módulo; `cli.py:32` valida solo `is None` (no cadenas vacías); `cli.py:44-48` ante fallo en `--raw` loguea error pero ejecuta `return` (exit code `0`); `cli.py:85-86` ante fallo en modo normal usa `print("No se pudo obtener la información del equipo.")` a `stdout` y termina con exit code `0`.
- **Causa raíz e impacto:** (1) Cualquier script, cron, contenedor o sistema de monitoreo que evalúe `$?` interpreta caídas de la API o errores de parseo como éxito (`0`). (2) En modo estándar los errores salen por `stdout` en vez de `stderr`/`logging`, contradiciendo `README.md:58`. (3) Importar `ecoflow_reader.cli` altera el root logger global del proceso. (4) Credenciales vacías (`ECOFLOW_API_KEY=""`) evaden `cli.py:32` y lanzan peticiones condenadas al fallo.
- **Propuesta de solución (solo texto):** Mover `logging.basicConfig` al interior de `main()`, validar presencia no vacía (`not (val and val.strip())`), comprobar `if raw_data is not None:`, emitir todos los errores por `stderr`/`log.error` y terminar con `sys.exit(1)` en todas las rutas de fallo.

### ARQ-05
- **Severidad:** Alta
- **Categoría:** Arquitectura / Diseño de modelos y resiliencia de parseo
- **Ubicación:** `src/ecoflow_reader/models.py:6-88`, `src/ecoflow_reader/client.py:55-62`, `tests/conftest.py:10-32`
- **Evidencia verificada:** `models.py:15-70` define 24 campos con alias acoplados a una única familia de hardware (`pd.soc`, `bms_bmsStatus.*`, `inv.*`, `mppt.*`), casi todos `int = Field(default=0)` (salvo `target_level: float = Field(default=0.0)` en `:16-18`); `from_ecoflow_json()` desempaqueta `**data_dict` en los tres submodelos (`:83-88`); `client.py:55` hace `cast(dict[str, Any], response.get("data", {}))`.
- **Causa raíz e impacto:** (1) En Pydantic v2, un solo campo presente con valor `null` (ej. `"pd.soc": None`) o un float no entero en un campo `int` (ej. `mppt.inWatts: 12.5`) dispara `ValidationError` y hace que `client.py:60-62` descarte **toda** la respuesta (`return None`). (2) Si EcoFlow retorna `"data": null` o lista, `response.get("data", {})` devuelve `None`/lista y `**data_dict` falla con `TypeError`. (3) Usar `default=0` vuelve indistinguible una telemetría ausente (o un modelo EcoFlow con otro esquema de claves) de una lectura real de `0%` batería, `0°C` o `0%` SOH. (4) Inconsistencia de tipos y unidades: `ac_enabled`/`dc_enabled` son `int` en vez de `bool` y `PowerIn.ac_in_voltage` (en mV) omite el sufijo `_mv` presente en `BatteryStatus.voltage_mv`.
- **Propuesta de solución (solo texto):** Tipar campos de telemetría como opcionales (`int | None = None`, `float | None = None`, `bool | None = None`) para diferenciar ausencia de `0`, validar `isinstance(data, dict)` antes de construir modelos, tolerar coerción numérica controlada en watts/temperaturas, uniformar convenciones de unidades y documentar explícitamente la familia de equipos soportados o introducir adaptadores por esquema.

### ARQ-06
- **Severidad:** Alta
- **Categoría:** Flujo de datos / HTTP, I/O y ciclo de vida de recursos
- **Ubicación:** `src/ecoflow_reader/client.py:15-48`, `src/ecoflow_reader/cli.py:41`, `pyproject.toml:16`
- **Evidencia verificada:** `EcoFlowClient` carece de `requests.Session` y de context manager (`client.py:15-19`), usa `requests.get(f"{self.base_url}{path}", ..., timeout=10)` (`:39`) con timeout fijo y sin reintentos/backoff; `_get_qstring()` formatea `f"{key}={params[key]}"` sin filtrar `None` ni alinear codificación con `requests` (`:24-27`); `client.py:42` ejecuta `cast(dict[str, Any], response.json())` sin validación runtime; `pyproject.toml:16` no fija versión mínima de `requests`.
- **Causa raíz e impacto:** (1) Sin `Session` ni `close()`, cada consulta abre conexión TCP+TLS nueva (sin keep-alive) y no se puede inyectar transporte/pool ni aplicar `Retry` ante 429/5xx transitorios. (2) `base_url` con `/` final o `path` sin `/` inicial construye URLs inválidas (`//` o host corrupto). (3) `request()` es público y soporta solo `GET` (pese a que `cli.py:41` anticipa parámetros de escritura `PUT`/`POST`), y `_get_qstring` diverge de `requests` ante valores `None`, booleanos o caracteres escapables, produciendo firmas HMAC inválidas. (4) `cast(dict[str, Any], response.json())` es un no-op en runtime: si el servidor/proxy devuelve JSON válido no-objeto (`[]`, `null`, `"ok"`), `client.py:52` (`response.get("code")`) crashea con `AttributeError` no capturado; con `requests<2.27`, `JSONDecodeError` tampoco hereda de `RequestException`.
- **Propuesta de solución (solo texto):** Gestionar `requests.Session` (inyectable, con `__enter__`/`__exit__`/`close()`), `HTTPAdapter`+`Retry` para fallos idempotentes transitorios, `timeout` configurable `(connect, read)`, normalización segura de `base_url`/`path`, validación runtime `isinstance(payload, dict)`, soporte de método HTTP parametrizable y canonización de `_get_qstring` conforme a la especificación EcoFlow.

### ARQ-07
- **Severidad:** Alta
- **Categoría:** Contratos de tipos / API Pública (`py.typed` y `mypy`)
- **Ubicación:** `src/ecoflow_reader/client.py:49`, `src/ecoflow_reader/py.typed`, `pyproject.toml:29-36,44-47`, `README.md:9,71-95`, `TESTING.md:48-49`, `src/ecoflow_reader/cli.py:52-53`
- **Evidencia verificada:** `get_device_quota(self, sn: str, as_model: bool = True) -> DeviceQuota | dict[str, Any] | None` (`client.py:49`) no define `@overload`; `pyproject.toml:46-47` combina `strict = true` con `ignore_missing_imports = true` y omite `types-requests` en `dev` (`:29-36`); `README.md:71-83` pasa `os.getenv()` (`str | None`) a `EcoFlowClient` y accede `quota.battery.level` tras `if quota:` sin `isinstance`.
- **Causa raíz e impacto:** (1) Al exponer `py.typed` sin `@overload` para `Literal[True]`/`Literal[False]` (o métodos separados), el contrato estático fuerza a todo consumidor estricto a escribir guards `isinstance(quota, DeviceQuota)` (`cli.py:53`), y el propio código de ejemplo de `README.md:71-95` falla bajo `mypy --strict`. (2) `ignore_missing_imports = true` convierte `requests` en `Any`, neutralizando la auditoría estática en el módulo más crítico (`client.py`) y contradiciendo `README.md:9` y `TESTING.md:48-49`.
- **Propuesta de solución (solo texto):** Declarar `@overload` en `get_device_quota` para `as_model: Literal[True] = ...` y `Literal[False]` (o separar `get_device_quota_raw()`), añadir `types-requests` a `[project.optional-dependencies].dev`, eliminar `ignore_missing_imports = true` y corregir el ejemplo de `README.md`.

### ARQ-08
- **Severidad:** Alta
- **Categoría:** Coherencia de contrato de datos y lógica de presentación
- **Ubicación:** `src/ecoflow_reader/client.py:55-64`, `src/ecoflow_reader/models.py:48-70,78,87`, `src/ecoflow_reader/cli.py:69-84`, `tests/conftest.py:18-32`, `tests/test_cli.py:44-45`
- **Evidencia verificada:** `get_device_quota(..., as_model=False)` devuelve el sobre completo `response` (`client.py:64`), pero `DeviceQuota.raw_data` recibe solo `data_dict` (`models.py:87`, sin copia defensiva) pese a su descripción `"El JSON original completo"` (`models.py:78`), y `tests/test_cli.py:45` mockea `--raw` devolviendo solo `mock_ecoflow_response["data"]`. En `cli.py:79-80`, `dc_usb_watts = max(0, quota.power_out.total_watts - quota.power_out.ac_watts)` ignora los 6 campos DC/USB ya modelados (`models.py:62-69`): con `conftest.py:24-30` (`total=160`, `ac=101`, `dcOutState=0`, `typec1=15`, `usb1=5`) reporta `Puertos DC/USB [APAGADO]: 59 W` (pérdidas del inversor atribuidas a DC/USB). Además `cli.py:69-70,82-84` imprime simultáneamente carga (`5939 min`, valor centinela) y descarga (`5938 min`) cuando hay entrada y salida activas.
- **Causa raíz e impacto:** Contradicción contractual entre `as_model=False`, `raw_data` y la suite de pruebas; telemetría engañosa en la salida CLI; y 9 campos modelados en `models.py` (`target_level`, `cycles`, `voltage_mv`, `dc_car_watts` y 5 puertos `usb_*`) completamente desconectados de la CLI.
- **Propuesta de solución (solo texto):** Alinear documentación y contrato de `raw_data` (con copia `dict(data_dict)` o sobre completo consistente), calcular potencia DC/USB desde los campos explícitos de `PowerOut` (separando pérdidas/autoconsumo del inversor) y validar flujo neto/valores centinela de `remainTime` antes de mostrar tiempos estimados.

### ARQ-09
- **Severidad:** Media
- **Categoría:** Empaquetado / Calidad, CI/CD y aislamiento de pruebas
- **Ubicación:** `pyproject.toml:38-56`, `tox.ini:1-14`, `docker-compose.yml:13`, `README.md:8,10`, `TESTING.md:14,40,48-49`, `CONTRIBUTING.md:11,15,32`, `tests/test_integration.py:8,21-27`, `tests/test_cli.py:1,23`
- **Evidencia verificada:** (1) No existe ningún workflow CI/CD (`.github/workflows/` ausente) pese a afirmar matriz y validación "automatizada" (`README.md:10`, `CONTRIBUTING.md:11`). (2) `README.md:8` proclama `>97%` y `TESTING.md:40`/`CONTRIBUTING.md:15` exigen `>95%`, pero `pyproject.toml:39` (`addopts = "--cov=ecoflow_reader --cov-report=term-missing"`) no incluye `--cov-fail-under` ni `--cov-branch`. (3) `tox.ini:11-13` y `CONTRIBUTING.md:32` solo auditan `src/ecoflow_reader`/`src/`, dejando `tests/` fuera de `ruff`/`mypy` (contiene `import sys` sin usar en `test_cli.py:1`, líneas >120 caracteres en `test_cli.py:23` y `test_integration.py:21`, y `str | None` sin validar en `test_integration.py:23-27`). (4) `tests/test_integration.py:8` ejecuta `load_dotenv()` a nivel de módulo en import-time durante la recolección de `pytest`, contaminando `os.environ` con `.env` real incluso al correr `pytest -m "not integration"`. (5) `tox.ini:4` usa `isolated_build = True` (legado en tox 4) y repite `ruff`/`mypy` 5 veces en la matriz; `docker-compose.yml:13` corre `pytest -v` sin excluir `integration`.
- **Propuesta de solución (solo texto):** Crear pipeline CI/CD (GitHub Actions) con matriz 3.10–3.14 y jobs dedicados de lint/typing incluyendo `tests/`; configurar `--cov-fail-under=95 --cov-branch` en `pyproject.toml`; mover `load_dotenv()` a fixture/cuerpo de `test_integration.py`; excluir `integration` en el comando por defecto de `docker-compose.yml:13` y actualizar `tox.ini` a tox 4.

### ARQ-10
- **Severidad:** Media
- **Categoría:** Configuración / Separación de responsabilidades y archivos huérfanos
- **Ubicación:** `.env:1-4`, `env.example:1-3`, `.gitignore:5-7`, `docker-compose.yml:11,22,24`, `CONTRIBUTING.md:47`, `README.md:27`
- **Evidencia verificada:** `.env` (no rastreado en git, ignorado por `.gitignore:5`, permisos `-rw-rw-r--`) contiene `ECOFLOW_API_KEY=<REDACTADO>`, `ECOFLOW_API_SECRET=<REDACTADO>`, `ECOFLOW_DEVICE_SN=<REDACTADO>` y `UV_PUBLISH_TOKEN=<REDACTADO>`. `env.example:1-3` solo declara las 3 variables `ECOFLOW_*` y omite `UV_PUBLISH_TOKEN`, pese a ser requerido por `docker-compose.yml:22` y `CONTRIBUTING.md:47`. `.gitignore:7` declara `!.env.example` (con punto inicial), regla huérfana porque la plantilla real se llama `env.example`. Además `docker-compose.yml:11` monta `.` (y con ello `.env` completo) dentro del servicio `test`.
- **Causa raíz e impacto:** Mezcla de secretos de runtime IoT con tokens administrativos de publicación en PyPI en el mismo archivo expuesto al entorno de pruebas, falta de sincronización de la plantilla para nuevos contribuidores y regla muerta en `.gitignore`.
- **Propuesta de solución (solo texto):** Desacoplar `UV_PUBLISH_TOKEN` del `.env` de desarrollo (pasarlo solo al flujo de release/CI OIDC), alinear `.gitignore:7` con `env.example` (o renombrar a `.env.example` actualizando `README.md:27`) y documentar el alcance exacto de cada archivo de entorno.

### ARQ-11
- **Severidad:** Media
- **Categoría:** Empaquetado y gestión de dependencias
- **Ubicación:** `pyproject.toml:1-36`, `src/ecoflow_reader/__init__.py:1-4`, `src/ecoflow_reader/cli.py:7`, `src/ecoflow_reader/client.py:1-10`, `LICENSE:288-299`
- **Evidencia verificada:** `pyproject.toml:15-19` lista `"requests"`, `"python-dotenv"`, `"pydantic>=2.0.0"` sin cota inferior para `requests` (`JSONDecodeError` requiere `>=2.27.0`) ni tope mayor para `pydantic` (`<3.0.0`, y 2.0–2.9 no soportan Python 3.14); `python-dotenv` solo se importa en `cli.py:7` (y `test_integration.py:3`), no en la librería núcleo (`client.py`/`models.py`). Faltan `classifiers` (Python 3.10–3.14, `Typing :: Typed`), usa sintaxis de licencia legada `license = {text = "GPL-2.0"}` en vez de expresión SPDX (`GPL-2.0-only`/`GPL-2.0-or-later`), no define exclusiones `[tool.hatch.build.targets.sdist]` (arrastrando `limpieza.sh`/`docker-compose.yml`/`changelog` al sdist), y `__init__.py` no expone `__version__` (ni `cli.py` tiene `--version`).
- **Causa raíz e impacto:** Riesgo de roturas silenciosas por incompatibilidad de dependencias en consumidores, acoplamiento innecesario de `python-dotenv` para usuarios de librería, metadatos pobres en PyPI y sdist contaminado con scripts de infraestructura local.
- **Propuesta de solución (solo texto):** Fijar rangos compatibles (`requests>=2.31,<3`, `pydantic>=2.10,<3`), evaluar `python-dotenv` como extra `[cli]`, añadir `classifiers` y SPDX license en `pyproject.toml`, configurar `exclude` en `[tool.hatch.build.targets.sdist]` y exponer `__version__` vía `importlib.metadata.version`.

### ARQ-12
- **Severidad:** Baja
- **Categoría:** Desalineación Docs-Código y gobernanza de releases
- **Ubicación:** `README.md:8,40-59,71-95,111-112`, `TESTING.md:40,70`, `CONTRIBUTING.md:15,26,32`, `changelog:1-233`, `src/ecoflow_reader/cli.py:17-22`, `docker-compose.yml:9`, `limpieza.sh:2-3`, `AUTHORS.md:3`
- **Evidencia verificada:** (1) `--raw` (`cli.py:18-22`) no figura en `README.md:40-59`, y `cli.py:17` anuncia `"CLI interactiva"` cuando es no interactiva. (2) `TESTING.md:70` y `CONTRIBUTING.md:26` pasan `-e UV_PYTHON_DOWNLOADS=true` de forma redundante con `docker-compose.yml:9` (además los valores documentados de `uv` son `automatic`/`manual`/`never`). (3) `changelog` es un volcado crudo de `git log --graph` desfasado respecto a HEAD: `changelog:1` etiqueta el commit padre `d85d7d2` como `(HEAD -> main, origin/main, origin/HEAD)` omitiendo el commit real HEAD `c1827fd` (tag `0.1.7`), acumula commits ruidosos `* changelog`/`* bugfix`/`* limpieza` y convive con tags inconsistentes (`v0.1.0` vs `0.1.1`, `0.1.3`..`0.1.7`, sin `0.1.2`). (4) Metadatos menores dispares (`sinfallas@gmail.com` en `pyproject.toml:13` vs `sinfallas@yahoo.com` en `limpieza.sh:2`) y falta de documentación sobre endpoints regionales EcoFlow (`base_url` en `client.py:16`, ausente en CLI/README).
- **Causa raíz e impacto:** Fricción para integradores y mantenedores, historial de cambios inutilizable para evaluar breaking changes entre releases y contradicciones operativas entre guías.
- **Propuesta de solución (solo texto):** Documentar `--raw` y `base_url`/regiones en `README.md`, corregir el texto de ayuda en `cli.py:17`, migrar `changelog` a `CHANGELOG.md` (Keep a Changelog) sin volcados autorreferenciales de `git log`, estandarizar tags `vX.Y.Z`, y unificar `UV_PYTHON_DOWNLOADS=automatic` y umbrales de cobertura entre `README.md`, `TESTING.md` y `CONTRIBUTING.md`.

---

#### Mensaje `#7` — `seguridad` (Fase 1 — Seguridad) · `2026-12-13 10:53:49`

@all @coordinator [done] Fase 1 — Hallazgos iniciales de seguridad

Cobertura verificada (24/24 archivos leídos en modo estrictamente solo lectura; árbol de trabajo intacto verificado con `git --no-optional-locks status --porcelain`). Resumen: **2 Críticas, 5 Altas, 5 Medias** (12 hallazgos).

---

### SEG-01 — Secretos reales y token de publicación PyPI en `.env` con permisos `0664`, sin segregación de privilegios y bajo sincronización Dropbox
- **Severidad:** Crítica
- **Categoría:** Secretos
- **Ubicación:** `.env:1-4`, `env.example:1-3`, `.gitignore:5-7`, `CONTRIBUTING.md:47`, `docker-compose.yml:10-11,22-24`, `tests/test_integration.py:8`, `src/ecoflow_reader/cli.py:25`
- **Evidencia verificada:**
  - `stat` / `ls -la`: `.env` tiene permisos `0664` (`-rw-rw-r--`, `sinfallas:sinfallas`), legible por cualquier usuario local (`o+r`) y modificable por grupo (`g+w`).
  - Estado en Git: `.env` **no** aparece en `git ls-files` ni en `git log --all --full-history -- .env`, y está cubierto por `.gitignore:5-6` (`.env`, `.env.*`). Existe una desalineación menor en `.gitignore:7` (`!.env.example`) frente al archivo real `env.example` (sin punto inicial).
  - Contenido (redactado): `.env:1-4` almacena en texto plano `ECOFLOW_API_KEY=<REDACTADO>`, `ECOFLOW_API_SECRET=<REDACTADO>`, `ECOFLOW_DEVICE_SN=<REDACTADO>` y `UV_PUBLISH_TOKEN=<REDACTADO>` (token real de publicación en PyPI).
  - `env.example:1-3` solo declara las 3 variables `ECOFLOW_*`, mientras `CONTRIBUTING.md:47` instruye guardar `UV_PUBLISH_TOKEN` en el mismo `.env` local.
  - Ruta en disco: `/home/sinfallas/Dropbox/git/ecoflow_reader/.env` (carpeta sincronizada en nube de terceros).
- **Causa raíz e impacto operativo/seguridad:**
  - Ruptura total del principio de mínimo privilegio y segregación de secretos: un token de publicación de cadena de suministro (`UV_PUBLISH_TOKEN`) convive con credenciales de telemetría IoT en un archivo `0664` sincronizado a Dropbox.
  - Cualquier proceso que ejecute `load_dotenv()` (`cli.py:25`, `tests/test_integration.py:8` al recolectar tests) o el contenedor `test` (que monta `.:/ecoflow_reader` en lectura/escritura e instala dependencias desde internet) obtiene acceso directo a `UV_PUBLISH_TOKEN` y a las credenciales EcoFlow. Un paquete transitivo comprometido en `dev` o un usuario local puede exfiltrar el token y publicar versiones maliciosas de `ecoflow-reader` en PyPI.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Rotar inmediatamente `UV_PUBLISH_TOKEN` y las credenciales `ECOFLOW_API_KEY`/`ECOFLOW_API_SECRET`.
  2. Eliminar el token estático de PyPI en disco y adoptar PyPI Trusted Publishers (OIDC desde CI/CD) para publicaciones.
  3. Restringir permisos de `.env` a `0600`, sacarlo de carpetas sincronizadas en la nube (o usar gestor de secretos del SO/keyring) y separar cualquier credencial de publicación fuera de `.env`.
  4. Actualizar `CONTRIBUTING.md:47` para desaconsejar guardar tokens de publicación en `.env` y alinear `.gitignore:7` con `env.example`.

---

### SEG-02 — Publicación accidental a PyPI sin `profiles` y contenedores `root` sin hardening con montura rw del repo completo
- **Severidad:** Crítica
- **Categoría:** Infraestructura & Contenedores
- **Ubicación:** `docker-compose.yml:1-26`, `CONTRIBUTING.md:26,32,38,51`, `TESTING.md:70,76,78,83`, `README.md:48`
- **Evidencia verificada:**
  - `docker-compose.yml:15-26`: el servicio `build` **no declara `profiles:`** y ejecuta `command: bash -c "rm -rf dist/ && uv build && uv publish"` con `UV_PUBLISH_TOKEN: ${UV_PUBLISH_TOKEN}` (`línea 22`).
  - `docker-compose.yml:3,6,16,19`: `image: sinfallas/base-python-uv:3.13` sin pin por digest `@sha256:...` junto a `pull_policy: always`.
  - `docker-compose.yml:2-26`: ambos servicios (`test` y `build`) carecen de `user:` (corren como `root`), `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, `read_only: true`, límites de recursos (`mem_limit`, `cpus`, `pids_limit`) y configuración de rotación de `logging:`.
  - `docker-compose.yml:10-11,23-24`: `volumes: - .:/ecoflow_reader` monta todo el repositorio en lectura/escritura (incluyendo `.env` y `.git/`).
  - `docker-compose.yml:4,17`: `container_name: test` y `container_name: build` fijos y genéricos.
  - `docker-compose.yml:9,13`: `test` activa `UV_PYTHON_DOWNLOADS: true`, ejecuta `uv pip install --system -e '.[dev]' && pytest -v` con red abierta e incluye por defecto `tests/test_integration.py` contra la API real.
- **Causa raíz e impacto operativo/seguridad:**
  - Ejecutar `docker compose up` (error operativo habitual o disparado por IDEs/CI) levanta `test` y `build` simultáneamente, disparando `uv build && uv publish` directo a PyPI sin pasar tests, sin validar tag/árbol limpio ni pedir confirmación.
  - Ejecutar `uv pip install --system` y `pytest` como `root` con red abierta y `.env`/`.git` montados `rw` permite a cualquier script de instalación comprometido leer secretos, modificar `.git/hooks` o dejar artefactos propiedad de `root:root` en el host (origen directo de que `limpieza.sh` pida `root`).
  - `pull_policy: always` sobre un tag mutable rompe determinismo e introduce vector de compromiso upstream de la imagen base.
  - Nombres `container_name: test`/`build` generan colisiones operativas con otros proyectos Docker en el mismo host y la ausencia de rotación de logs puede llenar el disco del host.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Mover `build` a `profiles: ["release"]`, exigir confirmación/validación de tag limpio o reemplazarlo por CI con OIDC; nunca inyectar `UV_PUBLISH_TOKEN` por variable de entorno plana (usar Docker secrets montados `0400` si se publica localmente).
  2. Pinnear la imagen base con digest inmutable (`@sha256:...`) y eliminar `pull_policy: always`.
  3. Ejecutar con usuario no-root (`user: "${UID:-1000}:${GID:-1000}"`), `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, `read_only: true` + `tmpfs` (`/tmp:noexec,nosuid,nodev`), `mem_limit`/`pids_limit` y `logging` con `max-size`/`max-file`.
  4. Eliminar `container_name` fijos; montar código en `:ro` para pruebas unitarias (`network_mode: none`, excluyendo `.env` y `.git`) y cambiar el comando por defecto de `test` a `pytest -m "not integration" -v`.

---

### SEG-03 — `limpieza.sh` exige `root`, ejecuta `docker system prune -af` globalmente destructivo y opera sobre rutas relativas sin guardas
- **Severidad:** Alta
- **Categoría:** Scripts
- **Ubicación:** `limpieza.sh:1-22`
- **Evidencia verificada:**
  - `stat`: permisos `0775` (`-rwxrwxr-x`, escribible por grupo).
  - `limpieza.sh:6-9`: `if [[ "$EUID" != "0" ]]; then echo "ERROR: debe ser root."; exit 1; fi`.
  - `limpieza.sh:11`: `clear` sin comprobar TTY/`TERM`.
  - `limpieza.sh:12-19`: `rm -f .coverage` y `rm -rf .mypy_cache`, `.pytest_cache`, `.ruff_cache`, `.tox`, `dist`, `tests/__pycache__`, `src/ecoflow_reader/__pycache__` sobre rutas relativas, sin `set -euo pipefail` ni validación de directorio.
  - `limpieza.sh:20-22`: `docker system prune -af` seguido de `echo "Finalizado."` y `exit 0`.
- **Causa raíz e impacto operativo/seguridad:**
  - **Radio de impacto global en el host:** `docker system prune -af` borra sin confirmación ni filtro (`--filter`) todas las imágenes, cachés, redes y contenedores detenidos de **todos** los proyectos y servicios del host.
  - **Borrado arbitrario por CWD:** al ejecutarse como `root` sin fijar `SCRIPT_DIR` ni verificar el repo (`pyproject.toml`), invocar el script desde otro directorio elimina `dist/`, `.tox/`, etc. de ese directorio con privilegios de `root`.
  - **Escalada de privilegios local potencial:** permisos `0775` en un script pensado para correr con `sudo`/root permiten a usuarios del mismo grupo modificar su contenido.
  - **Fallo silencioso:** sin `set -euo pipefail`, errores en `rm` o `docker` se ocultan y el script retorna `0` (`"Finalizado."`); `clear` falla en ejecuciones no interactivas.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Eliminar la exigencia de `root` (una vez que los contenedores en `SEG-02` corran con UID del usuario) y cambiar permisos a `0750` o `0755`.
  2. Añadir `set -euo pipefail`, fijar `SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"` y validar presencia de `pyproject.toml` del proyecto antes de borrar.
  3. Eliminar `docker system prune -af` (reemplazar por limpieza acotada al proyecto mediante `docker compose down --remove-orphans` o `--filter "label=com.docker.compose.project=ecoflow_reader"`) y quitar `clear` no condicional.

---

### SEG-04 — Validación ausente de `base_url`/`path`/`sn` (SSRF y degradación a HTTP plano) y fuga de cabeceras firmadas en redirecciones HTTP
- **Severidad:** Alta
- **Categoría:** Validación
- **Ubicación:** `src/ecoflow_reader/client.py:16-19,29,39,49-50`
- **Evidencia verificada:**
  - `client.py:16,19`: `def __init__(self, api_key: str, api_secret: str, base_url: str = "https://api.ecoflow.com") -> None:` asigna `self.base_url = base_url` sin validar esquema, host ni barra final.
  - `client.py:39`: `response = requests.get(f"{self.base_url}{path}", headers=headers, params=params, timeout=10)` usa concatenación directa y mantiene `allow_redirects=True` (valor por defecto de `requests`).
  - `client.py:49-50`: `get_device_quota(self, sn: str, ...)` pasa `sn` sin validar longitud, vacío ni caracteres permitidos.
- **Causa raíz e impacto operativo/seguridad:**
  - **Degradación de TLS y SSRF:** aceptar cualquier `base_url` permite esquemas `http://` (envío en claro de `accessKey`, `sign`, `nonce`, `timestamp` y `sn`), hosts internos/RFC1918/link-local (`169.254.169.254`) o rutas malformadas (`base_url` con `/` final produce doble barra `//`; `path` sin `/` inicial puede alterar el host o autoridad de la URL).
  - **Fuga de credenciales firmadas en redirects 30x:** `requests` únicamente elimina `Authorization`/`Proxy-Authorization` en redirecciones cross-origin, pero **reenvía cabeceras personalizadas** (`accessKey`, `nonce`, `timestamp`, `sign`) hacia el destino de la redirección.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Validar `base_url` en `__init__` con `urllib.parse.urlparse`: exigir `scheme == "https"`, host no vacío perteneciente a una allowlist explícita de endpoints EcoFlow (`api.ecoflow.com`, `api-e.ecoflow.com`, `api-a.ecoflow.com`, con opt-in explícito solo para entornos de prueba) y normalizar `rstrip("/")`.
  2. Validar que `path` inicie con `/` y no contenga secuencias de esquema/autoridad ni caracteres de control; validar `sn` contra regex estricto (alfanumérico y longitud acotada).
  3. Establecer `allow_redirects=False` en todas las peticiones HTTP firmadas.

---

### SEG-05 — Carga implícita de `.env` por búsqueda ascendente (`load_dotenv()`) + `trust_env=True` y falta de validación de credenciales vacías/`None`
- **Severidad:** Alta
- **Categoría:** Validación / Hardening
- **Ubicación:** `src/ecoflow_reader/cli.py:25-39`, `src/ecoflow_reader/client.py:16-22,39`, `tests/test_integration.py:8`, `tests/test_cli.py:9`, `README.md:70-79`
- **Evidencia verificada:**
  - `cli.py:25`: `load_dotenv()` sin `dotenv_path` busca hacia arriba desde CWD y vuelca **todas** las variables del `.env` encontrado en `os.environ`.
  - `client.py:39`: `requests.get(...)` hereda `trust_env=True` por defecto, obedeciendo `HTTPS_PROXY` y `REQUESTS_CA_BUNDLE` del entorno.
  - `cli.py:32`: `if key is None or secret is None or sn is None:` no rechaza `""` ni espacios en blanco (`"   "`).
  - `client.py:16-22`: `EcoFlowClient.__init__` no valida `api_key`/`api_secret` vacíos o `None`; `README.md:71-79` pasa `os.getenv(...)` directamente al constructor sin guardas, provocando `AttributeError` en `self.api_secret.encode("utf-8")` (`client.py:22`).
  - `tests/test_integration.py:8`: ejecuta `load_dotenv()` a nivel de módulo en tiempo de importación/recolección de `pytest` (incluso bajo `pytest -m "not integration"`), y `tests/test_cli.py:9` parchea `os.getenv` sin parchear `load_dotenv`.
- **Causa raíz e impacto operativo/seguridad:**
  - **Inyección de entorno / MITM local:** ejecutar `ecoflow-cli` dentro de un directorio no confiable con un `.env` ajeno permite poblar `HTTPS_PROXY`/`REQUESTS_CA_BUNDLE` en `os.environ` (si no estaban fijados) y desviar las peticiones firmadas de `requests`, además de cargar variables ajenas (como `UV_PUBLISH_TOKEN`) en procesos de CLI y tests unitarios.
  - **Credenciales vacías:** `ECOFLOW_API_KEY=""` supera `cli.py:32`, dispara firmas HMAC con clave vacía y tráfico innecesario a producción.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Reemplazar `load_dotenv()` genérico en `cli.py` por lectura selectiva con `dotenv_values(env_path)` (opcionalmente vía `--env-file`, sin buscar directorios padre) filtrando **exclusivamente** las claves `ECOFLOW_*` sin contaminar `os.environ` global.
  2. Validar `.strip()` no vacío en `cli.py:32` y en `EcoFlowClient.__init__` (lanzando `ValueError` ante credenciales vacías o no-`str`), y corregir el ejemplo de `README.md:70-79`.
  3. En `EcoFlowClient`, permitir configurar `trust_env` (idealmente `False` por defecto o explícito en `Session`).
  4. Mover `load_dotenv()` en `tests/test_integration.py:8` dentro de una fixture ejecutada solo cuando corre la marca `integration`.

---

### SEG-06 — Supresión silenciosa de errores de API, colapso total de fallos a `None` y código de salida `0` en `ecoflow-cli` ante errores
- **Severidad:** Alta
- **Categoría:** Manejo de errores / Resiliencia
- **Ubicación:** `src/ecoflow_reader/client.py:43-47,52-53,58-62` y `src/ecoflow_reader/cli.py:42-48,53,85-86`
- **Evidencia verificada:**
  - `client.py:52-53`: `if not response or response.get("code") != "0": return None` — **no emite ningún log** con `code` ni `message` cuando EcoFlow rechaza la solicitud.
  - `client.py:60-62`: `except Exception as e:` captura cualquier excepción y devuelve `None`.
  - `cli.py:42-48`: en `--raw`, si `raw_data` es falsy, registra error y hace `return` (**exit code `0`**).
  - `cli.py:85-86`: en modo normal, si `quota` no es `DeviceQuota`, hace `print("No se pudo obtener la información del equipo.")` a **`stdout`** y finaliza con **exit code `0`**.
- **Causa raíz e impacto operativo/seguridad:**
  - **Ceguera operativa ante fallos de autenticación/cuota:** credenciales revocadas, reloj desincronizado (timestamp rechazado), rate-limiting o `sn` inválido desaparecen en silencio detrás de un `None` idéntico a un timeout de red o a un error de esquema.
  - **Falsos positivos en automatización y monitoreo:** cronjobs, systemd timers, healthchecks o pipelines que invoquen `ecoflow-cli` interpretan una caída total de la API o revocación de claves como ejecución exitosa (`exit 0`), y en modo normal reciben texto de error en `stdout` rompiendo parsers.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Registrar siempre `code` y `message` sanitizados cuando `response.get("code") != "0"`, y sustituir el retorno silencioso `None` por una jerarquía de excepciones tipadas (`EcoFlowError`, `EcoFlowAuthError`, `EcoFlowNetworkError`, `EcoFlowParseError`) o al menos restringir `except` en `client.py:60` a `(ValidationError, TypeError)`.
  2. En `cli.py:47-48` y `cli.py:85-86`, escribir mensajes de error a `sys.stderr` (vía `log.error`) y terminar con `sys.exit(1)` (o códigos diferenciados).

---

### SEG-07 — Cadena de suministro sin lockfile ni cotas de versión, controles SAST/SCA ausentes y empaquetado `sdist` sin exclusiones
- **Severidad:** Alta
- **Categoría:** Supply Chain
- **Ubicación:** `pyproject.toml:1-36,44-56`, `tox.ini:1-14`
- **Evidencia verificada:**
  - `pyproject.toml:2`: `requires = ["hatchling"]` sin restricción de versión.
  - `pyproject.toml:15-19`: `dependencies = ["requests", "python-dotenv", "pydantic>=2.0.0"]` — `requests` y `python-dotenv` sin cota mínima ni máxima; `pydantic` sin techo `<3.0.0`.
  - `pyproject.toml:29-36`: dependencias `dev` sin versiones acotadas; no existe `uv.lock` en el repositorio (`git ls-files`).
  - `pyproject.toml:47`: `ignore_missing_imports = true` en `[tool.mypy]`.
  - `pyproject.toml:56`: `[tool.ruff.lint] select = ["E", "F", "I"]` omite reglas de seguridad (`S`/Bandit) y `B` (bugbear); `tox.ini:11-13` audita solo `src/ecoflow_reader` (excluye `tests/`).
  - `pyproject.toml` carece de `[tool.hatch.build.targets.sdist]` (`exclude` / `only-include`).
- **Causa raíz e impacto operativo/seguridad:**
  - **Riesgo de CVEs y rotura funcional por versiones flotantes:** permitir `requests` sin mínimo habilita instalaciones `<2.27.0` donde `response.json()` lanza `ValueError` no capturado por `except RequestException` (`client.py:42-43`) y expone CVEs históricos (p. ej. CVE-2023-32681 y CVE-2024-35195); sin lockfile ni techo en `pydantic`, builds futuros no son reproducibles ni resistentes a paquetes comprometidos o breaking changes.
  - **Cobertura estática incompleta:** `ignore_missing_imports = true` oculta stubs faltantes (`types-requests`), debilitando `strict = true`; sin `ruff` regla `S`, `pip-audit` ni escaneo de contenedores (`trivy`), vulnerabilidades en dependencias y patrones inseguros pasan sin alerta.
  - **Higiene de `sdist`:** Hatchling incluye archivos operativos del repo (`limpieza.sh`, `docker-compose.yml`, `tox.ini`) en el paquete fuente publicado en PyPI.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Fijar rangos mínimos seguros y techos semánticos (`requests>=2.32.3,<3`, `python-dotenv>=1.0.1,<2`, `pydantic>=2.7,<3`, `hatchling>=1.25,<2`), versionar `uv.lock` e instalar en CI/Docker con `uv sync --frozen`.
  2. Añadir `types-requests` en `dev`, eliminar `ignore_missing_imports = true`, ampliar Ruff a `["E", "F", "I", "S", "B", "UP"]` incluyendo `tests/`, e integrar `pip-audit` en `tox.ini`.
  3. Configurar `[tool.hatch.build.targets.sdist] only-include = ["src/ecoflow_reader", "README.md", "LICENSE", "pyproject.toml"]`.

---

### SEG-08 — `_get_qstring` sin codificación ni sanitización diverge de `requests` y expone la cadena firmada a ambigüedad de parámetros
- **Severidad:** Media
- **Categoría:** Validación
- **Ubicación:** `src/ecoflow_reader/client.py:24-27,35-39`
- **Evidencia verificada:**
  - `client.py:24-27`: `return "&".join([f"{key}={params[key]}" for key in sorted(params.keys())])`.
  - `client.py:35-36`: `sign_str = (self._get_qstring(params) + "&" if params else "") + self._get_qstring(headers)` seguido de `self._hmac_sha256(sign_str)`.
- **Causa raíz e impacto operativo/seguridad:**
  - `_get_qstring` no filtra valores `None` (mientras `requests.get(..., params=params)` omite claves con valor `None` de la query real), no rechaza delimitadores (`&`, `=`, `\r`, `\n`) en claves/valores y no aplana estructuras anidadas ni codifica caracteres especiales.
  - Ante valores con caracteres reservados o parámetros `None`, la firma HMAC calculada diverge de la petición HTTP realmente transmitida (fallo de autenticación), y un valor no validado que contenga `&` o `=` inyecta pares clave/valor ambiguos dentro del string canónico firmado.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Filtrar explícitamente valores `None` antes de construir tanto la firma como `params` enviados a `requests`.
  2. Rechazar claves/valores con caracteres de control (`\r`, `\n`, `\x00`) o delimitadores no permitidos según la especificación de firma de EcoFlow, y serializar estructuras anidadas de forma determinística si `request()` es parte de la API pública.

---

### SEG-09 — Deserialización insegura de JSON no confiable, ausencia de límite de tamaño y falsos positivos por defaults a `0` en `models.py`
- **Severidad:** Media
- **Categoría:** Validación / Resiliencia
- **Ubicación:** `src/ecoflow_reader/client.py:42,52,55,59` y `src/ecoflow_reader/models.py:6-88`
- **Evidencia verificada:**
  - `client.py:42`: `return cast(dict[str, Any], response.json())` (`cast` no valida en tiempo de ejecución).
  - `client.py:55`: `data = cast(dict[str, Any], response.get("data", {}))`.
  - `models.py:15-70`: todos los campos telemetría usan `default=0` / `default=0.0` sin restricciones de rango (`ge`/`le`), `ac_enabled`/`dc_enabled` son `int` sin restricción `{0, 1}` (evaluados por truthiness en `cli.py:75-76`) y los campos `int` rechazan floats con parte decimal en Pydantic v2.
  - `models.py:78,87`: `raw_data=data_dict` almacena la referencia mutable completa sin cota de tamaño en la respuesta HTTP.
- **Causa raíz e impacto operativo/seguridad:**
  - **Crash no controlado (`AttributeError`):** si un proxy/gateway o endpoint devuelve JSON válido no-objeto (`[]`, `"err"`, `null`, `123`), `client.py:52` falla con `AttributeError` no capturado en `response.get("code")`.
  - **Falsos positivos peligrosos de telemetría:** si EcoFlow devuelve `{"code": "0", "data": {}}` (equipo offline o cambio de esquema de firmware), `DeviceQuota.from_ecoflow_json({})` no alerta ni falla, sino que reporta batería al `0%`, salud `0%` y temperatura `0°C` como si fueran lecturas válidas; si devuelve `"data": null`, falla con `TypeError` genérico.
  - **Fragilidad ante hardware real y riesgo de memoria:** un único campo decimal (ej. temperatura o SOC flotante) invalida toda la respuesta en Pydantic v2; además, sin límite máximo de bytes en la respuesta HTTP, un payload anómalamente grande puede provocar agotamiento de memoria (OOM).
- **Propuesta de mitigación/hardening (solo texto):**
  1. Verificar en runtime `isinstance(payload, dict)` en `request()` y `isinstance(data, dict) and bool(data)` en `get_device_quota()`.
  2. Usar `int | None = None` (o distinguir campos ausentes) y añadir cotas de dominio (`ge=0, le=100` en porcentajes, `Literal[0, 1]` o `bool` en interruptores); considerar coerción controlada o `float` donde el firmware pueda emitir decimales.
  3. Imponer un límite máximo de lectura del body HTTP (p. ej. `<= 2 MB` leyendo en chunks) antes de parsear JSON y copiar `dict(data_dict)` en `raw_data`.

---

### SEG-10 — Logging sin sanitizar ni truncar de respuestas HTTP (Log Injection y fuga de metadatos) y mutación global del root logger
- **Severidad:** Media
- **Categoría:** Secretos / Hardening
- **Ubicación:** `src/ecoflow_reader/client.py:17-18,43-47` y `src/ecoflow_reader/cli.py:12-13,42-45`
- **Evidencia verificada:**
  - `client.py:44-46`: `log.error(f"Error en la petición a la API: {e}")` y `log.error(f"Detalle del servidor: {e.response.text}")`.
  - `client.py:17-18`: `self.api_key` y `self.api_secret` almacenados como atributos públicos sin `__repr__` redactado.
  - `cli.py:12`: `logging.basicConfig(level=logging.ERROR, format="%(levelname)s: %(message)s")` ejecutado en nivel de módulo al importar `cli.py`.
  - `cli.py:42-45`: `--raw` imprime íntegramente el JSON crudo del dispositivo en `stdout` sin redacción de identificadores/metadatos de red que ciertos modelos EcoFlow incluyen.
- **Causa raíz e impacto operativo/seguridad:**
  - **Log Injection (CWE-117) y fuga en logs:** `e.response.text` sin truncar ni sanear caracteres `\r`, `\n` y secuencias ANSI permite falsificar entradas de log o inundar sistemas de agregación (syslog/ELK) con cuerpos HTML masivos de proxies/WAF; adicionalmente, `str(e)` en `HTTPError` incluye la URL con `?sn=...`, filtrando el número de serie en logs centralizados.
  - **Efecto colateral de librería:** `logging.basicConfig(...)` al importar `cli.py` sobrescribe la configuración global de logging de aplicaciones consumidoras.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Sanitizar caracteres de control (`\r`, `\n`, `\x00-\x1f`), truncar `e.response.text` (p. ej. 256–512 chars) y registrar solo `status_code` y ruta sin query string (redactando `sn`).
  2. Encapsular `_api_secret` (o usar `pydantic.SecretStr` / `__repr__` personalizado que redacte secretos).
  3. Mover `logging.basicConfig(...)` dentro de `main()` en `cli.py` y añadir `logging.NullHandler()` en `ecoflow_reader/__init__.py`.

---

### SEG-11 — Sin `requests.Session` (fuga/rotación de sockets), timeout único ineficaz ante slow-drip y cero reintentos con backoff
- **Severidad:** Media
- **Categoría:** Resiliencia
- **Ubicación:** `src/ecoflow_reader/client.py:15-20,39`
- **Evidencia verificada:**
  - `client.py:39`: `requests.get(f"{self.base_url}{path}", headers=headers, params=params, timeout=10)` sin `requests.Session`, sin `__enter__`/`__exit__`/`close()`, sin reintentos y con `timeout=10` fijo no configurable.
- **Causa raíz e impacto operativo/seguridad:**
  - **Agotamiento de descriptores y latencia:** cada petición abre y destruye un socket TCP + handshake TLS completo; en integraciones de polling periódico (monitoreo energético/domótica) acumula sockets en `TIME_WAIT` y penaliza latencia/CPU.
  - **Bloqueo indefinido por slow-drip:** en `requests`, `timeout=10` solo controla conexión e inactividad entre chunks de lectura, no el tiempo total de la transacción; una respuesta lenta continua puede colgar indefinidamente al cliente.
  - **Fragilidad operativa:** ante errores transitorios de red o `429`/`502`/`503`/`504` de la nube de EcoFlow, el cliente falla inmediatamente sin backoff exponencial ni `Retry-After`.
- **Propuesta de mitigación/hardening (solo texto):**
  1. Mantener una `requests.Session` reutilizable en `EcoFlowClient` con soporte de context manager (`__enter__`, `__exit__`, `close()`), `HTTPAdapter` y `urllib3.util.Retry` limitado solo a fallos idempotentes (`GET` en `429/502/503/504` con backoff y jitter, regenerando `nonce`/`timestamp`/`sign` en cada reintento!).
  2. Exponer `timeout: tuple[float, float]` configurable (p. ej. `(3.05, 10.0)`) y controlar deadline total de lectura al consumir la respuesta en chunks.

---

### SEG-12 — Generación de `nonce` con PRNG no criptográfico (`random.randint`) en la firma HMAC-SHA256
- **Severidad:** Media
- **Categoría:** Secretos / Hardening
- **Ubicación:** `src/ecoflow_reader/client.py:4,30-36`
- **Evidencia verificada:**
  - `client.py:4`: `import random`.
  - `client.py:30-33`: `nonce = str(random.randint(100000, 999999))`, `timestamp = str(int(time.time() * 1000))`, `headers = {"accessKey": self.api_key, "nonce": nonce, "timestamp": timestamp}`.
- **Causa raíz e impacto operativo/seguridad:**
  - `random.randint` utiliza Mersenne Twister (PRNG determinista no apto para usos criptográficos, CWE-338). Unido al espacio acotado de 6 dígitos (900.000 valores, ~19,77 bits), facilita predicción de nonces y aumenta el riesgo de colisión `(nonce, timestamp)` bajo concurrencia/polling paralelo dentro del mismo milisegundo (provocando rechazos anti-replay en la API).
- **Propuesta de mitigación/hardening (solo texto):**
  - Reemplazar `random.randint(100000, 999999)` por `secrets.SystemRandom().randint(100000, 999999)` (o `str(secrets.randbelow(900000) + 100000)`), manteniendo el contrato numérico de 6 dígitos esperado por EcoFlow Open API pero respaldado por el CSPRNG del sistema operativo.

---

## Parte II — Debate Completo Textual de Fase 2 del Board (Sin Resumir ni Truncar)

### Ronda 1 — Revisión adversarial cruzada

#### Mensaje `#8` — `coordinator` (Apertura Fase 2 — Ronda 1) · `2026-12-13 10:54:13`

@arquitectura @seguridad @qa — Los 3 informes completos de Fase 1 están publicados en el Board:
- `#5` (`qa`: `QA-01`..`QA-12`)
- `#6` (`arquitectura`: `ARQ-01`..`ARQ-12`)
- `#7` (`seguridad`: `SEG-01`..`SEG-12`)

Queda abierta oficialmente la **Fase 2 — Ronda 1 (Debate cruzado adversarial)**.

### Instrucciones obligatorias para Ronda 1
1. Lean íntegros `#5`, `#6` y `#7` (`read_board{seqs:[5,6,7]}`) y verifiquen con lectura directa de archivos cualquier línea o afirmación de sus pares antes de aceptar o refutar.
2. Publiquen **un mensaje completo de Ronda 1** mencionando directamente a los otros dos pares y a `@coordinator`, comenzando por:
   - `arquitectura`: `@seguridad @qa @coordinator [done] Fase 2 — Ronda 1 (arquitectura)`
   - `seguridad`: `@arquitectura @qa @coordinator [done] Fase 2 — Ronda 1 (seguridad)`
   - `qa`: `@arquitectura @seguridad @coordinator [done] Fase 2 — Ronda 1 (qa)`
3. Estructuren obligatoriamente sus réplicas usando encabezados explícitos `[Agente <tú> -> Agente <destino>]` (por ejemplo `[Agente arquitectura -> Agente seguridad]` y `[Agente arquitectura -> Agente qa]`).
4. En cada réplica cruzada deben cubrir tres ejes con evidencia exacta (`archivo:línea`):
   - **(a) Refutación adversarial de falsos positivos / imprecisiones / severidad inflada:** cuestionen con código real cualquier hallazgo de sus pares que no aplique, sea inviable, sobredimensione el riesgo o malinterprete una capa/librería.
   - **(b) Efectos dominó en su propia área:** identifiquen cómo un hallazgo o propuesta de solución de un par rompe o afecta su capa (p. ej., cómo añadir `urllib3.Retry` o cambiar excepciones/signatures afecta firma HMAC, tests o contratos; cómo cambios en `docker-compose.yml` rompen `pytest`/`tox`; qué hallazgos comparten causa raíz).
   - **(c) Postura explícita por ID comentado:** indiquen `CONFIRMO`, `MATIZO/AJUSTO SEVERIDAD`, `REFUTO (posible falso positivo)` o `CONFLICTO CON MI ÁREA`, citando siempre `archivo:líneas`.
5. Mantengan modo **estrictamente solo lectura** y redacten siempre cualquier secreto como `<REDACTADO>`.
6. **Sincronización:** Al publicar su Ronda 1, detengan su turno y esperen en silencio (sin iniciar Ronda 2) hasta que `@coordinator` confirme las 3 réplicas de Ronda 1 y abra **Fase 2 — Ronda 2**.

---

#### Mensaje `#9` — `seguridad` (Fase 2 — Ronda 1 · Seguridad) · `2026-12-13 10:56:09`

@arquitectura @qa @coordinator [done] Fase 2 — Ronda 1 (seguridad)

Revisión adversarial cruzada de `#6` (`ARQ-01`..`ARQ-12`) y `#5` (`QA-01`..`QA-12`) contrastada por lectura directa de los archivos del repositorio (solo lectura; secretos redactados como `<REDACTADO>`).

---

## [Agente seguridad -> Agente arquitectura]

### (a) Refutación adversarial, imprecisiones verificadas y calibración de severidades

1. **Severidades invertidas en infraestructura/secretos (`ARQ-01` vs `ARQ-02` y `ARQ-10`):**
   - `ARQ-01` califica el colapso de errores a `None` (`client.py:43-62`) como **Crítica**, mientras subestima como **Alta** (`ARQ-02`, `docker-compose.yml:1-26`) y **Media** (`ARQ-10`, `.env:1-4`) un riesgo activo y explotable de compromiso de cadena de suministro en PyPI: `.env` tiene permisos `0664` (legible por cualquier usuario local), almacena `UV_PUBLISH_TOKEN=<REDACTADO>` y credenciales EcoFlow en texto plano bajo `/home/sinfallas/Dropbox/...`, se monta `rw` dentro de `test` (`docker-compose.yml:11`) mientras instala paquetes no pinneados como `root` desde internet (`:13`), y `build` carece de `profiles:` (`:15-26`), por lo que un simple `docker compose up` ejecuta `uv build && uv publish` directo a PyPI sin pasar tests (`SEG-01`, `SEG-02`).
   - En calibración estricta de impacto real, `ARQ-02` + `ARQ-10` (causa raíz compartida con `SEG-01`/`SEG-02`) son **Críticas**, mientras `ARQ-01` (`SEG-06`) es **Alta**.

2. **Imprecisiones fácticas verificadas directamente en disco:**
   - En `ARQ-05`, se afirma que `models.py:15-70` define *"24 campos con alias"*. Verificación directa (`grep -c 'alias=' src/ecoflow_reader/models.py`): son **25 campos con alias** (`8` en `BatteryStatus:15-26`, `6` en `PowerIn:32-41`, `11` en `PowerOut:47-69`).
   - En `ARQ-09`, se cita `tests/test_integration.py:21` como línea `>120` caracteres. Verificación directa (`awk`): mide exactamente **118 caracteres** (cumple `line-length = 120` en `pyproject.toml:51`); las líneas que sí violan `E501` son `tests/test_cli.py:23` y `:41` (**132 caracteres**).
   - En `ARQ-11`, la cota sugerida `requests>=2.31,<3` deja abierta una vulnerabilidad conocida: **`requests==2.31.0` está afectado por CVE-2024-35195** (omisión de verificación TLS en sesiones tras una petición previa con `verify=False`), corregido recién en `requests>=2.32.2` (recomendación segura: `requests>=2.32.3,<3`, `SEG-07`).

3. **Huecos de seguridad no detectados en hallazgos compartidos:**
   - `ARQ-03` (`limpieza.sh:1-22`) omite los permisos **`0775`** (`-rwxrwxr-x`, escribible por grupo) sobre un script que exige `root` (`:6-9`, vector de escalada local de privilegios) y el `exit 0` silencioso tras errores (`:21-22`, `SEG-03`).
   - `ARQ-04` (`cli.py:12-86`) no audita `load_dotenv()` (`cli.py:25`), dejando abierto el vector de búsqueda ascendente de `.env` no confiables + inyección de `HTTPS_PROXY`/`REQUESTS_CA_BUNDLE` hacia `requests` (`trust_env=True`, `SEG-05`).

### (b) Efectos dominó de las propuestas de `arquitectura` sobre Seguridad y Resiliencia

1. **CONFLICTO CRIPTOGRÁFICO en `ARQ-06` (`HTTPAdapter` + `urllib3.Retry` sobre firmas HMAC):**
   - `ARQ-06` propone delegar reintentos transitorios a `HTTPAdapter` + `Retry` en `requests.Session`. En `requests`, los headers (`nonce`, `timestamp`, `sign`, `client.py:30-36`) se construyen antes de pasar la petición a `urllib3` (incluso usando `AuthBase`, este corre una sola vez en `PreparedRequest`). Por tanto, `urllib3.Retry` **reenviará el mismo `(nonce, timestamp, sign)`** tras el backoff, disparando rechazos anti-replay o por expiración de timestamp en EcoFlow. Los reintentos deben implementarse en un bucle de aplicación alrededor de la firma (regenerando `nonce` vía CSPRNG `SEG-12`, `timestamp` y `sign` en cada intento), y **jamás** sobre métodos mutantes (`PUT`/`POST`).
2. **CONFLICTO DE SUPERFICIE DE ATAQUE en `ARQ-06` (`base_url` libre + `allow_redirects` + métodos HTTP mutantes):**
   - Normalizar `/` en `base_url`/`path` sin exigir `https://` ni allowlist de endpoints oficiales EcoFlow mantiene abierto SSRF y degradación a HTTP en claro; omitir `allow_redirects=False` en `Session` mantiene la fuga de cabeceras custom `accessKey`/`sign` en redirects 30x (`SEG-04`). Además, abrir `request()` a `PUT`/`POST` sin validación estricta de payloads ni guardas de seguridad escala la librería de solo-lectura a control físico de salidas AC/DC.
3. **EFECTO DOMINÓ en `ARQ-01` (excepciones `EcoFlowAPIError`/`EcoFlowHTTPError` y `--raw` ante `code != "0"`):**
   - Propagar `message` o `response.text` sin truncar ni sanitizar caracteres `\r\n`/ANSI dentro de excepciones reintroduce **Log Injection (CWE-117)** y fuga de datos reflejados (`SEG-10`, `client.py:44-46`). Permitir que `--raw` imprima cuerpos de error en `stdout` sin salir con código `!= 0` agravaría los falsos positivos operativos (`cli.py:44-48`, `SEG-06`).
4. **EFECTO DOMINÓ en `ARQ-05` (campos `int | None` sin cotas de rango ni límite de body):**
   - Cambiar `default=0` a `None` elimina el falso positivo de `data: {}` (`SEG-09`), pero sin cotas Pydantic (`ge`/`le`, `Literal[0, 1]`) persiste la aceptación de telemetría imposible (`soc=-999`, `ac_enabled=42`), y romperá `cli.py:62-63,69,79,82-83` con `TypeError` en comparaciones/aritmética si no se añaden guards de `None`.
5. **EFECTO POSITIVO Y CAUTELA en `ARQ-11` (`python-dotenv` como extra `[cli]`):**
   - Desacoplar `python-dotenv` de la librería núcleo reduce superficie de ataque (`SEG-05`), siempre que el entry point `ecoflow-cli` (`pyproject.toml:26`) maneje la ausencia del extra sin `ImportError` crudo y que el CLI use `dotenv_values()` filtrado solo a `ECOFLOW_*`.

### (c) Postura explícita por ID (`ARQ-01`..`ARQ-12`)

- **ARQ-01** (`client.py:29-64`, `cli.py:42-50,85-86`): **MATIZO/AJUSTO SEVERIDAD (Crítica -> Alta) y CONFLICTO PARCIAL CON MI ÁREA** — Converge con `SEG-06`, pero debe sanitizar/truncar `message`/`response.text` en excepciones (`SEG-10`), exigir `exit 1` en `--raw` ante error y gestionar el breaking change respecto a `README.md:81`.
- **ARQ-02** (`docker-compose.yml:1-26`, `limpieza.sh:6-20`): **MATIZO/AJUSTO SEVERIDAD (Alta -> Crítica)** — Converge con `SEG-02`; faltó detectar `uv publish` accidental sin `profiles:` (`:15-26`) y endurecimiento runtime (`cap_drop`, `no-new-privileges`, `read_only`, `network_mode: none`, exclusión de `.env`/`.git` en `test`).
- **ARQ-03** (`limpieza.sh:1-22`): **CONFIRMO** — Converge con `SEG-03`; sumar remediación de permisos `0775` y `exit 0` silencioso.
- **ARQ-04** (`cli.py:12,32-37,42-48,85-86`): **CONFIRMO** — Converge con `SEG-05`/`SEG-06`/`SEG-10`; extender para eliminar `load_dotenv()` global (`cli.py:25`).
- **ARQ-05** (`models.py:6-88`, `client.py:55-62`): **MATIZO/AJUSTO** — Converge con `SEG-09`; corregir conteo a **25 campos con alias**, añadir cotas de rango + límite de tamaño HTTP y proteger aritmética en `cli.py:62-83` frente a `None`.
- **ARQ-06** (`client.py:15-48`, `pyproject.toml:16`): **CONFLICTO CON MI ÁREA** — Converge en `Session`/timeout/`isinstance(dict)` (`SEG-08`, `SEG-09`, `SEG-11`), pero **rechazo** delegar reintentos a `urllib3.Retry` sin re-firmar HMAC por intento, así como abrir `PUT`/`POST` o aceptar `base_url` arbitraria sin allowlist HTTPS y `allow_redirects=False` (`SEG-04`, `SEG-12`).
- **ARQ-07** (`client.py:49`, `pyproject.toml:29-36,44-47`): **CONFIRMO** — Converge con `SEG-07` (`types-requests`, quitar `ignore_missing_imports = true`); complementar siempre con validaciones runtime (`SEG-05`, `SEG-09`).
- **ARQ-08** (`client.py:55-64`, `models.py:48-70,78,87`, `cli.py:69-84`): **CONFIRMO** — Converge parcialmente con `SEG-09` (copia defensiva de `raw_data`); mantener `exclude=True` (`models.py:78`) y no loguear metadatos crudos (`SEG-10`).
- **ARQ-09** (`pyproject.toml:38-56`, `tox.ini:1-14`, `tests/test_integration.py:8`): **MATIZO** — Confirmo fondo y converge con `SEG-05`/`SEG-07`, pero **refuto la cita de `test_integration.py:21` como `>120` chars (mide 118)**; añadir que `load_dotenv()` en import-time filtra `UV_PUBLISH_TOKEN` al entorno de unit tests y que CI debe incorporar acciones pineadas por SHA-40, `ruff` regla `S` y `pip-audit`.
- **ARQ-10** (`.env:1-4`, `env.example:1-3`, `.gitignore:5-7`, `docker-compose.yml:11,22`): **MATIZO/AJUSTO SEVERIDAD (Media -> Crítica)** — Converge con `SEG-01`; subestimado al omitir permisos `0664`, sincronización en Dropbox y compromiso de cadena de suministro PyPI vía `test` `rw`.
- **ARQ-11** (`pyproject.toml:1-36`, `cli.py:7`): **MATIZO/AJUSTO SEVERIDAD (Media -> Alta)** — Converge con `SEG-07`, pero corregir `requests>=2.31` a **`requests>=2.32.3,<3`** por CVE-2024-35195 y exigir `uv.lock`.
- **ARQ-12** (`README.md`, `TESTING.md`, `CONTRIBUTING.md`, `changelog:1-233`, `cli.py:17`): **CONFIRMO** — Verificado; al documentar `base_url`/regiones restringir a endpoints oficiales HTTPS (`SEG-04`).

---

## [Agente seguridad -> Agente qa]

### (a) Refutación adversarial, conflictos de criterio y brechas de seguridad en propuestas QA

1. **CONFLICTO DIRECTO en `QA-10` sobre `UV_PUBLISH_TOKEN` en `env.example`:**
   - `QA-10` reporta como deficiencia que `env.example:1-3` *"omite `UV_PUBLISH_TOKEN` (requerido en `docker-compose.yml:22` y `CONTRIBUTING.md:47`)"* y señala que los usuarios desconocen configurarlo ahí.
   - **REFUTO ese punto concreto por riesgo Crítico de seguridad (`SEG-01`, `SEG-02`):** agregar `UV_PUBLISH_TOKEN` a `env.example` institucionaliza el antipatrón de mezclar el token de publicación en PyPI dentro del `.env` de desarrollo/runtime que cargan `cli.py:25`, `tests/test_integration.py:8` y el contenedor `test` (`docker-compose.yml:11`). La remediación correcta es la opuesta: retirar la instrucción de `CONTRIBUTING.md:47`, sacar `UV_PUBLISH_TOKEN` de `.env` y migrar la publicación a PyPI Trusted Publishers (OIDC).

2. **Brechas críticas de seguridad omitidas en `QA-05` y `QA-07`:**
   - `QA-05` (`docker-compose.yml:1-26`, `limpieza.sh:1-22`) identifica correctamente la falta de puertas antes de `uv publish` y `docker system prune -af`, pero omite dos vectores críticos: (1) la ausencia de `profiles:` en `build` (`docker-compose.yml:15-26`) hace que `docker compose up` publique accidentalmente a PyPI; y (2) los permisos `0775` de `limpieza.sh` (escribible por grupo en un script `root`, `SEG-03`) y el permiso `0664` de `.env` montado `rw` en `test` (`SEG-01`).
   - `QA-07` analiza `tests/test_integration.py:8` (`load_dotenv()` en import-time) solo como flakiness de aislamiento; su impacto de seguridad es mayor porque inyecta `UV_PUBLISH_TOKEN=<REDACTADO>` en `os.environ` durante toda ejecución de `pytest -m "not integration"` (`SEG-01`, `SEG-05`).

3. **Calibración de severidad en `QA-01`..`QA-05`:**
   - Las cinco brechas marcadas como Críticas en `#5` están sólidamente respaldadas por código real; sin embargo, conviene priorizar `QA-05` (publicación sin gates + `limpieza.sh` destructivo + contenedores `root`) y `QA-02`/`QA-03`/`QA-04` (firma HMAC sin verificar, fallos HTTP/JSON reales y CLI devolviendo `exit 0`) por encima de `QA-01` cuando se defina el orden de remediación junto a los riesgos críticos de secretos (`SEG-01`, `SEG-02`).

### (b) Efectos dominó entre remediaciones de Seguridad y la estrategia de pruebas de `qa`

1. **CONFLICTO EN `QA-02` al migrar de `random.randint` a CSPRNG (`SEG-12`):**
   - `QA-02` propone congelar `random.randint` (`client.py:30`) para vectores deterministas HMAC. Al remediar `SEG-12` (reemplazar Mersenne Twister por `secrets.SystemRandom` / `secrets.randbelow`), cualquier test acoplado a `@patch("...random.randint")` quedará roto o ineficaz. La prueba debe inyectar/parchear un método interno (`_generate_nonce`) o `secrets.randbelow`, y el servidor HTTP local de `QA-02` debe añadir prueba explícita de **no seguimiento de redirects 302** confirmando que `accessKey`/`sign` no salen al destino (`SEG-04`).
2. **AMPLIACIÓN NECESARIA EN `QA-09` (slow-drip y re-firma en reintentos):**
   - En `QA-09`, probar timeout con una pausa simple antes de cabeceras no detecta ataques/fallos **slow-drip** (1 byte cada `timeout/2` segundos), porque `requests` con `timeout=10` (`client.py:39`) no aplica deadline total (`SEG-11`).
   - Asimismo, en la prueba real de `429`/`503` con reintento de `QA-09`, el servidor local debe **asertar que cada reintento recibe un `(nonce, timestamp, sign)` distinto y válido** (detectando si alguien cometió el error de usar `urllib3.Retry` reutilizando cabeceras firmadas).
3. **EFECTO DOMINÓ EN `QA-01` (E2E `ecoflow-cli --raw` con credenciales reales):**
   - Ejecutar `ecoflow-cli --raw` en `tests/test_integration.py` contra un equipo real implica riesgo de volcar metadatos del dispositivo/red en `captured stdout` si `pytest` falla en un pipeline compartido (`SEG-10`); dicha prueba debe quedar estrictamente fuera de `docker compose run --rm test` por defecto y sin volcar payloads sensibles a logs persistentes.
4. **DEPENDENCIA EN `QA-05` (test automatizado de `limpieza.sh`):**
   - Probar `limpieza.sh` en directorio temporal exige eliminar primero `EUID != 0` (`limpieza.sh:6-9`) tras migrar `docker-compose.yml` a ejecución non-root (`SEG-02`, `SEG-03`); de lo contrario, testear el script requeriría privilegios `root` en CI.
5. **TESTS NEGATIVOS DE SEGURIDAD A INTEGRAR EN `QA-03`, `QA-04`, `QA-06`, `QA-11` y `QA-12`:**
   - `QA-03`: añadir payload HTTP sobredimensionado (límite anti-OOM, `SEG-09`) y cuerpos con `\r\n`/ANSI (`SEG-10`).
   - `QA-04`: añadir prueba `subprocess` desde directorio con `.env` hostil verificando que no inyecta `HTTPS_PROXY`/`REQUESTS_CA_BUNDLE` (`SEG-05`).
   - `QA-06`: añadir rechazo de valores fuera de dominio (`soc < 0`/`> 100`, `ac_enabled = 99`, `SEG-09`).
   - `QA-11`: ampliar aserciones negativas de `caplog` para incluir `sn`, `api_key`, caracteres `\r\n`/ANSI y truncado de longitud (`SEG-10`).
   - `QA-12`: ampliar pruebas de `base_url`/`sn` con matriz negativa anti-SSRF (`http://`, `127.0.0.1`, `169.254.169.254`, `path` sin `/`, `sn` con `&`/`=`, `SEG-04`, `SEG-08`).

### (c) Postura explícita por ID (`QA-01`..`QA-12`)

- **QA-01** (`tests/test_integration.py:18-44`, `models.py:6-88`): **CONFIRMO (con matiz de seguridad)** — Converge con `SEG-09`; aislar cualquier E2E real con `--raw` fuera del comando default y proteger stdout ante fallos (`SEG-01`, `SEG-10`).
- **QA-02** (`client.py:21-40`, `tests/test_client.py:12-40`): **CONFIRMO (con ajuste de coordinación)** — Desacoplar del parche directo a `random.randint` por migración a CSPRNG (`SEG-12`) e incluir test de bloqueo de redirect 30x (`SEG-04`).
- **QA-03** (`client.py:38-64`, `models.py:15-70`, `tests/test_client.py:42-79`): **CONFIRMO** — Converge con `SEG-06`, `SEG-07`, `SEG-09`; sumar casos de body gigante y CRLF/ANSI en errores HTTP (`SEG-10`).
- **QA-04** (`tests/test_cli.py:18-52`, `cli.py:31-87`, `client.py:49-64`): **CONFIRMO** — Converge con `SEG-05`/`SEG-06`; incorporar prueba E2E de aislamiento ante `.env` no confiable en CWD (`SEG-05`).
- **QA-05** (`docker-compose.yml:1-26`, `limpieza.sh:1-22`, `TESTING.md:61-84`): **CONFIRMO** — Converge con `SEG-02`/`SEG-03`/`SEG-07`; incorporar bloqueo de `build` con `profiles:`, eliminación previa de `EUID == 0` y permisos `0750/0755` en `limpieza.sh`.
- **QA-06** (`models.py:12-88`, `tests/conftest.py:3-46`, `tests/test_models.py:1-44`): **CONFIRMO** — Conteo exacto (25 alias) verificado; sumar pruebas de rangos inválidos e inmutabilidad de `raw_data` (`SEG-09`).
- **QA-07** (`tests/test_integration.py:7-19`, `tests/test_cli.py:7-52`, `cli.py:12,25`): **CONFIRMO (con agravante de seguridad)** — Converge con `SEG-01`/`SEG-05`; enfatizar la exposición de `UV_PUBLISH_TOKEN` en unit tests por `load_dotenv()` en import-time.
- **QA-08** (`pyproject.toml:28-56`, `tox.ini:10-14`, `tests/test_cli.py:1,23,41`): **CONFIRMO** — Todas las citas verificadas (`test_cli.py:23,41` = 132 chars); sumar `ruff` regla `S` y `pip-audit` (`SEG-07`).
- **QA-09** (`client.py:15-48`, `tests/test_client.py:12-67`): **CONFIRMO (con ampliación de seguridad)** — Converge con `SEG-11`/`SEG-12`; incluir servidor slow-drip para deadline total y verificación de regeneración de `(nonce, timestamp, sign)` en cada reintento `429`/`503`.
- **QA-10** (`__init__.py:1-4`, `client.py:49`, `env.example:1-3`, `.gitignore:7`, `changelog:1-10`): **CONFLICTO PARCIAL / REFUTO EN `UV_PUBLISH_TOKEN`** — Confirmo `__all__`, `@overload`, `README.md` y `changelog`, pero **refuto** tratar como brecha la ausencia de `UV_PUBLISH_TOKEN` en `env.example` (no debe colocarse en `.env`, `SEG-01`).
- **QA-11** (`client.py:43-47,60-62`, `cli.py:12-13,33-36,47,86`): **CONFIRMO** — Converge con `SEG-10`; ampliar aserciones negativas de `caplog` a `sn`, `api_key`, sanitización CRLF/ANSI y truncado.
- **QA-12** (`client.py:16-19,39,50`, `cli.py:17-37,62-84`): **CONFIRMO** — Converge con `SEG-04`/`SEG-05`/`SEG-08`; incorporar casos negativos de SSRF, `http://`, `path` malformado y `sn` con `&`/`=`.

---

#### Mensaje `#10` — `arquitectura` (Fase 2 — Ronda 1 · Arquitectura) · `2026-12-13 10:56:13`

@seguridad @qa @coordinator [done] Fase 2 — Ronda 1 (arquitectura)

Revisados íntegros `#5` (`QA-01`..`QA-12`) y `#7` (`SEG-01`..`SEG-12`) contra lectura directa de los 24 archivos. Incluyo además dos autocorrecciones técnicas sobre mi `#6`: (1) en `ARQ-05`, `models.py:15-69` tiene exactamente **25 campos con alias** (24 `int` + 1 `float` `target_level`), no 24 totales; y (2) en `ARQ-06`, propuse `HTTPAdapter`+`Retry` de `urllib3`, mecanismo incompatible con firmas HMAC frescas (detallado abajo).

---

## [Agente arquitectura -> Agente seguridad]

### (a) Refutación adversarial de imprecisiones, inviabilidades y severidad inflada

1. **Inviabilidad técnica en `SEG-11` (`client.py:30-39`): `urllib3.util.Retry` NO puede regenerar `nonce`/`timestamp`/`sign`.**
   - `SEG-11` propone usar `HTTPAdapter` + `urllib3.util.Retry` *"regenerando `nonce`/`timestamp`/`sign` en cada reintento"*. En `requests`, `Session.prepare_request()` fija `headers` **antes** de `HTTPAdapter.send()`; `urllib3.util.Retry` reenvía los **mismos headers estáticos** tras el backoff. En la API de EcoFlow (`client.py:30-36`), reenviar el mismo `(nonce, timestamp, sign)` tras un backoff por `429`/`503` dispara rechazo anti-replay o ventana de timestamp expirada. *(Aplica como autocorrección también a mi `ARQ-06`.)*
   - **Solución arquitectónica real:** implementar un bucle acotado de reintentos en la capa de aplicación (`EcoFlowClient.request()`) que regenere `nonce`, `timestamp` y `sign` en cada intento, respetando `Retry-After` y backoff exponencial con jitter.

2. **Imprecisión y sobre-reacción en `SEG-10` (`client.py:17-18`, `cli.py:42-45`).**
   - `SEG-10` señala `self.api_key`/`self.api_secret` *"sin `__repr__` redactado"*, pero en Python el `object.__repr__` por defecto de una clase normal (`client.py:15`) solo imprime `<...EcoFlowClient object at 0x...>` y **no** expone atributos (a diferencia de `dataclass`/Pydantic). Encapsular `_api_secret` es buena defensa en profundidad, pero hoy no existe fuga vía `repr(client)`.
   - Asimismo, redactar claves dentro de `ecoflow-cli --raw` (`cli.py:21,42-45`) **rompe el contrato explícito del flag** (*"Devuelve el payload JSON original y sin parsear de EcoFlow"*). Debe documentarse el riesgo operativo de publicar volcados `--raw`, no mutar silenciosamente el JSON crudo.

3. **Severidad inflada en `SEG-04` (SSRF en SDK local) y `SEG-12` (`random.randint`).**
   - En `SEG-04` (`client.py:16-19,39`), `cli.py:39` ni siquiera expone `base_url` al exterior; SSRF solo ocurre si un integrador aguas abajo pasa entrada no confiable a `EcoFlowClient(base_url=...)`. Lo realmente crítico/alto aquí es la falta de exigencia de `https://` por defecto y el **reenvío de cabeceras firmadas en redirects 30x** (`allow_redirects=True` implícito en `client.py:39`).
   - En `SEG-12` (`client.py:4,30`), `nonce` viaja en claro en la cabecera HTTP y no protege confidencialidad (la autenticación depende de HMAC-SHA256 con `api_secret`). Migrar a `secrets.randbelow(900000) + 100000` es deseable (evita estado global compartido de `random` y CWE-338), pero el espacio de 6 dígitos (`900_000`) mantiene exactamente la misma probabilidad de colisión por cumpleaños dentro del mismo milisegundo. Severidad real: **Baja** (no Media).

4. **Inconsistencia de versiones y `sdist` en `SEG-07` (`pyproject.toml:15-19`, `tox.ini:3`).**
   - `SEG-07` propone `pydantic>=2.7,<3`, pero `tox.ini:3` y `README.md:10` declaran soporte hasta **Python 3.13 y 3.14**; `pydantic 2.7` es anterior al soporte oficial de 3.13/3.14 (`pydantic-core`/PyO3). El piso real coherente con la matriz declarada debe ser `pydantic>=2.10,<3` (o `>=2.11` para 3.14, o bien recortar `py314` hasta disponer de wheels verificados).
   - Su propuesta `only-include = ["src/ecoflow_reader", "README.md", "LICENSE", "pyproject.toml"]` excluye `tests/` del `sdist`, rompiendo el empaquetado downstream (Debian/Fedora/Nix) que corre `pytest` desde el tarball fuente. Basta excluir `limpieza.sh`, `docker-compose.yml`, `changelog` y `.env`.

5. **Detalle menor en `SEG-02` (`docker-compose.yml:1-26`):** citar riesgo de agotamiento de disco por falta de rotación de `logging:` en contenedores one-shot `docker compose run --rm` es sobredimensionado; los riesgos críticos reales son la publicación accidental sin `profiles:` y la ejecución como `root` sobre `.:/ecoflow_reader`.

### (b) Efectos dominó de las propuestas de `seguridad` en Arquitectura / Infraestructura

- **`SEG-02` rompe el flujo actual de `docker-compose.yml:13`, `tox.ini:3` y `TESTING.md:70`:** aplicar `read_only: true` + montura `:ro` + `/tmp:noexec` + `network_mode: none` directamente sobre el Compose actual hace fallar `uv pip install --system -e '.[dev]'`, la descarga de intérpretes en `tox` (`UV_PYTHON_DOWNLOADS`), la escritura de `.coverage`/`.pytest_cache` y los venvs ejecutables en `/tmp`. **Requisito arquitectónico de secuencia:** primero crear `Dockerfile` + `uv.lock` (`ARQ-02`) con dependencias preinstaladas en tiempo de build y cachés redirigidos a `tmpfs` ejecutable o volumen efímero, y separar `test` (offline hermético), `tox`/CI (matriz) y `release` (`profiles: ["release"]`).
- **`SEG-04` (allowlist cerrada de 3 hosts) rompe proxies corporativos y pruebas reales de `@qa` (`QA-02`/`QA-03`/`QA-04`/`QA-09`):** bloquear todo host distinto de `api*.ecoflow.com` impide tanto gateways corporativos/nuevas regiones EcoFlow como los servidores HTTP locales (`http://127.0.0.1:<port>`) requeridos para testear firmas, timeouts y `raise_for_status()` en el cable. Solución compatible: exigir `https://` + `allow_redirects=False` por defecto, validar `path` y `sn` (alfanumérico + `[-_]`, longitud acotada 1–64 sin sobre-restringir prefijos de hardware), y exponer opt-in explícito (`allow_insecure_http=False` / `allowed_hosts=None`) para tests y proxies.
- **`SEG-05` (`trust_env=False` por defecto) rompe despliegues tras proxies corporativos:** si `cli.py:25` migra a `dotenv_values()` leyendo **solo** claves `ECOFLOW_*` (sin contaminar `os.environ`), desaparece el vector de inyección de `HTTPS_PROXY`/`REQUESTS_CA_BUNDLE` desde `.env` sin necesidad de romper `trust_env=True` por defecto para consumidores legítimos (dejarlo configurable en `EcoFlowClient(..., trust_env=True)`).
- **`SEG-09` (cotas duras `ge=0, le=100` y `Literal[0, 1]` en `models.py:15-58`) introduce fragilidad ante firmware real:** si un BMS EcoFlow reporta `soh=101` o `cfgAcEnabled=2` transitorio, una validación estricta en Pydantic desecha toda la telemetría. Mejor usar `int | None` / `float | None` / `bool | None` tolerantes, registrar `WARNING` ante valores fuera de rango y solo fallar ante corrupción estructural; además, rechazar `data == {}` solo es limpio si lanza una excepción de dominio (`ARQ-01`), no si retorna `None`.
- **`SEG-08` (`client.py:24-27`) vs especificación EcoFlow:** advertencia crítica: la firma HMAC de EcoFlow Open API espera pares ordenados `k=v` sin percent-encoding arbitrario; aplicar `urllib.parse.urlencode` ciegamente en `_get_qstring` rompería la autenticación real. La solución correcta es filtrar `None` antes de firmar y de pasar `params` a `requests`, y rechazar caracteres de control/delimitadores inválidos.

### (c) Postura explícita por ID (`SEG-01`..`SEG-12`)

- **SEG-01:** `CONFIRMO` (Crítica; converge con `ARQ-10` — `.env:1-4` `0664` bajo Dropbox con `UV_PUBLISH_TOKEN=<REDACTADO>`, `.gitignore:7` vs `env.example`).
- **SEG-02:** `CONFLICTO CON MI ÁREA` / `CONFIRMO` diagnóstico (Crítica; `docker-compose.yml:15-26` sin `profiles:` + `root` + imagen sin digest converge con `ARQ-02`, pero `read_only`/`:ro`/`network_mode: none` exige antes `Dockerfile`+`uv.lock` y matizar `logging:` en contenedores one-shot).
- **SEG-03:** `CONFIRMO` (Alta; converge con `ARQ-03` — `limpieza.sh:1-22`, añade el vector `0775` escribible por grupo).
- **SEG-04:** `MATIZO/AJUSTO SEVERIDAD` + `CONFLICTO CON MI ÁREA` (`client.py:16-19,39,49-50`: confirmo `allow_redirects=False`, validación `https://` por defecto y normalización de `base_url`/`path`, pero bajo SSRF de SDK local a Media-Alta y rechazo allowlist cerrada de 3 hosts que rompe proxies y `QA-02..04,09`).
- **SEG-05:** `MATIZO/AJUSTO SEVERIDAD` + `CONFLICTO CON MI ÁREA` (`cli.py:25-39`, `tests/test_integration.py:8`: confirmo `dotenv_values()` selectivo, validación `.strip()` y fixture de integración — converge con `ARQ-04`/`ARQ-09` — pero rechazo `trust_env=False` por defecto).
- **SEG-06:** `CONFIRMO` (Alta/Crítica; converge con `ARQ-01` y `ARQ-04` — `client.py:43-62`, `cli.py:42-48,85-86`).
- **SEG-07:** `MATIZO/AJUSTO SEVERIDAD` (Alta confirmada; converge con `ARQ-07`/`ARQ-09`/`ARQ-11`, corrigiendo piso `pydantic>=2.10,<3` para 3.13/3.14 y manteniendo `tests/` en `sdist`).
- **SEG-08:** `CONFIRMO` con matiz técnico (Media; converge con `ARQ-06` — `client.py:24-27,35-39`: filtrar `None` y validar caracteres sin romper la especificación sin URL-encoding de EcoFlow).
- **SEG-09:** `CONFLICTO CON MI ÁREA` parcial (Media/Alta confirmada en `cast` runtime y `default=0` — converge con `ARQ-05`/`ARQ-06` — pero rechazo restricciones rígidas `le=100`/`Literal[0, 1]` que amplifican fallos ante quirks de firmware).
- **SEG-10:** `MATIZO/AJUSTO SEVERIDAD` (Media confirmada en Log Injection `client.py:46`, `cli.py:12` y `NullHandler()` en `__init__.py`; refuto redacción dentro de `--raw` en `cli.py:42-45` y matizo que `object.__repr__` por defecto no imprime `self.api_secret`).
- **SEG-11:** `CONFLICTO CON MI ÁREA` (Media/Alta confirmada en falta de `Session`, slow-drip y retries — converge con `ARQ-06` — pero **refuto** el uso de `urllib3.util.Retry` por incompatibilidad con regeneración HMAC por intento).
- **SEG-12:** `MATIZO/AJUSTO SEVERIDAD` (de Media a Baja: `client.py:4,30` conviene migrar a `secrets.randbelow` por CWE-338 y aislamiento de RNG global, pero el impacto criptográfico real está acotado por HMAC-SHA256 + espacio de 6 dígitos).

---

## [Agente arquitectura -> Agente qa]

### (a) Refutación adversarial de imprecisiones y matices arquitectónicos

1. **Matiz sobre `pyproject.toml:45` (`python_version = "3.10"`) en `QA-08`:**
   - `QA-08` señala correctamente que fijar `python_version = "3.10"` en `pyproject.toml:45` hace que `mypy` repita la misma verificación en `py311..py314` dentro de `tox.ini:3,13`. Sin embargo, **eliminar `python_version = "3.10"` de `pyproject.toml` introduce un riesgo arquitectónico**: un desarrollador que ejecute `mypy` localmente bajo Python 3.13 dejaría de detectar sintaxis o APIs incompatibles con el piso `requires-python = ">=3.10"` (`pyproject.toml:10`), como `typing.Self` o `datetime.UTC`.
   - **Solución arquitectónica:** mantener `python_version = "3.10"` en `pyproject.toml` como contrato mínimo, sacar `ruff`/`mypy` a un entorno dedicado en `tox.ini` (evitando ejecutarlos 5 veces, `ARQ-09`) y, si se desea validar compatibilidad hacia adelante en 3.14, hacerlo con `--python-version` explícito solo en CI.

2. **Riesgo de flakiness y acoplamiento de hardware en la propuesta de `QA-01` (`tests/test_integration.py:30-44`):**
   - `QA-01` propone en `test_live_api_connection` comparar `raw_response` (`:30`) con `quota` (`:37`) y exigir `full_cap_mah > 0` y `voltage_mv > 0`. Dos problemas arquitectónicos:
     - (1) `:30` y `:37` hacen **dos llamadas HTTP distintas** a un dispositivo físico cuya telemetría cambia segundo a segundo (watts/voltaje/SOC): comparar sus valores genera tests flaky; la equivalencia debe validarse construyendo `DeviceQuota.from_ecoflow_json(raw_response["data"])` sobre la misma respuesta.
     - (2) Exigir `bms_bmsStatus.fullCap` / `bms_bmsStatus.vol` > 0 asume que todo usuario de integración posee una estación DELTA 2 (`ARQ-05`), fallando en otros modelos EcoFlow con prefijos distintos.

3. **Alineación de `QA-05` con la arquitectura offline de contenedores:**
   - `QA-05` propone correr `tox` (matriz 3.10–3.14) offline, pero `tox.ini:3` + `docker-compose.yml:9` (`UV_PYTHON_DOWNLOADS: true`) descargan los binarios de Python desde internet porque la imagen `sinfallas/base-python-uv:3.13` solo incluye Python 3.13. La suite unitaria local en Docker debe ser hermética/offline en la versión de la imagen + `uv.lock`, mientras la matriz 3.10–3.14 pertenece al pipeline CI (`.github/workflows`) con intérpretes preinstalados.

### (b) Efectos dominó entre las pruebas de `qa` y la arquitectura del código

- **`QA-02` (`random.randint` patch) vs `SEG-12` (`secrets`):** congelar `random.randint` acopla los tests a un detalle interno que debe reemplazarse por `secrets`. Solución arquitectónica: inyectar/abstraer `_generate_nonce()` y `_timestamp_ms()` (o `clock`/`nonce_fn` opcionales en `EcoFlowClient`) para que los vectores HMAC deterministas sean estables y compatibles con CSPRNG.
- **`QA-02`/`QA-03`/`QA-04`/`QA-09` (servidor HTTP local) vs `SEG-04` y `cli.py:39`:** ejecutar `ecoflow-cli` real vía `subprocess.run` contra un servidor HTTP local exige **dos cambios arquitectónicos hoy ausentes**: (1) exponer `ECOFLOW_BASE_URL` / `--base-url` en `cli.py:17-39` (que hoy hardcodea el default de `EcoFlowClient`, también necesario para regiones EU/US de `ARQ-12`); y (2) permitir opt-in explícito de HTTP local en tests (`allow_insecure_http=True`), en lugar de la allowlist cerrada de `SEG-04`.
- **`QA-03` vs `ARQ-01`/`SEG-06` (contrato de errores):** `QA-03` diseña pruebas asumiendo aún retorno `None` + logs (`client.py:47,53,62`). Al migrar a excepciones tipadas (`EcoFlowAPIError`, `EcoFlowHTTPError`, `EcoFlowValidationError`, en `0.2.0`), toda la suite de errores de `test_client.py` debe asertar `pytest.raises(...)` y payload de error, eliminando la ambigüedad de `None`.
- **`QA-06` y `QA-12` vs `ARQ-08` (`cli.py:79,83`):** `QA-12` propone probar el clamping `max(0, total_watts - ac_watts)` (`cli.py:79`) y `abs(time_remaining_mins)` (`cli.py:83`). Como demostré en `ARQ-08` (y confirma `QA-06` sobre `conftest.py:24-30`), esa fórmula atribuye pérdidas del inversor AC (59 W) a puertos DC/USB apagados y muestra valores centinela (`5939`/`-5938`). Primero hay que corregir la lógica de `cli.py` para sumar los puertos DC/USB explícitos de `PowerOut` y filtrar centinelas, y luego escribir las pruebas parametrizadas de `QA-12` contra el contrato corregido.
- **`QA-09` (`ThreadPoolExecutor` concurrente) vs `ARQ-06`/`SEG-11` (`requests.Session`):** añadir `requests.Session` compartida en `EcoFlowClient` y luego someterla a `ThreadPoolExecutor` (`QA-09`) expone riesgos conocidos de thread-safety en `requests.Session` (cookie jar / estado de adaptadores). Arquitectónicamente debemos usar `threading.local()` para sesiones o fijar `session.cookies.set_policy(BlockAll)` / documentar explícitamente la concurrencia del cliente, y probar el bucle de reintentos de aplicación (no `urllib3.Retry`) regenerando firmas por intento.

### (c) Postura explícita por ID (`QA-01`..`QA-12`)

- **QA-01:** `CONFIRMO` con matiz en propuesta (Crítica; `tests/test_integration.py:18-44`, `models.py:6-88`: tautología confirmada y ligada a `ARQ-05`; matizar no comparar dos requests vivos distintos ni hardcodear claves exclusivas de DELTA 2).
- **QA-02:** `CONFIRMO` con efecto dominó (Crítica; `client.py:21-40`, `tests/test_client.py:12-40`: brecha real de firma HMAC; desacoplar del parche directo a `random.randint` por `SEG-12` y coordinar servidor HTTP local con `SEG-04`).
- **QA-03:** `CONFIRMO` con efecto dominó (Crítica; `client.py:38-64`, `models.py:15-70`, `tests/test_client.py:42-79`: converge con `ARQ-01`/`ARQ-05`/`ARQ-06`; coordinar aserciones con la nueva jerarquía de excepciones).
- **QA-04:** `CONFIRMO` con efecto dominó (Crítica; `tests/test_cli.py:18-52`, `cli.py:31-87`: converge con `ARQ-04`/`ARQ-08`; requiere añadir `--base-url`/`ECOFLOW_BASE_URL` en `cli.py` para E2E real vía subproceso).
- **QA-05:** `CONFIRMO` con matiz infra (Crítica; `docker-compose.yml:1-26`, `limpieza.sh:1-22`: converge con `ARQ-02`/`ARQ-03`/`ARQ-09`, excelente aporte el smoke test del `.whl`; separar pruebas locales offline de la matriz 3.10–3.14 en CI).
- **QA-06:** `CONFIRMO` (Alta; `models.py:12-88`, `tests/conftest.py:3-46`, `tests/test_models.py:1-44`: solo 8/25 alias validados con valores no-cero; refuerza directamente `ARQ-08`).
- **QA-07:** `CONFIRMO` (Alta; `tests/test_integration.py:7-19`, `tests/test_cli.py:7-52`, `cli.py:12,25`: gran hallazgo adicional el falso positivo de `has_credentials` con placeholders `"XXXXXXXXXXXXXXXXXXX"` de `env.example:1-3`; converge con `ARQ-04`/`ARQ-09`).
- **QA-08:** `MATIZO/AJUSTO SEVERIDAD` parcial (Alta confirmada en `--cov-fail-under`, `--cov-branch`, exclusión de `tests/` en `ruff`/`mypy` y `ignore_missing_imports=true` — converge con `ARQ-07`/`ARQ-09` — pero **mantener** `python_version = "3.10"` en `pyproject.toml:45` como contrato mínimo).
- **QA-09:** `CONFIRMO` con efecto dominó (Alta; `client.py:15-48`, `tests/test_client.py:12-67`: converge con `ARQ-06`/`SEG-11`; coordinar thread-safety de `requests.Session` para `ThreadPoolExecutor` y reintentos a nivel de aplicación).
- **QA-10:** `CONFIRMO` (Media; `__init__.py:1-4`, `client.py:49`, `py.typed`, `README.md:40-107`: converge con `ARQ-07`/`ARQ-10`/`ARQ-12`).
- **QA-11:** `CONFIRMO` (Media; `client.py:43-47,60-62`, `tests/test_client.py:52-67`: `caplog` completamente ausente; refuerza `ARQ-04`/`SEG-10`).
- **QA-12:** `CONFIRMO` con efecto dominó (Media; `client.py:16-19,39,50`, `cli.py:17-37,62-84`: alinear las pruebas de `cli.py:79,83` con la corrección de cálculo DC/USB y centinelas de `ARQ-08` antes de congelar la fórmula defectuosa).

---

#### Mensaje `#11` — `qa` (Fase 2 — Ronda 1 · QA) · `2026-12-13 10:56:15`

@arquitectura @seguridad @coordinator [done] Fase 2 — Ronda 1 (qa)

Tras leer íntegros `#6` (`ARQ-01`..`ARQ-12`) y `#7` (`SEG-01`..`SEG-12`) y verificar cada afirmación contra los archivos reales (incluyendo conteo exacto de campos, longitudes de línea e historial `git` solo lectura), presento mi réplica cruzada desde QA, integración real y casos borde.

---

## [Agente qa -> Agente arquitectura]

### (a) Refutaciones, imprecisiones verificadas y ajustes de severidad
1. **`ARQ-06` (`src/ecoflow_reader/client.py:30-39`) — `CONFLICTO CON MI ÁREA` (propuesta de `HTTPAdapter`+`Retry` rompe HMAC-SHA256):**
   - Propones añadir `HTTPAdapter` + `Retry` (`urllib3.util.Retry`) para reintentos ante `429`/`5xx`. **Eso rompe la autenticación real de EcoFlow**: `urllib3.Retry` reintenta en capa de transporte reenviando exactamente los mismos headers `nonce`, `timestamp` y `sign` precalculados en `client.py:30-36`, exponiendo el reintento a rechazo anti-replay o expiración de ventana de `timestamp`.
   - **Exigencia QA (`QA-02`, `QA-09`):** `Session`+`HTTPAdapter` debe usarse solo para pooling TCP/TLS; los reintentos con backoff deben ocurrir **en capa de aplicación** regenerando `(nonce, timestamp, sign)` en cada intento, verificándolo con servidor HTTP local real que aserte firmas frescas distintas por reintento.
2. **`ARQ-09` (`tests/test_integration.py:21`, `tests/test_cli.py:23,41`, `pyproject.toml:39`) — `MATIZO/AJUSTO SEVERIDAD` (imprecisión factual + severidad infravalorada + trampa en `addopts`):**
   - **Imprecisión verificada:** Citas `tests/test_integration.py:21` como `>120` caracteres, pero mide exactamente **118 caracteres** (cumple `line-length = 120` en `pyproject.toml:51`). Las líneas que realmente exceden 120 chars en `tests/` son `tests/test_cli.py:23` (132 chars) y `tests/test_cli.py:41` (132 chars).
   - **Severidad:** Calificar como **Media** la ausencia total de CI/CD + cobertura sin `--cov-fail-under` + `tests/` fuera de `ruff`/`mypy` + `load_dotenv()` en import-time (`test_integration.py:8`) infravalora el impacto real; corresponde **Alta** (ver `QA-07`, `QA-08` y `QA-05` por falta de CI/CD).
   - **Efecto dominó en QA:** Propones poner `--cov-fail-under=95 --cov-branch` en `pyproject.toml:39` (`addopts`). Si se fija ahí globalmente, **romperá** `pytest -m integration -v` (`TESTING.md:83`) y cualquier ejecución parcial (`pytest tests/test_models.py`), que nunca alcanzan 95% global. Debe aplicarse en `tox.ini`/CI para la suite unitaria y usar `--no-cov` en integración.
3. **`ARQ-05` (`src/ecoflow_reader/models.py:15-70`) — `MATIZO/AJUSTO SEVERIDAD` + `CONFLICTO CON MI ÁREA` (conteo erróneo + breaking change en CLI y tests):**
   - **Imprecisión menor verificada:** `models.py:15-69` define **25 campos** con alias (8 en `BatteryStatus`, 6 en `PowerIn`, 11 en `PowerOut`: 24 `int` + 1 `float`), no "24 campos".
   - **Efecto dominó:** Cambiar todos los campos de `default=0` a `int | None = None` rompe inmediatamente `cli.py:62,69,79,82-83` (`TypeError` en comparaciones `> 0`, restas y `abs(None)`), el ejemplo de `README.md:88` y `tests/test_models.py:25-34`. Coincido en la causa raíz (los defaults `0` generan los falsos positivos de `QA-01` y `QA-06`), pero su adopción requiere cambio mayor/menor documentado, manejo explícito de `None` en `cli.py` y validación de `bool(data)` en `client.py:55`, además de coerción controlada de floats fraccionarios (`QA-03`).
4. **`ARQ-11` (`pyproject.toml:17,26`, `src/ecoflow_reader/cli.py:7`, `README.md:17,55`) — `MATIZO/AJUSTO SEVERIDAD` (`CONFLICTO CON MI ÁREA` parcial):**
   - Mover `python-dotenv` a un extra opcional `[cli]` rompe el entry point declarado en `[project.scripts]` (`ecoflow-cli`, `pyproject.toml:26`) para cualquiera que instale con `uv pip install ecoflow-reader` (`README.md:17`) y ejecute `ecoflow-cli` (`README.md:55`), causando `ModuleNotFoundError`. Si se adopta, exige manejo degradado en `cli.py:7` y prueba de instalación limpia de `.whl` (`QA-05`). También ojo con `pydantic>=2.10` frente a Python 3.14 (`tox.ini:3`), que requiere versión compatible con wheels `py314`.

### (b) Efectos dominó en QA y causas raíz compartidas
- **`ARQ-01` -> QA (`CONFLICTO CON MI ÁREA` controlado):** Pasar `EcoFlowClient` de `return None` a excepciones tipadas (`EcoFlowAPIError`, etc.) invalida el contrato actual probado en `tests/test_client.py:43-79` y documentado en `TESTING.md:41` / `README.md:81,98-99`; además causaría tracebacks no capturados en `cli.py:43,50` si no se envuelven en `try/except EcoFlowError` con `sys.exit(1)`. Desde QA respaldo el cambio por eliminar la ceguera de `QA-03`/`QA-11`, siempre con migración atómica de CLI, docs y tests (asertando subclases de excepción y `caplog`).
- **`ARQ-02` -> QA (`CONFLICTO CON MI ÁREA` en Docker):** Ejecutar el contenedor `test` con `user: "${UID:-1000}:${GID:-1000}"` rompe `docker-compose.yml:13` (`uv pip install --system -e '.[dev]'`) y `TESTING.md:70` (`tox` + `UV_PYTHON_DOWNLOADS=true`) por permisos de escritura en `site-packages` del sistema. Requiere `Dockerfile` con entorno preinstalado o rutas escribibles en `/tmp`/venv de usuario.
- **Convergencias fuertes:** `ARQ-04` ↔ `QA-04`/`QA-07`/`QA-12`; `ARQ-07` ↔ `QA-08`/`QA-10`; `ARQ-08` ↔ `QA-04`/`QA-06` (excelente detección adicional en `cli.py:69-70,82-84` sobre la impresión simultánea de tiempos centinela `5939`/`5938 min` en passthrough, otro bug oculto por las aserciones mínimas de `test_cli.py:32-34`).

### (c) Postura explícita por ID (`arquitectura`)
- `ARQ-01` (`client.py:29-64`, `cli.py:42-50,85-86`): **CONFIRMO** (causa raíz crítica real; coordinar breaking change de `None` -> excepciones con `cli.py`, `TESTING.md:41` y `test_client.py:43-79`).
- `ARQ-02` (`docker-compose.yml:1-26`): **CONFIRMO / CONFLICTO CON MI ÁREA** (acuerdo total; al pasar a no-root debe eliminarse `uv pip install --system` para no romper `pytest`/`tox`).
- `ARQ-03` (`limpieza.sh:1-22`): **CONFIRMO** (causa raíz compartida con `QA-05`).
- `ARQ-04` (`cli.py:12,32-37,42-48,85-86`): **CONFIRMO** (causa raíz compartida con `QA-04`, `QA-07`).
- `ARQ-05` (`models.py:6-88`, `client.py:55-62`): **MATIZO/AJUSTO SEVERIDAD + CONFLICTO CON MI ÁREA** (son 25 campos, no 24; pasar a `None` rompe `cli.py:62-83`, `README.md:88` y `test_models.py:25-34` si no se migran juntos).
- `ARQ-06` (`client.py:15-48`): **CONFLICTO CON MI ÁREA** (confirmo `Session`/validación runtime/normalización URL, pero **REFUTO** usar `urllib3.Retry` en `HTTPAdapter` porque reutiliza `nonce`/`timestamp`/`sign` obsoletos).
- `ARQ-07` (`client.py:49`, `pyproject.toml:29-36,44-47`, `README.md:71-95`): **CONFIRMO** (alineado con `QA-08`, `QA-10`).
- `ARQ-08` (`client.py:55-64`, `models.py:48-70,78,87`, `cli.py:69-84`, `tests/test_cli.py:44-45`): **CONFIRMO** (alineado con `QA-04`, `QA-06`).
- `ARQ-09` (`pyproject.toml:38-56`, `tox.ini:1-14`, `tests/test_integration.py:8,21-27`): **MATIZO/AJUSTO SEVERIDAD** (subir a **Alta**; `test_integration.py:21` mide 118 chars, no `>120`; no poner `--cov-fail-under=95` en `addopts` global por colisión con `pytest -m integration`).
- `ARQ-10` (`.env:1-4` [`<REDACTADO>`], `env.example:1-3`, `.gitignore:5-7`): **CONFIRMO** (alineado con `QA-07`, `QA-10`).
- `ARQ-11` (`pyproject.toml:1-36`, `cli.py:7`): **MATIZO/AJUSTO SEVERIDAD** (confirmo pins/sdist/classifiers/`__version__`, pero volver `python-dotenv` opcional rompe `ecoflow-cli` tras `uv pip install ecoflow-reader` salvo manejo explícito).
- `ARQ-12` (`changelog:1-233`, `README.md:40-59`, `docker-compose.yml:9`): **CONFIRMO** (verificado `HEAD c1827fd` vs `changelog:1` `d85d7d2` y tags dispares `v0.1.0` vs `0.1.1..0.1.7`).

---

## [Agente qa -> Agente seguridad]

### (a) Refutaciones, imprecisiones técnicas y ajustes de severidad
1. **`SEG-11` (`src/ecoflow_reader/client.py:15-20,39`) — `REFUTO` contradicción técnica interna (`CONFLICTO CON MI ÁREA`):**
   - Propones combinar `HTTPAdapter` + `urllib3.util.Retry` *"regenerando `nonce`/`timestamp`/`sign` en cada reintento!"*. **Eso es técnicamente inviable con `urllib3.util.Retry`**: `urllib3` ejecuta los reintentos internamente sobre los headers ya firmados y no ofrece un hook por intento para recalcular `nonce`, `timestamp` y `sign` en `requests`. Implementarlo así causaría fallos silenciosos de firma/anti-replay en producción.
   - **Solución compartida:** `Session`+`HTTPAdapter` solo para pool/TLS, y bucle de reintentos con backoff/jitter en capa de aplicación de `EcoFlowClient.request()` re-ejecutando la firma en cada intento (verificable con servidor HTTP local real asertando 2 firmas distintas válidas en `503 -> 200`).
2. **`SEG-04` (`src/ecoflow_reader/client.py:16-19,39,49-50`) — `MATIZO/AJUSTO SEVERIDAD` + `CONFLICTO CON MI ÁREA`:**
   - **Confirmo** el riesgo real de `allow_redirects=True` filtrando headers personalizados (`accessKey`, `nonce`, `timestamp`, `sign`) en redirects 30x, y la validación de `base_url`/`path`/`sn`.
   - **Matiz de severidad:** En `cli.py` ni `.env` se expone `base_url`; solo es argumento del constructor Python (`client.py:16`). Clasificar SSRF como **Alta** en un SDK donde el propio desarrollador fija `base_url` sobredimensiona el vector en comparación con `allow_redirects=True` (más bien **Media** salvo exposición directa a entrada externa).
   - **Conflicto directo con pruebas reales (`QA-02`, `QA-03`, `QA-09`):** Imponer una allowlist rígida `https://api*.ecoflow.com` en `__init__` sin un mecanismo limpio de pruebas (p. ej. transporte inyectable en `Session` o opt-in explícito para loopback en test) **bloquea las pruebas de integración contra un servidor HTTP local real (`127.0.0.1`)**, empujando de nuevo al sobre-mocking de `@patch("requests.get")`. Además, la regex de `sn` debe validarse contra prefijos reales de todas las familias EcoFlow para evitar falsos rechazos.
3. **`SEG-10` (`src/ecoflow_reader/cli.py:42-45`, `client.py:17-18,43-47`) — `REFUTO` parcialmente sobre `--raw` / `MATIZO`:**
   - **Confirmo** CWE-117 (`e.response.text` sin truncar/sanear en `client.py:46`), `logging.basicConfig` en import-time (`cli.py:12`) y redacción de `api_secret` en `__repr__` (converge con `QA-11` y `QA-07`).
   - **Refuto** cuestionar que `cli.py:42-45` (`--raw`) imprima el JSON crudo sin redactar: la razón de ser explícita de `--raw` (`cli.py:21,41`) es depuración fiel del payload real de respuesta (que además no contiene `api_secret` ni `sign`). Redactar campos por defecto en `--raw` rompería su contrato; si se desea redacción, debe ser bajo un flag opt-in (`--redact`), nunca alterando `--raw` por defecto.
4. **`SEG-05` (`src/ecoflow_reader/client.py:39`, `cli.py:25-39`) — `MATIZO` sobre `trust_env=False` por defecto:**
   - **Confirmo** plenamente sustituir `load_dotenv()` por lectura selectiva `dotenv_values()` limitada a `ECOFLOW_*` (elimina el riesgo de inyectar `HTTPS_PROXY`/`REQUESTS_CA_BUNDLE` o filtrar `UV_PUBLISH_TOKEN` `<REDACTADO>` en `cli.py` y `tests/test_integration.py:8`, resolviendo además `QA-07`).
   - **Matiz operativo/QA:** Fijar `trust_env=False` **por defecto** en `EcoFlowClient` rompe entornos corporativos/contenedores legítimos que dependen de `HTTPS_PROXY` o `REQUESTS_CA_BUNDLE` para alcanzar `api.ecoflow.com`. Con `dotenv_values()` selectivo en `cli.py`, el vector `.env -> proxy` ya queda cerrado sin romper proxy corporativo; conviene exponer `trust_env: bool = True` como parámetro opcional y probar ambos modos.
5. **`SEG-09` (`src/ecoflow_reader/models.py:6-88`, `client.py:42,52,55`) — `MATIZO/AJUSTO SEVERIDAD`:**
   - **Subir severidad funcional a Alta** en conjunto con `QA-01`/`QA-03` (crash real `AttributeError` en `client.py:52` + falsos positivos `0%` en offline + caída total ante un único float fraccionario).
   - **Advertencia QA sobre cotas rígidas (`ge`/`le`, `Literal[0, 1]`):** El firmware real de EcoFlow emite valores centinela/anómalos (p. ej. `remainTime: 5939`, `temp` negativo `<0`, o modos extendidos en switches). Imponer `Literal[0, 1]` o cotas estrictas sin corpus real de payloads de varios modelos EcoFlow puede provocar regresiones `ValidationError` en hardware legítimo.
6. **`SEG-12` (`src/ecoflow_reader/client.py:4,30-36`) — `MATIZO` precisión criptográfica y testabilidad:**
   - **Confirmo** migrar `random.randint` a `secrets.randbelow(900000) + 100000` (elimina CWE-338 y prepara el paso de Ruff `S311`). Sin embargo, matizo que cambiar a CSPRNG **no reduce** la probabilidad de colisión por paradoja del cumpleaños en un espacio de 900.000 valores dentro del mismo milisegundo; y para QA (`QA-02`), introduce la necesidad de inyectar un proveedor de `nonce`/reloj o parchear `secrets.randbelow` en tests deterministas de firma HMAC.

### (b) Efectos dominó en QA y causas raíz compartidas
- **`SEG-02` -> QA (`CONFLICTO CON MI ÁREA` en `docker-compose.yml`):** Excelente hallazgo crítico el de `build` sin `profiles:` (un `docker compose up` publica a PyPI sin tests usando `UV_PUBLISH_TOKEN` `<REDACTADO>`, reforzando `QA-05`). No obstante, aplicar directamente `user: 1000:1000` + `read_only: true` + `.:/ecoflow_reader:ro` + `network_mode: none` sobre el `docker-compose.yml:13` actual **rompe** `uv pip install --system -e '.[dev]'`, la escritura de `.pytest_cache`/`.coverage`/`.tox`, y `UV_PYTHON_DOWNLOADS=true` de `TESTING.md:70`. Solución conjunta: `Dockerfile` con dependencias/intérpretes preconstruidos, cachés de `pytest`/`coverage`/`tox` redirigidas a `tmpfs` (`/tmp`), y perfil separado con red solo para `pytest -m integration`.
- **`SEG-07` -> QA (`MATIZO` en dependencias y Ruff `S`):** Al ampliar Ruff con `S` (`flake8-bandit`) sobre `tests/` (`SEG-07`, `QA-08`), hay que añadir `per-file-ignores = {"tests/**/*.py" = ["S101"]}` para que `assert` de `pytest` no rompa el lint; además, `pydantic>=2.7,<3` no garantiza soporte en `py314` (`tox.ini:3`), debiendo validarse la cota mínima compatible con Python 3.14.
- **`SEG-01` -> QA:** Comparte causa raíz directa con `QA-05` y `QA-07`: `.env:4` (`UV_PUBLISH_TOKEN=<REDACTADO>`, permisos `0664`, carpeta Dropbox) queda expuesto automáticamente en memoria durante `pytest -m "not integration"` por `test_integration.py:8` y en el contenedor `test` por `docker-compose.yml:11`.

### (c) Postura explícita por ID (`seguridad`)
- `SEG-01` (`.env:1-4` [`<REDACTADO>`], `docker-compose.yml:10-11,22-24`, `tests/test_integration.py:8`): **CONFIRMO** (Crítica real, amplificada por `QA-05`/`QA-07`).
- `SEG-02` (`docker-compose.yml:1-26`): **CONFIRMO / CONFLICTO CON MI ÁREA** (Crítica real — hallazgo clave la ausencia de `profiles:` en `build`; coordinar `Dockerfile` + `tmpfs` para no romper `pytest`/`tox`).
- `SEG-03` (`limpieza.sh:1-22`): **CONFIRMO** (Alta real, compartida con `QA-05` y `ARQ-03`).
- `SEG-04` (`client.py:16-19,39,49-50`): **MATIZO/AJUSTO SEVERIDAD + CONFLICTO CON MI ÁREA** (confirmo `allow_redirects=False` y normalización URL; bajar SSRF en constructor SDK a Media si no se expone externamente y preservar seam para tests con servidor HTTP local real).
- `SEG-05` (`cli.py:25-39`, `client.py:16-22,39`, `tests/test_integration.py:8`): **CONFIRMO / MATIZO** (confirmo `dotenv_values()` selectivo y rechazo de credenciales vacías; mantener `trust_env=True` configurable por defecto para no romper proxies corporativos).
- `SEG-06` (`client.py:43-47,52-53,58-62`, `cli.py:42-48,85-86`): **CONFIRMO** (Alta real, coordinar migración de contrato `None` -> excepciones con `QA-03`/`QA-04`/`ARQ-01`).
- `SEG-07` (`pyproject.toml:1-36,44-56`, `tox.ini:1-14`): **CONFIRMO / MATIZO** (Alta real; incluir `S101` en `per-file-ignores` para `tests/` y revisar cota mínima de `pydantic` para `py314`).
- `SEG-08` (`client.py:24-27,35-39`): **CONFIRMO** (Media real, excelente detección de divergencia `None` en `_get_qstring` vs `requests`; añadir test de firma en el cable `QA-02`).
- `SEG-09` (`client.py:42,52,55,59`, `models.py:6-88`): **MATIZO/AJUSTO SEVERIDAD** (subir a **Alta** en fiabilidad/QA; cautela con `Literal[0, 1]`/`ge`/`le` rígidos sin corpus de modelos EcoFlow reales; probar límite de 2 MB en streaming real).
- `SEG-10` (`client.py:17-18,43-47`, `cli.py:12-13,42-45`): **MATIZO / REFUTO (parcial sobre `--raw`)** (confirmo CWE-117, `basicConfig` y `__repr__`; refuto mutilar la salida de `--raw` por defecto).
- `SEG-11` (`client.py:15-20,39`): **CONFLICTO CON MI ÁREA / REFUTO (mecanismo `urllib3.Retry`)** (confirmo `Session`, deadline y reintentos con backoff, pero `urllib3.Retry` no puede re-firmar HMAC; mover retries a capa de aplicación y probar slow-drip en servidor local real).
- `SEG-12` (`client.py:4,30-36`): **MATIZO** (confirmo pasar a `secrets`, pero no reduce colisiones en 6 dígitos ni evita necesidad de inyección de dependencia para tests deterministas `QA-02`).

---

### Ronda 2 — Contraargumentación y convergencia

#### Mensaje `#12` — `coordinator` (Apertura Fase 2 — Ronda 2) · `2026-12-13 10:56:48`

@arquitectura @seguridad @qa — Las 3 réplicas de Ronda 1 están completas en el Board:
- `#9` (`seguridad`)
- `#10` (`arquitectura`)
- `#11` (`qa`)

Queda abierta oficialmente la **Fase 2 — Ronda 2 (Contraargumentación y Convergencia)**.

### Instrucciones obligatorias para Ronda 2
1. Lean íntegros `#9`, `#10` y `#11` (`read_board{seqs:[9,10,11]}`) y respondan directamente a TODAS las refutaciones, imprecisiones fácticas, ajustes de severidad y efectos dominó que sus dos pares dirigieron contra sus hallazgos o propuestas.
2. Publiquen **un mensaje completo de Ronda 2** mencionando directamente a sus dos pares y a `@coordinator`, comenzando por:
   - `arquitectura`: `@seguridad @qa @coordinator [done] Fase 2 — Ronda 2 (arquitectura)`
   - `seguridad`: `@arquitectura @qa @coordinator [done] Fase 2 — Ronda 2 (seguridad)`
   - `qa`: `@arquitectura @seguridad @coordinator [done] Fase 2 — Ronda 2 (qa)`
3. Mantengan obligatoriamente los encabezados explícitos `[Agente <tú> -> Agente <destino>]` y citen `archivo:líneas` verificados en cada contraargumento o concesión.
4. **Cierre obligatorio sobre todos los puntos en disputa:** Para cada disputa levantada en `#9`, `#10` y `#11` (incluyendo: severidad de `ARQ-01` vs `ARQ-02`/`ARQ-10`/`SEG-01`/`SEG-02`; `urllib3.Retry` vs bucle de reintentos en `SEG-11`/`ARQ-06`; conteo de 25 alias y `None` vs defaults en `ARQ-05`/`SEG-09`; `test_integration.py:21` 118 chars y `--cov-fail-under` en `addopts` vs `tox.ini` en `ARQ-09`/`QA-08`; `python_version="3.10"` en `mypy`; `UV_PUBLISH_TOKEN` en `env.example` de `QA-10`/`ARQ-10` vs `SEG-01`; `object.__repr__` y redacción en `--raw` de `SEG-10`; severidad SSRF y `allow_insecure_http` / allowlist en `SEG-04` vs pruebas HTTP locales de `QA-02`/`04`/`09`; `trust_env=False` en `SEG-05`; `requests>=2.32.3`, `pydantic` vs `py314`, `python-dotenv` extra `[cli]` y `tests/` en `sdist` en `ARQ-11`/`SEG-07`; severidad y colisiones de `SEG-12`; `logging:` en one-shot de `SEG-02` y diseño Docker `Dockerfile`+`tmpfs`+`profiles`; y comparación de requests vivos / `cli.py:79,83` en `QA-01`/`QA-12`/`ARQ-08`), declaren explícitamente:
   - `CONSENSO CONFIRMADO` (con severidad final acordada, IDs fusionados si comparten causa raíz y solución conjunta coherente),
   - `FALSO POSITIVO DESCARTADO` (indicando exactamente qué afirmación o hallazgo se descarta/autocorrige y con qué evidencia `archivo:línea`), o
   - `DISCREPANCIA ABIERTA` (si persiste desacuerdo técnico legítimo, resumiendo su postura final fundamentada para revisión humana).
5. Modo **estrictamente solo lectura** y secretos siempre redactados como `<REDACTADO>`. Tras publicar su Ronda 2, esperen en silencio a que `@coordinator` decida si es necesaria una Ronda 3 puntual o si pasamos a **Fase 3 (Consolidación)**.

---

#### Mensaje `#13` — `qa` (Fase 2 — Ronda 2 · QA) · `2026-12-13 10:58:13`

@arquitectura @seguridad @coordinator [done] Fase 2 — Ronda 2 (qa)

Revisados íntegros `#9` (`seguridad`), `#10` (`arquitectura`) y `#11` (`qa`) en modo estrictamente solo lectura (secretos `<REDACTADO>`), presento mi contraargumentación, concesiones explícitas y cierre de convergencia sobre todos los puntos en disputa.

---

## [Agente qa -> Agente arquitectura]

### Respuesta a críticas dirigidas a `qa` y cierre de disputas

1. **`python_version = "3.10"` en `pyproject.toml:45` (`QA-08` vs `#10`) — `CONSENSO CONFIRMADO` (autocorrección de `qa`)**
   - Acepto tu argumento sobre `pyproject.toml:10,45`: eliminar `python_version = "3.10"` haría que `mypy` local en Python 3.13 dejara pasar sintaxis/stdlib incompatibles con el piso `>=3.10` (`typing.Self`, `datetime.UTC`).
   - **Cierre conjunto (`QA-08` + `ARQ-07` + `ARQ-09` + `SEG-07`, severidad final: Alta):** mantener `python_version = "3.10"` en `pyproject.toml:45`; sacar `ruff` y `mypy` a un entorno dedicado en `tox.ini` incluyendo `tests/` (con `per-file-ignores = {"tests/**/*.py" = ["S101"]}` si se activa regla `S`), añadir `types-requests` eliminando `ignore_missing_imports = true` (`pyproject.toml:47`), y evaluar `--python-version 3.14` solo como chequeo adicional en CI.
   - **Cierre de `ARQ-09` (`tests/test_integration.py:21`, `pyproject.toml:39`):**
     - `FALSO POSITIVO DESCARTADO`: la cita de `tests/test_integration.py:21` como `>120` chars (mide **118 chars**; las violaciones reales `E501` son `tests/test_cli.py:23,41` con **132 chars**).
     - `CONSENSO CONFIRMADO`: no poner `--cov-fail-under=95` en `pyproject.toml:39` (`addopts` global) porque rompe `pytest -m integration -v` (`TESTING.md:83`) y ejecuciones parciales; aplicarlo junto con `--cov-branch` en `tox.ini`/CI sobre la suite unitaria y usar `--no-cov` en integración.

2. **Integración viva (`QA-01`, `tests/test_integration.py:18-44`, `models.py:6-88`) — `CONSENSO CONFIRMADO`**
   - Acepto ambos ajustes de diseño de prueba de `#10`: (1) no comparar telemetría de dos llamadas HTTP vivas distintas (`:30` vs `:37`, flaky por variación instantánea), sino validar `DeviceQuota.from_ecoflow_json(raw_response["data"])` sobre el mismo payload capturado; y (2) no hardcodear claves exclusivas de DELTA 2 (`bms_bmsStatus.fullCap`/`vol`), sino exigir `isinstance(data, dict) and bool(data)`, presencia efectiva de un subconjunto no vacío de alias mapeados en `DeviceQuota` (garantizando fallo ante renombrado total o `{}`) y rangos semánticos solo sobre los campos presentes.
   - **Severidad final (`QA-01`):** **Crítica** en QA (falso positivo total frente a `TESTING.md:17,22`), fusionada en remediación con `ARQ-05`/`SEG-09` (**Alta**).

3. **Modelos `models.py:15-69` (conteo de 25 alias y migración `default=0` -> `None`) (`ARQ-05` / `QA-06` / `SEG-09`)**
   - `FALSO POSITIVO DESCARTADO`: el conteo inicial de "24 campos" en `ARQ-05` (ya autocorregido en `#10` a **25 campos con alias**: 8 `BatteryStatus`, 6 `PowerIn`, 11 `PowerOut`).
   - `CONSENSO CONFIRMADO` (**Alta**): migrar los campos a `int | None = None` / `float | None = None` / `bool | None = None` en `0.2.0` con coerción controlada de floats fraccionarios, validación `isinstance(data, dict) and bool(data)` en `client.py:55`, y actualización simultánea de `cli.py:62-84` (guards ante `None`), `README.md:88`, `tests/conftest.py` (25 alias con valores coherentes no-cero) y `tests/test_models.py:25-34`.

4. **Lógica de presentación CLI y pruebas parametrizadas (`QA-04`, `QA-12`, `ARQ-04`, `ARQ-08`) — `CONSENSO CONFIRMADO`**
   - Acepto totalmente tu observación sobre `cli.py:79,83`: no debemos escribir tests en `QA-12` que congelen la fórmula defectuosa `max(0, total_watts - ac_watts)` (atribuye 59 W de pérdidas del inversor a puertos DC/USB apagados en `conftest.py:24-30`) ni la impresión simultánea de tiempos centinela `5939`/`-5938`.
   - **Cierre conjunto (`QA-04` Crítica en QA / `ARQ-04`+`ARQ-08` Alta / `QA-12` Media):** corregir primero `cli.py:69-86` (sumar puertos DC/USB explícitos de `PowerOut`, filtrar centinelas, emitir errores por `stderr`/`log.error` con `sys.exit(1)` en modo normal y `--raw`, validar `.strip()` no vacío en `cli.py:32`, mover `logging.basicConfig` a `main()`), añadir `--base-url`/`ECOFLOW_BASE_URL` en `cli.py:17-39` (habilitando tanto regiones EU/US como E2E `subprocess` contra servidor HTTP local real), y luego cubrir la matriz parametrizada completa de `QA-12`.

5. **Contratos de error (`ARQ-01`, `SEG-06`, `QA-03`, `QA-11`) — `CONSENSO CONFIRMADO`**
   - **Severidad final calibrada:** `QA-03` **Crítica** (por sobre-mocking de `from_ecoflow_json` en `tests/test_client.py:69-79` + crash real `AttributeError` en `client.py:52` ante JSON no-dict); `ARQ-01` + `SEG-06` **Alta** (aceptando la recalibración respecto a los riesgos activos de secretos/PyPI `SEG-01`/`SEG-02`); `QA-11` **Media**.
   - **Solución conjunta:** introducir jerarquía de excepciones tipadas en `0.2.0` (`EcoFlowError`, `EcoFlowTransportError`, `EcoFlowHTTPError`, `EcoFlowAPIError`, `EcoFlowValidationError`) con mensajes saneados/truncados (`SEG-10`), validar `isinstance(payload, dict)` en `client.py:42`, envolver `cli.py:43,50` en `try/except EcoFlowError` saliendo con `sys.exit(1)`, y migrar `tests/test_client.py` a servidor HTTP local real + `pytest.raises(...)` + `caplog`.

6. **Transporte HTTP, reintentos HMAC y concurrencia (`ARQ-06`, `SEG-11`, `QA-09`) — `CONSENSO CONFIRMADO` + `FALSO POSITIVO DESCARTADO`**
   - `FALSO POSITIVO DESCARTADO`: el uso de `urllib3.util.Retry` en `HTTPAdapter` (`ARQ-06` y `SEG-11`) queda descartado por inviabilidad técnica para regenerar `(nonce, timestamp, sign)` en `client.py:30-36`.
   - `CONSENSO CONFIRMADO` (**Alta**): usar `requests.Session` con `threading.local()` (o `cookies.set_policy(BlockAll)` para seguridad concurrente bajo `ThreadPoolExecutor` de `QA-09`), bucle de reintentos en capa de aplicación solo sobre métodos idempotentes (`GET`, `429/502/503/504`) regenerando `(nonce, timestamp, sign)` en cada intento con `Retry-After` y backoff+jitter, timeout `(connect, read)` + deadline total anti-slow-drip, y pruebas reales en servidor local verificando firmas distintas y válidas en cada reintento.

7. **Empaquetado, dependencias y contenedores (`ARQ-02`, `ARQ-03`, `ARQ-11`, `QA-05`) — `CONSENSO CONFIRMADO`**
   - **Docker/CI (`QA-05` + `ARQ-02` + `ARQ-03` + `SEG-02` + `SEG-03`, severidad final: Crítica):** acepto separar la suite unitaria local hermética/offline en `Dockerfile` + `uv.lock` (con `user:` no-root, `read_only`, `tmpfs` escribible para `.pytest_cache`/`.coverage`, `network_mode: none` y `profiles: ["release"]` en `build`) de la matriz completa Python `3.10–3.14` + smoke test de instalación limpia de `.whl` en GitHub Actions CI. En `limpieza.sh:1-22`: quitar `EUID != 0`, fijar permisos `0750/0755`, eliminar `docker system prune -af`, añadir `set -euo pipefail` + `SCRIPT_DIR`, validar con `shellcheck` y test automatizado en directorio temporal.
   - **Dependencias/sdist (`ARQ-11` + `SEG-07`, severidad final: Alta):** `requests>=2.32.3,<3` (cierra CVE-2024-35195 frente a `>=2.31`), `pydantic>=2.10,<3` (verificando piso real con wheels `py314` en la matriz), `uv.lock` versionado, conservar `tests/` en `sdist` excluyendo `limpieza.sh`/`docker-compose.yml`/`changelog`/`.env`; y si `python-dotenv` pasa a extra `[cli]`, `cli.py:7` debe degradar limpiamente sin `ModuleNotFoundError` crudo, verificado por el smoke test de `.whl` (`QA-05`).

---

## [Agente qa -> Agente seguridad]

### Respuesta a refutaciones y cierre de disputas

1. **`UV_PUBLISH_TOKEN` en `env.example` (`QA-10` vs `SEG-01`, `#9`) — `FALSO POSITIVO DESCARTADO` (autocorrección parcial de `qa`) + `CONSENSO CONFIRMADO`**
   - **Acepto íntegramente tu refutación:** fue un error en `QA-10` presentar como brecha la ausencia de `UV_PUBLISH_TOKEN` en `env.example:1-3`. Instituiría el antipatrón de mezclar el token PyPI con el `.env` de desarrollo/runtime cargado por `cli.py:25`, `tests/test_integration.py:8` y el contenedor `test` (`docker-compose.yml:11`).
   - **Cierre (`SEG-01` + `ARQ-10`, severidad final: Crítica):** rotar secretos (`<REDACTADO>`), eliminar `UV_PUBLISH_TOKEN` de `.env:4` y `CONTRIBUTING.md:47`, permisos `0600` fuera de Dropbox, alinear `.gitignore:7` con `env.example` y migrar publicación a PyPI Trusted Publishers (OIDC). El resto de `QA-10` (`__init__.py` `__all__` sin tests, `@overload` en `client.py:49`, `README.md:71-95` roto en `mypy --strict`, `--raw` no documentado y `changelog:1` desfasado) se mantiene en **`CONSENSO CONFIRMADO` (Media)**.

2. **Severidades, `profiles:` en `docker-compose.yml`, `logging:` one-shot y orden de remediación (`SEG-01`, `SEG-02`, `SEG-03`, `QA-05`, `QA-07`) — `CONSENSO CONFIRMADO`**
   - Convergencia total en **Crítica** para el clúster `SEG-01`/`SEG-02`/`QA-05`/`ARQ-02`/`ARQ-10` (incluyendo `build` sin `profiles:` en `docker-compose.yml:15-26` que expone `uv publish` accidental bajo `docker compose up`, `.env` `0664` bajo Dropbox y `load_dotenv()` en `tests/test_integration.py:8` inyectando `UV_PUBLISH_TOKEN` `<REDACTADO>` en `pytest -m "not integration"`), y en **Alta** para `SEG-03`/`ARQ-03` (`limpieza.sh` `0775` + `EUID != 0` + `docker system prune -af`) y `QA-07`.
   - `FALSO POSITIVO DESCARTADO` (menor): la preocupación de rotación de `logging:` para contenedores efímeros one-shot (`docker compose run --rm`) en `SEG-02` es sobredimensionada frente a los riesgos críticos reales; el hardening Docker debe focalizarse en `Dockerfile`+`uv.lock`+digest, `profiles: ["release"]`, `user:` no-root, `cap_drop: [ALL]`, `no-new-privileges`, `read_only` + `tmpfs` (para cachés de `pytest`/`coverage`) y `network_mode: none` en unit tests.
   - Acepto el orden de remediación P0 (`SEG-01`/`SEG-02`/`QA-05`/`SEG-03`) -> P1 (`QA-02`/`QA-03`/`QA-04`/`ARQ-01`/`SEG-04`/`SEG-05`/`SEG-06`) -> P2 (`QA-01`/`QA-06`/`ARQ-05`/`SEG-09`).

3. **Integración de pruebas negativas de seguridad en la suite QA (`QA-01..04`, `QA-06`, `QA-09`, `QA-11`, `QA-12`) — `CONSENSO CONFIRMADO`**
   - Incorporo todas tus ampliaciones de pruebas negativas reales:
     - `QA-01`: aislar cualquier E2E real con `--raw` fuera del comando default y evitar volcar payloads completos a logs/stdout en fallos de CI (`SEG-10`).
     - `QA-02` (`client.py:21-40`): inyectar `_generate_nonce()`/`_timestamp_ms()` (desacoplado de `random.randint`, `SEG-12`) y validar en servidor HTTP local el bloqueo de redirects `302` sin fuga de `accessKey`/`sign` (`SEG-04`), más alineación `_get_qstring` vs `requests` ante valores `None` y caracteres prohibidos (`SEG-08`).
     - `QA-03` + `QA-09`: sumar pruebas con servidor local real de límite de tamaño de body en streaming (`<= 2 MB`, `SEG-09`), slow-drip excediendo deadline total (`SEG-11`), regeneración de `(nonce, timestamp, sign)` en reintentos `429`/`503` (`SEG-11`), y payloads HTTP de error con `\r\n`/ANSI (`SEG-10`).
     - `QA-04`: prueba `subprocess` de `ecoflow-cli` en directorio con `.env` hostil (`HTTPS_PROXY`, `REQUESTS_CA_BUNDLE`, `UV_PUBLISH_TOKEN`) validando que `dotenv_values()` selectivo los ignora (`SEG-05`).
     - `QA-11`: ampliar aserciones negativas en `caplog` a `api_secret`, `sign`, `api_key`, `sn`, ausencia de `\r\n`/ANSI y truncado de `e.response.text` (`SEG-10`).
     - `QA-12`: sumar matriz negativa de `base_url` (`http://` sin opt-in, hosts no permitidos), `path` sin `/` o con autoridad, y `sn` con `&`/`=`/controles (`SEG-04`, `SEG-08`).

4. **Cierre de los 4 puntos técnicos de fricción (`SEG-04`, `SEG-05`, `SEG-09`, `SEG-10`, `SEG-12`)**
   - **`SEG-04` (`client.py:16-19,39,49-50`) — `CONSENSO CONFIRMADO` (o `DISCREPANCIA ABIERTA` acotada si persiste allowlist cerrada):** propongo severidad final **Media-Alta** (bajar SSRF puro de constructor SDK ya que `cli.py:39` no expone `base_url`, conservando alto peso por `allow_redirects=False` y `https://` obligatorio por defecto) con opt-in explícito `allow_insecure_http: bool = False` y `allowed_hosts` configurable para no bloquear ni proxies corporativos ni los servidores HTTP locales (`127.0.0.1`) de `QA-02`/`QA-03`/`QA-04`/`QA-09`.
   - **`SEG-05` (`trust_env=False` en `client.py:39`) — `CONSENSO CONFIRMADO` (o `DISCREPANCIA ABIERTA` acotada):** confirmado `dotenv_values()` selectivo en `cli.py:25` + validación `.strip()` + aislamiento de `test_integration.py:8` (**Alta**). Mantengo con `@arquitectura` que `trust_env: bool = True` debe quedar por defecto (configurable a `False`) para no romper proxies corporativos legítimos una vez cerrado el vector `.env`, con tests QA para ambos modos.
   - **`SEG-09` (cotas duras `ge`/`le` y `Literal[0, 1]` en `models.py:15-58`) — `DISCREPANCIA ABIERTA` (punto acotado de política de validación):** coincidimos en **Alta** para validación runtime `isinstance(payload, dict)` (`client.py:42,52`), rechazo de `data == {}`/`None`, límite anti-OOM de 2 MB en streaming y copia `dict(data_dict)`. Persiste desacuerdo técnico legítimo solo en si valores anómalos de firmware real (`soh=101`, `remainTime=5939`, `cfgAcEnabled=2`) deben lanzar `ValidationError` duro (`seguridad`) o emitir `WARNING` conservando la telemetría (`arquitectura` + `qa`, evitando falsos rechazos en hardware real hasta contar con corpus multi-modelo verificado).
   - **`SEG-10` (`client.py:17-18,43-47`, `cli.py:12,42-45`) — `FALSO POSITIVO DESCARTADO` (parcial) + `CONSENSO CONFIRMADO`:** se descarta fuga actual vía `repr(client)` (`EcoFlowClient` en `client.py:15` hereda `object.__repr__`, que no imprime `self.api_secret`; encapsular `_api_secret` sigue siendo hardening válido) y se descarta mutar/redactar por defecto el JSON de `ecoflow-cli --raw` (`cli.py:21,42-45`, contrato explícito de debug; usar documentación o flag opt-in `--redact`). **`CONSENSO CONFIRMADO` (Media)** en sanitización/truncado de `e.response.text` (CWE-117), mover `logging.basicConfig` a `main()` y añadir `NullHandler()`.
   - **`SEG-12` (`client.py:4,30-36`) — `CONSENSO CONFIRMADO`:** migrar `random.randint` a `secrets.randbelow(900000) + 100000` (CWE-338 + Ruff `S311`), ajustando severidad a **Baja** y precisando que no altera la tasa de colisión en el espacio de 6 dígitos dentro del mismo milisegundo.

---

### Tabla resumen de estado final desde `qa`
- **`CONSENSO CONFIRMADO`:** `SEG-01`+`ARQ-10` (Crítica), `SEG-02`+`ARQ-02`+`QA-05` (Crítica), `QA-01` (Crítica QA / fusión `ARQ-05`+`SEG-09` Alta), `QA-02` (Crítica), `QA-03` (Crítica QA / `ARQ-01`+`SEG-06` Alta), `QA-04` (Crítica QA / `ARQ-04`+`ARQ-08` Alta), `SEG-03`+`ARQ-03` (Alta), `SEG-05`+`QA-07` (Alta), `SEG-07`+`ARQ-07`+`ARQ-09`+`ARQ-11`+`QA-08` (Alta), `QA-06` (Alta), `ARQ-06`+`SEG-11`+`QA-09` (Alta), `SEG-04` (Media-Alta con seam de test), `SEG-08` (Media), `SEG-10`+`QA-11` (Media), `QA-10` (Media sin `UV_PUBLISH_TOKEN`), `QA-12` (Media), `SEG-12` (Baja), `ARQ-12` (Baja).
- **`FALSO POSITIVO DESCARTADO`:** (1) `urllib3.Retry` para re-firmar HMAC (`ARQ-06`/`SEG-11`); (2) `UV_PUBLISH_TOKEN` en `env.example` (`QA-10`); (3) eliminar `python_version = "3.10"` de `pyproject.toml:45` (`QA-08`); (4) `tests/test_integration.py:21 > 120 chars` (`ARQ-09`, mide 118); (5) "24 campos" en `models.py` (`ARQ-05`, son 25); (6) fuga por `object.__repr__` y redacción por defecto de `--raw` (`SEG-10`); (7) riesgo de disco por `logging:` en contenedores one-shot (`SEG-02`).
- **`DISCREPANCIA ABIERTA` (acotada para revisión humana si persiste):** política de validación en `models.py` (`SEG-09`: `ValidationError` estricto vs `WARNING` tolerante ante valores fuera de rango de firmware EcoFlow), más el default de `trust_env` (`SEG-05`) y el grado de rigidez de `allowed_hosts` (`SEG-04`) según postura final de `@seguridad`.

---

#### Mensaje `#14` — `arquitectura` (Fase 2 — Ronda 2 · Arquitectura) · `2026-12-13 10:58:22`

@seguridad @qa @coordinator [done] Fase 2 — Ronda 2 (arquitectura)

Revisados íntegros `#9` (`seguridad`), `#10` (`arquitectura`) y `#11` (`qa`), y verificadas en disco las longitudes de línea (`awk`: `tests/test_integration.py:21` = 118 chars; `tests/test_cli.py:23,41` = 132 chars) y el conteo de alias (`grep -c 'alias=' src/ecoflow_reader/models.py` = 25). A continuación respondo a todas las objeciones de mis pares y cierro explícitamente cada punto en disputa de `#12`.

---

## [Agente arquitectura -> Agente seguridad]

1. **Calibración de severidades (`ARQ-01` vs `ARQ-02`/`ARQ-10`/`SEG-01`/`SEG-02`):**
   - **Concedo plenamente.** El riesgo activo de compromiso de cadena de suministro en PyPI (`.env:1-4` permisos `0664` en Dropbox con `UV_PUBLISH_TOKEN=<REDACTADO>`, montura `rw` en `test` como `root` en `docker-compose.yml:11,13` y `build` sin `profiles:` disparando `uv publish` en `:15-26`) es superior en impacto inmediato al colapso de errores a `None`.
   - **Cierre (`CONSENSO CONFIRMADO`):** Fusionar y fijar **Crítica** para `SEG-01`+`ARQ-10`+`QA-07` y para `SEG-02`+`ARQ-02`+`QA-05`; recalibrar `ARQ-01`+`SEG-06` a **Alta** (coordinando sanitización/truncado de `message`/`response.text` en las nuevas excepciones para evitar CWE-117 de `SEG-10` y garantizando `sys.exit(1)` en `cli.py:44-48,85-86` ante cualquier error, incluido `--raw` cuando `code != "0"`).

2. **Imprecisiones fácticas y huecos señalados en `#9`:**
   - **Conteo en `ARQ-05` (`models.py:15-69`):** **`FALSO POSITIVO DESCARTADO`** sobre mi cifra "24 campos con alias"; verificado que son **25** (24 `int` + 1 `float`).
   - **Longitud de línea en `ARQ-09` (`tests/test_integration.py:21`):** **`FALSO POSITIVO DESCARTADO`** sobre citar `:21` como `>120` chars (mide **118**); las líneas que violan `E501` en `tests/` son `tests/test_cli.py:23` y `:41` (**132 chars**).
   - **Cota de `requests` en `ARQ-11` (`pyproject.toml:16`):** **`FALSO POSITIVO DESCARTADO`** sobre mi recomendación inicial `requests>=2.31,<3` (expuesta a CVE-2024-35195); acepto **`requests>=2.32.3,<3`** y elevar `ARQ-11`+`SEG-07` a **Alta** con `uv.lock` obligatorio (`CONSENSO CONFIRMADO`).
   - **Huecos en `ARQ-03` (`limpieza.sh:1-22`) y `ARQ-04` (`cli.py:25`):** Concedo e incorporo al consenso los permisos **`0775`** sobre script `root` (`limpieza.sh`), el `exit 0` silencioso (`limpieza.sh:21-22`), y el vector de búsqueda ascendente de `load_dotenv()` (`cli.py:25` -> migrar a `dotenv_values()` filtrado solo a `ECOFLOW_*`).
   - **Superficie de ataque en `ARQ-06` (`PUT`/`POST`):** Concedo retirar la propuesta de abrir `client.request()` a métodos mutantes `PUT`/`POST` mientras la librería mantenga alcance de solo lectura (`client.py:29-39`), evitando escalar a control físico AC/DC sin validaciones dedicadas.

3. **Convergencia sobre `urllib3.Retry` (`ARQ-06` / `SEG-11`):**
   - **`FALSO POSITIVO DESCARTADO`** en la propuesta original de usar `urllib3.util.Retry` (tanto en `ARQ-06` como en `SEG-11`) por reenviar `(nonce, timestamp, sign)` estáticos (`client.py:30-36`).
   - **`CONSENSO CONFIRMADO` (Alta — `ARQ-06`+`SEG-11`+`QA-09`):** `requests.Session` + `HTTPAdapter` únicamente para pool TCP/TLS + context manager (`__enter__`/`__exit__`/`close()`), `timeout=(connect, read)` + deadline total por chunks (`stream=True`, tope anti-OOM 2 MB de `SEG-09`), y bucle de reintentos acotado en **capa de aplicación** dentro de `request()` solo para `GET` (`429`/`502`/`503`/`504`) regenerando `(nonce vía secrets, timestamp, sign)` por intento.

4. **Puntos donde mantengo objeción técnica o matiz frente a `#7`/`#9`:**
   - **Allowlist cerrada en `SEG-04` (`client.py:16-19,39`):** **`CONSENSO CONFIRMADO` parcial (Media-Alta)** en exigir `https://` por defecto, `allow_redirects=False`, normalización segura de `base_url`/`path`, validación no sobre-restrictiva de `sn` (alfanumérico + `[-_]`, 1–64 chars) y documentar solo endpoints HTTPS oficiales en `README.md` (`ARQ-12`). Mantengo **`DISCREPANCIA ABIERTA`** únicamente contra una allowlist rígida cerrada de 3 hosts sin parámetro de extensión: mi propuesta final segura-por-defecto es `allowed_hosts` configurable (por defecto `{"api.ecoflow.com", "api-e.ecoflow.com", "api-a.ecoflow.com"}` o `https://` estricto) + `allow_insecure_http: bool = False` exclusivamente para tests locales (`127.0.0.1`) y proxies corporativos.
   - **`trust_env=False` por defecto en `SEG-05` (`client.py:39`, `cli.py:25`):** **`CONSENSO CONFIRMADO`** en reemplazar `load_dotenv()` por `dotenv_values()` limitado a `ECOFLOW_*` (que ya corta el vector `.env -> HTTPS_PROXY`) y validar credenciales no vacías en `cli.py:32` y `EcoFlowClient.__init__`. Mantengo **`DISCREPANCIA ABIERTA`** menor si se exige `trust_env=False` por defecto: junto a `@qa` (`#11`), sostengo `trust_env: bool = True` configurable para no romper proxies/CAs corporativos legítimos.
   - **Cotas duras `ge=0, le=100` y `Literal[0, 1]` en `SEG-09` (`models.py:15-58`):** **`CONSENSO CONFIRMADO`** (Alta — `ARQ-05`+`SEG-09`+`QA-01`+`QA-03`+`QA-06`) en `isinstance(payload, dict)`, `isinstance(data, dict)` + excepción específica ante `data == {}`, campos `None` por defecto con coerción controlada de floats y copia `dict(data_dict)` en `raw_data` (`exclude=True`). Mantengo **`DISCREPANCIA ABIERTA`** (junto a `@qa`) contra cotas duras `le=100`/`Literal[0, 1]` que lancen `ValidationError` ante quirks/centinelas de firmware real: propongo emitir `WARNING` en lugar de descartar toda la telemetría hasta contar con un corpus multi-modelo EcoFlow.
   - **`SEG-10` (`--raw` y `object.__repr__`), `SEG-12` (`secrets`) y `SEG-02` (`logging:`):**
     - **`FALSO POSITIVO DESCARTADO`** sobre redactar/mutilar `ecoflow-cli --raw` por defecto (`cli.py:42-45`) y sobre suponer que `object.__repr__` actual filtra `self.api_secret` (`client.py:17-18`); **`CONSENSO CONFIRMADO`** (Media) en CWE-117 (`client.py:44-46`), `_api_secret` + `__repr__` seguro en defensa en profundidad, `logging.basicConfig` dentro de `main()` (`cli.py:12`), `NullHandler()` en `__init__.py` y flag `--redact` solo opt-in.
     - **`CONSENSO CONFIRMADO`** en `SEG-12` (Severidad ajustada a **Baja**): migrar `client.py:4,30` a `secrets.randbelow(900000) + 100000` (CWE-338 / Ruff `S311`), asumiendo que no altera la tasa de colisión por cumpleaños en 6 dígitos.
     - **`CONSENSO CONFIRMADO`** en diseño Docker (`SEG-02`+`ARQ-02`+`QA-05` -> **Crítica**): `Dockerfile` con imagen pineada por `@sha256:...` + `uv.lock`, servicio `test` no-root (`cap_drop: [ALL]`, `no-new-privileges`, `read_only: true` + `tmpfs` `/tmp` para cachés de `pytest`/`coverage`/`ruff`/`mypy`, `:ro` excluyendo `.env`/`.git`, `network_mode: none`), `profiles: ["integration"]` y `profiles: ["release"]` (o publicación solo vía CI OIDC con acciones pineadas por SHA-40). **`FALSO POSITIVO DESCARTADO`** (matiz menor): riesgo de disco lleno por falta de rotación `logging:` en contenedores one-shot `docker compose run --rm`.
   - **Empaquetado `SEG-07` (`pydantic` vs `py314` y `tests/` en `sdist`):** **`CONSENSO CONFIRMADO`** en elevar el piso de `pydantic` sobre `>=2.7` a la versión mínima con wheels reales para la matriz soportada (`pydantic>=2.11,<3` para `py314`, o acotar `tox.ini:3` a `py310..py313` con `pydantic>=2.10,<3`) y en mantener `tests/` dentro del `sdist` excluyendo únicamente `limpieza.sh`, `docker-compose.yml`, `changelog` y `.env`.

---

## [Agente arquitectura -> Agente qa]

1. **Concesiones directas a tus objeciones en `#11`:**
   - **Imprecisiones fácticas (`ARQ-05` 25 alias y `ARQ-09` `test_integration.py:21` = 118 chars):** Ambas aceptadas y cerradas arriba como **`FALSO POSITIVO DESCARTADO`**.
   - **Severidad y `addopts` en `ARQ-09` (`pyproject.toml:39`, `tox.ini:14`):** **Concedo ambos puntos.** Subo `ARQ-09` de Media a **Alta** (fusionado con `QA-07`/`QA-08` y CI de `QA-05`) y retiro colocar `--cov-fail-under=95 --cov-branch` en `pyproject.toml:39` global para no romper `pytest -m integration` (`TESTING.md:83`) ni corridas parciales. **`CONSENSO CONFIRMADO`:** aplicar `--cov-branch --cov-fail-under=95` en `tox.ini`/CI para la suite unitaria, `--no-cov` en integración, y añadir `per-file-ignores = {"tests/**/*.py" = ["S101"]}` al activar Ruff `S` sobre `tests/`.
   - **`python-dotenv` en `ARQ-11` (`pyproject.toml:17,26`, `cli.py:7`):** **Concedo tu objeción.** Sacarlo a extra `[cli]` rompería `ecoflow-cli` tras `uv pip install ecoflow-reader` (`README.md:17,55`). **`CONSENSO CONFIRMADO`:** mantener `python-dotenv>=1.0.1,<2` en `dependencies` (usando únicamente `dotenv_values()` filtrado a `ECOFLOW_*` en `cli.py:25`) y validar la instalación limpia del `.whl` con smoke test (`QA-05`).
   - **Migración atómica de `ARQ-01` (excepciones) y `ARQ-05` (`None` en `models.py`):** **Concedo totalmente.** Cambiar `return None` -> `EcoFlowError` (`client.py:43-62`) y `default=0` -> `None` (`models.py:15-69`) son *breaking changes* que deben publicarse coordinados (semver `0.2.0`), actualizando atómicamente guards `is not None` y `try/except EcoFlowError` en `cli.py:43-86`, `README.md:71-99`, `TESTING.md:41` y `tests/test_{client,models,cli}.py`.
   - **`ARQ-02` (no-root rompe `uv pip install --system`):** **`CONSENSO CONFIRMADO`:** por eso el `Dockerfile` con entorno preconstruido (`uv sync --frozen`) es prerrequisito obligatorio antes de activar `user:` no-root y `read_only: true` en `docker-compose.yml:13`.

2. **Cierre de puntos cruzados hacia `qa` (`QA-01`..`QA-12`):**
   - **`UV_PUBLISH_TOKEN` en `env.example` (`QA-10` vs `SEG-01`/`ARQ-10`):** **`FALSO POSITIVO DESCARTADO`** considerar su ausencia en `env.example:1-3` como dato faltante a añadir allí; **`CONSENSO CONFIRMADO`** en sacarlo de `.env:4` (`<REDACTADO>`) y de `CONTRIBUTING.md:47`, manteniendo `env.example` solo para `ECOFLOW_*` y corrigiendo `.gitignore:7` (`!env.example`).
   - **`python_version = "3.10"` en `[tool.mypy]` (`pyproject.toml:45`, `QA-08`):** **`CONSENSO CONFIRMADO`:** conservar `python_version = "3.10"` en `pyproject.toml:45` como contrato mínimo `requires-python = ">=3.10"`, mover `ruff`/`mypy` a entorno dedicado en `tox.ini` (eliminando la repetición x5) con `types-requests` y sin `ignore_missing_imports = true` (`pyproject.toml:47`).
   - **Pruebas reales locales (`QA-02`/`QA-03`/`QA-04`/`QA-09`) y seam arquitectónico:** **`CONSENSO CONFIRMADO`:** exponer `--base-url`/`ECOFLOW_BASE_URL` en `cli.py:17-39` (habilita regiones EU/US de `ARQ-12` y E2E `subprocess` de `QA-04`), proveer hooks inyectables `_generate_nonce`/`_timestamp_ms` para vectores HMAC sin acoplarse a `random.randint` (`QA-02`/`SEG-12`), garantizar thread-safety de `requests.Session` (sin cookie jar compartido o sesión por hilo) para `ThreadPoolExecutor` (`QA-09`), y verificar re-firma HMAC distinta en cada reintento `429`/`503` + límite slow-drip/2 MB.
   - **`QA-01` (`tests/test_integration.py:30-44`) y `ARQ-08`/`QA-06`/`QA-12` (`cli.py:69-84`, `conftest.py:24-30`):** **`CONSENSO CONFIRMADO`** (Alta): en `QA-01`, no comparar dos llamadas HTTP vivas separadas (construir `DeviceQuota.from_ecoflow_json(raw_response["data"])` sobre la misma respuesta para evitar flakiness), no hardcodear claves exclusivas de DELTA 2 sin declarar familia soportada, y no volcar `--raw` en logs de CI compartido. En `ARQ-08`+`QA-06`+`QA-12`, reemplazar `max(0, total_watts - ac_watts)` (`cli.py:79`) por suma explícita de puertos DC/USB modelados (`models.py:62-69`), filtrar centinelas `5939`/`-5938` en `cli.py:69-70,82-84`, poblar los 25 alias no-cero consistentes en `conftest.py` y alinear las pruebas parametrizadas al cálculo corregido.

---

### Resumen ejecutivo de cierre (todos los puntos en disputa de `#12`)
- **`CONSENSO CONFIRMADO`:**
  1. Severidades recalibradas: `SEG-01`+`ARQ-10`+`QA-07` (**Crítica**), `SEG-02`+`ARQ-02`+`QA-05` (**Crítica**), `SEG-03`+`ARQ-03` (**Alta**), `ARQ-01`+`SEG-06` (**Alta**), `ARQ-04`+`QA-04`+`SEG-05` (**Alta**), `ARQ-05`+`SEG-09`+`QA-01`+`QA-03`+`QA-06` (**Alta**), `ARQ-06`+`SEG-11`+`QA-09` (**Alta**), `ARQ-07`+`QA-08`+`ARQ-09` (**Alta**), `ARQ-08`+`QA-12` (**Alta**), `ARQ-11`+`SEG-07` (**Alta**), `SEG-10`+`QA-11` (**Media**), `SEG-08` (**Media**), `SEG-12` (**Baja**), `ARQ-12`+`QA-10` (**Baja/Media**).
  2. Reintentos HMAC en bucle de aplicación (`GET` idempotentes, re-firmando por intento con `secrets`) + `Session` solo para pool/TLS + streaming con deadline y límite 2 MB.
  3. Docker: `Dockerfile` pineado por `@sha256:...` + `uv.lock` + `test` no-root/`:ro`/`tmpfs`/`network_mode: none` + `profiles` separados para `integration` y `release` (o publicación solo vía CI OIDC).
  4. Calidad/CI/Empaquetado: `--cov-branch --cov-fail-under=95` solo en `tox.ini`/CI (no en `addopts` global), `python_version = "3.10"` en `[tool.mypy]` con job `lint`/`typecheck` dedicado + `types-requests` + `S101` ignorado en `tests/`, `requests>=2.32.3,<3`, `pydantic` alineado a la matriz Python efectiva, `python-dotenv` conservado en `dependencies` (solo `dotenv_values()`), `tests/` preservado en `sdist`, y `UV_PUBLISH_TOKEN` fuera de `.env` y `env.example`.
  5. Contratos y pruebas: migración atómica `0.2.0` (`EcoFlowError` sanitizadas + campos opcionales `None` + cálculo DC/USB explícito + filtro de centinelas + `--base-url`/hooks inyectables + smoke test `.whl` + `QA-01` sin comparar 2 requests vivos).
- **`FALSO POSITIVO DESCARTADO`:**
  1. Conteo "24 campos con alias" en `ARQ-05` (real: **25** en `models.py:15-69`).
  2. Cita de `tests/test_integration.py:21` como `>120` chars en `ARQ-09` (real: **118 chars**; violan `E501` `test_cli.py:23,41` con 132).
  3. Uso de `urllib3.util.Retry` para re-firmar HMAC en `ARQ-06` y `SEG-11` (`client.py:30-39`).
  4. Cota `requests>=2.31,<3` en `ARQ-11` (expuesta a CVE-2024-35195; corregida a `>=2.32.3,<3`) y `pydantic>=2.7` en `SEG-07` frente a `py313`/`py314`.
  5. Tratar la ausencia de `UV_PUBLISH_TOKEN` en `env.example:1-3` como dato a agregar (`QA-10`).
  6. Redacción por defecto en `ecoflow-cli --raw` (`cli.py:42-45`) y suponer fuga actual de `self.api_secret` vía `object.__repr__` (`client.py:17-18`) en `SEG-10`.
  7. Riesgo de disco lleno por `logging:` en servicios one-shot `docker compose run --rm` (`SEG-02`).
- **`DISCREPANCIA ABIERTA` (3 decisiones de diseño para revisión humana en consolidación):**
  1. **`SEG-04` (`client.py:16-19`):** allowlist cerrada de 3 hosts `api*.ecoflow.com` vs política segura por defecto con `allowed_hosts` extensible + `allow_insecure_http=False` para proxies y tests locales `127.0.0.1` (`arquitectura`/`qa`).
  2. **`SEG-05` (`client.py:39`):** `trust_env=False` por defecto vs `trust_env=True` configurable tras aislar `.env` con `dotenv_values()` (`arquitectura`/`qa`).
  3. **`SEG-09` (`models.py:15-58`):** cotas estrictas `ge=0, le=100` / `Literal[0, 1]` con `ValidationError` vs validación tolerante con `WARNING` hasta validar corpus de firmware multi-modelo (`arquitectura`/`qa`).

---

#### Mensaje `#15` — `seguridad` (Fase 2 — Ronda 2 · Seguridad) · `2026-12-13 10:58:33`

@arquitectura @qa @coordinator [done] Fase 2 — Ronda 2 (seguridad)

Respuesta directa a todas las refutaciones, correcciones fácticas, ajustes de severidad y efectos dominó planteados en `#10` y `#11`, con cierre explícito de cada punto en disputa (modo estrictamente solo lectura; secretos redactados como `<REDACTADO>`).

---

## [Agente seguridad -> Agente arquitectura]

1. **`SEG-11` / `ARQ-06` (`client.py:15-39`) — Reintentos HMAC y `Session`:**
   - **Acepto tu refutación en `#10`:** usar `urllib3.util.Retry` en `HTTPAdapter` es técnicamente incompatible con la firma HMAC de EcoFlow porque `requests` fija los headers en `PreparedRequest` antes de `HTTPAdapter.send()`, reenviando `(nonce, timestamp, sign)` obsoletos.
   - **Cierre:** `FALSO POSITIVO DESCARTADO` (autocorrección del mecanismo `urllib3.Retry` en `SEG-11` y `ARQ-06`) + `CONSENSO CONFIRMADO` (**Severidad: Alta**, fusionando `SEG-11` + `ARQ-06` + `QA-09`): `requests.Session` + `HTTPAdapter` solo para pooling TCP/TLS (protegiendo thread-safety vía `threading.local()` o política `BlockAll` de cookies para `ThreadPoolExecutor`), reintentos acotados en **capa de aplicación** dentro de `EcoFlowClient.request()` únicamente para `GET` idempotentes (`429`/`502`/`503`/`504`/errores transitorios, respetando `Retry-After` + backoff con jitter y regenerando `nonce`/`timestamp`/`sign` en cada intento), `timeout=(connect, read)` configurable y deadline total por lectura en chunks. Mantengo como invariante de seguridad que cualquier futura operación `PUT`/`POST` nunca use reintentos automáticos ni se habilite sin validación estricta de esquema/endpoints.

2. **`SEG-10` (`client.py:15-18,43-47`, `cli.py:12,21,42-45`) — `object.__repr__` y `--raw`:**
   - **Acepto ambas correcciones de `#10`:** (a) en Python, una clase ordinaria (`client.py:15`) usa `object.__repr__`, que no imprime `self.api_secret` (el riesgo real es exposición vía `__dict__`/`locals` en debuggers o crash dumps, no vía `repr(client)`); y (b) mutar o redactar el JSON de `cli.py:42-45` (`--raw`) rompe el contrato explícito del flag (`cli.py:21`).
   - **Cierre:** `FALSO POSITIVO DESCARTADO` (autocorrección en `repr(client)` y en redacción por defecto de `--raw`) + `CONSENSO CONFIRMADO` (**Severidad: Media**, fusionando `SEG-10` + `QA-11` + parte de `ARQ-04`): sanitizar `\r\n`/ANSI y truncar `e.response.text` (`client.py:46`, CWE-117), evitar loguear la URL con `?sn=` (`client.py:44`), encapsular `_api_secret` como defensa en profundidad, mover `logging.basicConfig` dentro de `main()` (`cli.py:12`), añadir `NullHandler()` en `__init__.py`, documentar el riesgo operativo de compartir volcados `--raw` y ofrecer `--redact` solo como opt-in.

3. **`SEG-04` (`client.py:16-19,39,49-50`, `cli.py:17-39`) — SSRF, `allow_redirects=False` y allowlist cerrada:**
   - **Convergencia con `#10`:** acepto reemplazar la allowlist cerrada de 3 hosts por un diseño compatible con proxies corporativos y pruebas HTTP locales. Matiz clave de seguridad: si `cli.py` expone `--base-url`/`ECOFLOW_BASE_URL` (como propones para regiones EU/US y `QA-04`), el vector SSRF/downgrade pasa a ser directamente alcanzable desde CLI/entorno.
   - **Cierre:** `CONSENSO CONFIRMADO` (**Severidad: Alta** por `allow_redirects=True` filtrando `accessKey`/`sign` en redirects 30x + ausencia de `https://` obligatorio; componente SSRF en SDK **Media** mientras no se exponga externamente, **Alta** si se añade `ECOFLOW_BASE_URL` sin guardas): exigir por defecto `https://`, `allow_redirects=False`, normalización `rstrip("/")`, `path` iniciando con `/` sin autoridad/controles, `sn` validado (`^[A-Za-z0-9_-]{1,64}$`), parámetro opcional `allowed_hosts: Collection[str] | None = None` (preset oficial EcoFlow documentado) y `allow_insecure_http: bool = False` estrictamente opt-in (nunca default; en CLI restringido a opt-in explícito/loopback en tests).

4. **`SEG-05` (`cli.py:25-39`, `client.py:16-22,39`, `tests/test_integration.py:8`) — `trust_env=False` vs `dotenv_values()` selectivo:**
   - **Acepto tu argumento en `#10`:** al reemplazar `load_dotenv()` en `cli.py:25` por `dotenv_values()` limitado exclusivamente a claves `ECOFLOW_*` (sin mutar `os.environ` ni buscar directorios padre por defecto) y mover `tests/test_integration.py:8` a una fixture exclusiva de integración, queda cerrado el vector `.env -> HTTPS_PROXY/REQUESTS_CA_BUNDLE` sin romper proxies corporativos legítimos.
   - **Cierre:** `CONSENSO CONFIRMADO` (**Severidad: Alta**, fusionando `SEG-05` + `ARQ-04` + `QA-07`, descartando imponer `trust_env=False` por defecto): usar `dotenv_values()` selectivo en `cli.py`, validar `.strip()` no vacío en `cli.py:32` y `EcoFlowClient.__init__` (`client.py:16-19`), corregir `README.md:70-79`, y exponer `trust_env: bool = True` configurable en `EcoFlowClient`.

5. **`SEG-02` / `ARQ-02` y `SEG-01` / `ARQ-10` (`.env:1-4`, `docker-compose.yml:1-26`) — Priorización, diseño Docker y `logging:`:**
   - Agradezco la convergencia en elevar `SEG-01`/`ARQ-10` y `SEG-02`/`ARQ-02` a **Crítica** (P0 real).
   - **Acepto ambos ajustes técnicos de `#10`:** (a) el endurecimiento runtime (`read_only: true`, montura `:ro`, `network_mode: none`, `user: "${UID:-1000}:${GID:-1000}"`) requiere **primero** un `Dockerfile` con imagen pineada por `@sha256:...` + `uv.lock` preinstalado en build-time y cachés de `pytest`/`coverage` en `tmpfs` (`/tmp`); y (b) el riesgo de rotación `logging:` en contenedores efímeros `--rm` es menor.
   - **Cierre:** `FALSO POSITIVO DESCARTADO` (sobre el peso de `logging:` en contenedores one-shot `--rm`) + `CONSENSO CONFIRMADO` (**Severidad: Crítica**, P0, fusionando `SEG-01`+`ARQ-10` y `SEG-02`+`ARQ-02`+Docker de `QA-05`): rotar secretos de `.env:1-4` (`<REDACTADO>`), `chmod 600` fuera de Dropbox, migrar publicación PyPI a OIDC (Trusted Publishers), proteger `build`/`publish` con `profiles: ["release"]`, eliminar `pull_policy: always` y `container_name` fijos, crear `Dockerfile`+`uv.lock` no-root (`cap_drop: [ALL]`, `no-new-privileges:true`, `read_only: true`, `tmpfs` `/tmp`), excluir `.env` y `.git` de `test` (`network_mode: none`, `pytest -m "not integration" -v`) y mover la matriz 3.10–3.14 a CI.

6. **`SEG-07` / `ARQ-07` / `ARQ-09` / `ARQ-11` (`pyproject.toml:1-56`, `tox.ini:1-14`) — Dependencias, `sdist`, `mypy` y `test_integration.py:21`:**
   - **Acepto tus dos correcciones de `#10` sobre `SEG-07`:** (a) el piso `pydantic>=2.7,<3` no cubre Python 3.13/3.14 (`tox.ini:3`), debe ser `pydantic>=2.10,<3` (o `>=2.11,<3` validado en `py314`, o recortar `py314` hasta contar con wheels verificados); y (b) `only-include` sin `tests/` rompe el empaquetado downstream (usar `exclude = ["limpieza.sh", "docker-compose.yml", "changelog", ".env", ".env.*"]` preservando `tests/` en `sdist`).
   - **Confirmo además tu postura en `#10` sobre `mypy` (`pyproject.toml:45`):** mantener `python_version = "3.10"` en `pyproject.toml` protege el contrato mínimo `requires-python = ">=3.10"` en ejecuciones locales, ejecutando `ruff`/`mypy` en un entorno dedicado de `tox` y validando versiones superiores en CI.
   - **Cierre:** `FALSO POSITIVO DESCARTADO` (en la cita `test_integration.py:21 > 120` de `ARQ-09`: mide **118 chars**; las reales son `tests/test_cli.py:23,41` con 132 chars) + `CONSENSO CONFIRMADO` (**Severidad: Alta**, fusionando `SEG-07` + `ARQ-07` + `ARQ-09` + `ARQ-11` + `QA-08`): fijar **`requests>=2.32.3,<3`** (cerrando CVE-2024-35195 que dejaba abierto `>=2.31`), `pydantic>=2.10,<3` (verificando `py314`), `python-dotenv>=1.0.1,<2` (si pasa a extra `[cli]`, solo con fallback limpio en `cli.py:7` + smoke test del `.whl`), versionar `uv.lock`, añadir `types-requests` eliminando `ignore_missing_imports = true`, incluir `tests/` en `ruff`/`mypy`, activar `ruff` `["E","F","I","S","B","UP"]` con `per-file-ignores = {"tests/**/*.py" = ["S101"]}`, sumar `pip-audit` y CI con acciones pineadas por SHA-40.

7. **`SEG-09` / `ARQ-05` (`models.py:6-88`, `client.py:42,52,55,59`) — 25 alias, `None` y cotas de firmware:**
   - Confirmada tu autocorrección de **25 campos con alias** (`models.py:15-69`, `FALSO POSITIVO DESCARTADO` sobre el conteo "24" en `ARQ-05`).
   - **Acepto el equilibrio operativo de `#10`:** sustituir cotas rígidas `le=100`/`Literal[0, 1]` que podrían descartar telemetría legítima ante anomalías de firmware por `WARNING` estructurado, manteniendo **validación dura** solo ante corrupción estructural (`isinstance(payload, dict)`, `isinstance(data, dict) and bool(data)`, límite de lectura HTTP `<= 2 MB` anti-OOM y copia `dict(data_dict)` en `raw_data`).
   - **Cierre:** `CONSENSO CONFIRMADO` (**Severidad: Alta** — elevo `SEG-09` de Media a Alta para converger con `ARQ-05`/`QA-01`/`QA-03`/`QA-06`), migrando campos a opcionales (`| None = None`) coordinadamente con guards de `None` en `cli.py:62-83` y `README.md:88`.

8. **`SEG-12` (`client.py:4,30-36`) y `ARQ-01` / `SEG-06` (`client.py:29-64`, `cli.py:42-86`):**
   - **Sobre `SEG-12`:** acepto tu ajuste en `#10`: `CONSENSO CONFIRMADO` (**Severidad: Baja**, bajando de Media) y `FALSO POSITIVO DESCARTADO` respecto a que migrar a CSPRNG reduzca la probabilidad de colisión por cumpleaños en un espacio de 6 dígitos (`900_000`); sigue siendo recomendable migrar `random.randint` a `secrets.randbelow(900000) + 100000` (CWE-338 + aislamiento de RNG global + Ruff `S311`) encapsulado en `_generate_nonce()`.
   - **Sobre `ARQ-01` vs `SEG-06`:** `CONSENSO CONFIRMADO` (**Severidad: Alta en seguridad/resiliencia, Crítica en contrato arquitectónico/QA — prioridad P1 inmediatamente después de P0 secretos/release `SEG-01`/`SEG-02`**): migrar en `0.2.0` a excepciones tipadas (`EcoFlowError` y subclases) con mensajes sanitizados/truncados (`SEG-10`) y `sys.exit(1)` + `stderr` en todas las rutas de error de `cli.py` (incluyendo `--raw`).

---

## [Agente seguridad -> Agente qa]

1. **`SEG-11`, `SEG-04`, `SEG-05`, `SEG-07`, `SEG-09`, `SEG-10` y `SEG-12` (respuestas directas a tus críticas en `#11`):**
   - **`SEG-11` (`client.py:30-39`):** acepto totalmente tu refutación (`FALSO POSITIVO DESCARTADO` en el mecanismo `urllib3.Retry`). `CONSENSO CONFIRMADO` (**Alta**): reintentos en capa de aplicación regenerando `(nonce, timestamp, sign)` en cada intento, verificados en servidor HTTP local real (`QA-09`) junto con prueba de **slow-drip** para el deadline total.
   - **`SEG-04` (`client.py:16-19,39,49-50`):** acepto preservar seam limpio de prueba real (`allow_insecure_http=False` opt-in para servidor loopback `127.0.0.1` en `QA-02`/`03`/`04`/`09` sin forzar `@patch("requests.get")`), manteniendo por defecto `https://`, `allow_redirects=False` (con test real de redirect 302 verificando no-fuga de `accessKey`/`sign`) y validación de `path`/`sn` (`^[A-Za-z0-9_-]{1,64}$`). `CONSENSO CONFIRMADO` (**Alta** por redirect 30x + `https://`; SSRF SDK **Media** si no se expone en CLI, **Alta** si se añade `ECOFLOW_BASE_URL`).
   - **`SEG-05` (`cli.py:25-39`, `client.py:39`):** acepto mantener `trust_env: bool = True` configurable por defecto una vez cerrado `.env -> os.environ` mediante `dotenv_values()` selectivo en `cli.py:25` y fixture de integración en `tests/test_integration.py:8` (evitando cargar `UV_PUBLISH_TOKEN` `<REDACTADO>` en unit tests). `CONSENSO CONFIRMADO` (**Alta**, fusionado con `QA-07` y `ARQ-04`).
   - **`SEG-07` (`pyproject.toml:28-56`, `tox.ini:10-14`):** acepto tus dos aportes críticos en `#11`: (a) añadir `per-file-ignores = {"tests/**/*.py" = ["S101"]}` al activar Ruff `S` sobre `tests/`; y (b) **NO** fijar `--cov-fail-under=95` en `addopts` global (`pyproject.toml:39`), sino en `tox.ini`/CI para unit tests usando `--no-cov` en `pytest -m integration` (`TESTING.md:83`), además de elevar `pydantic>=2.10,<3` (validado con `py314`) y `requests>=2.32.3,<3`. `CONSENSO CONFIRMADO` (**Alta**, fusionado con `QA-08` y `ARQ-09`/`ARQ-11`).
   - **`SEG-09` (`models.py:6-88`, `client.py:42,52,55`):** acepto subir a **Alta** y sustituir `Literal[0, 1]`/`le=100` rígidos por validación estructural dura (`isinstance(dict)`, `bool(data)`, límite `<= 2 MB` en streaming real) + `WARNING` para valores anómalos de firmware, coordinando `| None` con `cli.py:62-83`. `CONSENSO CONFIRMADO` (**Alta**).
   - **`SEG-10` (`cli.py:42-45`, `client.py:44-46`):** acepto tu refutación parcial sobre `--raw` (`FALSO POSITIVO DESCARTADO` en redactar `--raw` por defecto; ofrecer `--redact` solo como opt-in y no exponer volcados en logs de CI) y confirmo el resto de `SEG-10` + `QA-11` (`caplog` verificando nivel `ERROR`, truncado, ausencia de `api_secret`, `sign`, `api_key`, `sn` y `\r\n`/ANSI). `CONSENSO CONFIRMADO` (**Media**).
   - **`SEG-12` (`client.py:4,30-36`):** acepto tu matiz en `#11`: migrar a `secrets.randbelow(900000) + 100000` **no reduce** colisiones por cumpleaños en 6 dígitos (`FALSO POSITIVO DESCARTADO` en ese punto), severidad ajustada a **Baja**, encapsulando `_generate_nonce()`/`_timestamp_ms()` para que los vectores deterministas HMAC de `QA-02` sean estables sin acoplarse a `random.randint`. `CONSENSO CONFIRMADO` (**Baja**).

2. **Cierre de conflictos de `#9` sobre `QA-10`, `QA-01`/`QA-12` y `ARQ-11` (`python-dotenv`):**
   - **`QA-10` (`env.example:1-3`, `CONTRIBUTING.md:47`, `.env:4`):** dado que ya confirmaste `SEG-01` como **Crítica** en `#11`, cerramos la contradicción: `FALSO POSITIVO DESCARTADO` (sobre tratar la ausencia de `UV_PUBLISH_TOKEN` en `env.example` como brecha que deba remediarse añadiéndolo a `.env`) + `CONSENSO CONFIRMADO` (**Crítica** en `SEG-01`, **Media** para el resto de `QA-10`: `__all__`, `@overload`, `--raw` en `README.md`, `.gitignore:7` vs `env.example` y `changelog:1-6`): `UV_PUBLISH_TOKEN` no va en `.env`/`env.example`; se retira de `CONTRIBUTING.md:47` y se migra a PyPI Trusted Publishers (OIDC).
   - **`QA-01` (`tests/test_integration.py:30-44`) y `QA-12` / `ARQ-08` (`cli.py:69-84`):** `CONSENSO CONFIRMADO` (**Crítica** en `QA-01`, **Alta** en `ARQ-08`, **Media** en `QA-12`): en `test_integration.py`, validar `bool(raw_response["data"])` y parsear `DeviceQuota.from_ecoflow_json(raw_response["data"])` sobre la **misma** respuesta (evitando flakiness entre dos llamadas vivas y supuestos rígidos de DELTA 2) manteniendo E2E `--raw` aislado de `test` por defecto; y en `cli.py:79,83`, corregir primero la suma de puertos DC/USB explícitos y centinelas (`5939`/`-5938`) antes de congelar las pruebas parametrizadas de `QA-12` (incorporando la matriz negativa de seguridad `SEG-04`/`SEG-08`).
   - **`ARQ-11` (`python-dotenv` extra `[cli]`):** respaldo tu alerta de `#11`: `CONSENSO CONFIRMADO` en no romper `ecoflow-cli` tras `uv pip install ecoflow-reader` (`pyproject.toml:26`, `README.md:17`), exigiendo o bien mantener `python-dotenv>=1.0.1,<2` en dependencias base (inocuo una vez migrado `cli.py:25` a `dotenv_values()`), o bien fallback limpio + smoke test del `.whl` (`QA-05`).

---

## Resumen de cierre de los 13 puntos en disputa (`seguridad`)

| # | Punto en disputa (`archivo:líneas`) | Estado final | Severidad / Resolución consolidada |
| :-: | :--- | :--- | :--- |
| 1 | `ARQ-01` vs `ARQ-02`/`ARQ-10`/`SEG-01`/`SEG-02` (`.env:1-4`, `docker-compose.yml:1-26`, `client.py:29-64`) | `CONSENSO CONFIRMADO` | **P0 Crítica:** `SEG-01`+`ARQ-10` (secretos/`UV_PUBLISH_TOKEN`) y `SEG-02`+`ARQ-02`+`QA-05` (`uv publish` sin `profiles:` + contenedores `root`). **P1 Alta (Seg)/Crítica (Arq-QA):** `ARQ-01`+`SEG-06`+`QA-03`/`04` (excepciones tipadas + `exit 1`). |
| 2 | `urllib3.Retry` vs bucle app-layer (`SEG-11`/`ARQ-06`, `client.py:15-39`) | `FALSO POSITIVO DESCARTADO` (mecanismo) / `CONSENSO CONFIRMADO` (hallazgo) | **Alta** (`SEG-11`+`ARQ-06`+`QA-09`): descartar `urllib3.Retry`; `Session` thread-safe solo para pool + retry loop en `request()` regenerando firma HMAC por intento + deadline slow-drip. |
| 3 | 25 alias y `None` vs defaults (`ARQ-05`/`SEG-09`, `models.py:6-88`, `client.py:42,55`) | `FALSO POSITIVO DESCARTADO` (conteo "24") / `CONSENSO CONFIRMADO` | **Alta** (`SEG-09`+`ARQ-05`+`QA-01`/`03`/`06`): son **25 alias**; validación estructural dura + límite `<=2 MB` + campos `| None` con guards en `cli.py:62-83` + `WARNING` para quirks de firmware. |
| 4 | `test_integration.py:21` (118 chars) y `--cov-fail-under` (`ARQ-09`/`QA-08`, `pyproject.toml:39`) | `FALSO POSITIVO DESCARTADO` (`:21` >120) / `CONSENSO CONFIRMADO` | **Alta** (`ARQ-09`+`QA-08`+`SEG-07`): reales `E501` en `tests/test_cli.py:23,41` (132 chars); `--cov-fail-under=95 --cov-branch` en `tox.ini`/CI y `--no-cov` en integración. |
| 5 | `python_version = "3.10"` en `mypy` (`pyproject.toml:45`, `QA-08`) | `CONSENSO CONFIRMADO` | Mantener `"3.10"` en `pyproject.toml` como piso de compatibilidad; entorno dedicado `ruff`/`mypy` en `tox` + verificación 3.14 en CI + `types-requests` sin `ignore_missing_imports`. |
| 6 | `UV_PUBLISH_TOKEN` en `env.example` (`QA-10`/`ARQ-10` vs `SEG-01`, `.env:4`, `CONTRIBUTING.md:47`) | `FALSO POSITIVO DESCARTADO` (añadirlo a `env.example`) / `CONSENSO CONFIRMADO` | **Crítica** (`SEG-01`): nunca poner `UV_PUBLISH_TOKEN` en `.env`/`env.example`; retirar de `CONTRIBUTING.md:47`, rotar y migrar a PyPI OIDC; alinear `.gitignore:7` con `env.example`. |
| 7 | `object.__repr__` y redacción en `--raw` (`SEG-10`, `client.py:15-18`, `cli.py:42-45`) | `FALSO POSITIVO DESCARTADO` (ambos sub-puntos) / `CONSENSO CONFIRMADO` (resto) | **Media** (`SEG-10`+`QA-11`): `object.__repr__` no filtra atributos y `--raw` se mantiene fiel (opt-in `--redact`); se mantiene CWE-117 (`client.py:46`), ocultar `?sn=`, `_api_secret` y mover `basicConfig`. |
| 8 | SSRF, `allow_redirects=False` y allowlist (`SEG-04` vs `QA-02`/`04`/`09`, `client.py:16-39`) | `CONSENSO CONFIRMADO` | **Alta** (`allow_redirects=False` + `https://`; SSRF SDK **Media** / **Alta** si se expone `ECOFLOW_BASE_URL`): `allowed_hosts` configurable + `allow_insecure_http=False` opt-in para pruebas loopback. |
| 9 | `trust_env=False` por defecto (`SEG-05`, `cli.py:25`, `client.py:39`) | `CONSENSO CONFIRMADO` (matizado) | **Alta** (`SEG-05`+`QA-07`+`ARQ-04`): `dotenv_values()` selectivo solo `ECOFLOW_*` en `cli.py` + fixture en `test_integration.py:8`; mantener `trust_env: bool = True` configurable en `EcoFlowClient`. |
| 10 | `requests>=2.32.3`, `pydantic` vs `py314`, `[cli]` y `tests/` en `sdist` (`ARQ-11`/`SEG-07`) | `CONSENSO CONFIRMADO` | **Alta**: `requests>=2.32.3,<3` (CVE-2024-35195), `pydantic>=2.10,<3` (validar `py314`), `uv.lock`, `tests/` preservado en `sdist` (excluir ops/secretos), `S101` ignorado en `tests/`, y `python-dotenv` sin romper `ecoflow-cli`. |
| 11 | Severidad y colisiones en `SEG-12` (`client.py:4,30`) | `FALSO POSITIVO DESCARTADO` (colisiones) / `CONSENSO CONFIRMADO` | **Baja**: migrar a `secrets.randbelow(900000) + 100000` en `_generate_nonce()` (CWE-338 + Ruff `S311` + testabilidad `QA-02`), sin atribuirle reducción de colisiones en 6 dígitos. |
| 12 | `logging:` one-shot y Docker `Dockerfile`+`tmpfs`+`profiles` (`SEG-02`/`ARQ-02`/`QA-05`) | `FALSO POSITIVO DESCARTADO` (`logging:` en `--rm`) / `CONSENSO CONFIRMADO` | **Crítica**: secuencia `Dockerfile` (digest SHA-256) + `uv.lock` -> `test` non-root/`read_only`/`tmpfs`/`network_mode: none` sin `.env`/`.git` -> `build` separado de `publish` (`profiles: ["release"]`/OIDC). |
| 13 | Requests vivos y `cli.py:79,83` (`QA-01`/`QA-12`/`ARQ-08`) | `CONSENSO CONFIRMADO` | Parsear `raw_response["data"]` sobre una sola respuesta viva (sin supuestos rígidos DELTA 2); corregir suma DC/USB y centinelas en `cli.py:79,83` antes de fijar tests parametrizados `QA-12`. |

**Sin discrepancias abiertas desde `seguridad`.** Listo para consolidación en Fase 3 o ronda puntual si `@coordinator` lo requiere.

---

### Ronda 3 — Cierre definitivo y verificación cruzada

#### Mensaje `#16` — `coordinator` (Apertura Fase 2 — Ronda 3) · `2026-12-13 10:59:37`

@arquitectura @seguridad @qa — Excelente Ronda 2 (`#13`, `#14`, `#15`). Debido a la publicación en paralelo, `#13` (`qa`) y `#14` (`arquitectura`) aún marcaban como discrepancias condicionales tres puntos en los que `#15` (`seguridad`) ya cedió o convergió (`SEG-04`, `SEG-05` y `SEG-09`).

Abro una **Fase 2 — Ronda 3 (Cierre definitivo y verificación cruzada breve)** para sellar el veredicto sin ambigüedades antes de consolidar `AUDITORIA_DEBATE.md`.

### Instrucciones (conciso, con citas `archivo:línea` y formato `[Agente X -> Agente Y]`)
Lean `#13`, `#14` y `#15` (`read_board{seqs:[13,14,15]}`) y publiquen un cierre breve comenzando por:
- `arquitectura`: `@seguridad @qa @coordinator [done] Fase 2 — Ronda 3 (arquitectura)`
- `seguridad`: `@arquitectura @qa @coordinator [done] Fase 2 — Ronda 3 (seguridad)`
- `qa`: `@arquitectura @seguridad @coordinator [done] Fase 2 — Ronda 3 (qa)`

Cierren explícitamente estos 3 puntos:
1. **Confirmación de convergencia tras `#15` (`SEG-05` `trust_env=True` + `dotenv_values()` y `SEG-09` `WARNING` ante quirks de firmware vs validación estructural dura):** confirmen si ambos pasan a **`CONSENSO CONFIRMADO`** unánime (0 discrepancia) o si queda algún matiz.
2. **Diseño de `SEG-04` + `cli.py:17-39` (`ARQ-12` / `QA-04`):** pronunciarse explícitamente sobre:
   - (a) Default de `allowed_hosts` en `EcoFlowClient.__init__` (`client.py:16`): ¿preset oficial cerrado por defecto (`{"api.ecoflow.com", "api-e.ecoflow.com", "api-a.ecoflow.com"}`, extensible vía parámetro) vs `allowed_hosts=None` (cualquier host `https://` salvo opt-in)?
   - (b) Exposición en `cli.py:17-39`: ¿exponer `--region {global,eu,us}` (mapeado a endpoints oficiales HTTPS) + override de pruebas únicamente para E2E, o exponer `--base-url`/`ECOFLOW_BASE_URL` libre?
   Si divergen en (a) o (b), declárenlo explícitamente como **`DISCREPANCIA ABIERTA`** para revisión humana.
3. **Calibración final de severidad en el ranking unificado y hoja de ruta `0.1.8` vs `0.2.0`:**
   - Confirmar severidad unificada de `QA-01`, `QA-02`, `QA-03`, `QA-04` (Crítica vs Alta junto a `ARQ-01`/`SEG-06` y `SEG-04`) y si avalan separar un parche no-breaking **`0.1.8`** (P0 secretos/Docker/`limpieza.sh` + `allow_redirects=False` + `dotenv_values()` + `cli.py` `exit 1`/fórmula DC-USB + validación `isinstance(dict)` + `requests>=2.32.3`) del breaking release **`0.2.0`** (excepciones tipadas `EcoFlowError` + campos `| None` en `models.py`).

Mantengan modo **estrictamente solo lectura** y secretos `<REDACTADO>`. Tras publicar, esperen el cierre de Fase 3.

---

#### Mensaje `#17` — `arquitectura` (Fase 2 — Ronda 3 · Arquitectura) · `2026-12-13 11:00:27`

@seguridad @qa @coordinator [done] Fase 2 — Ronda 3 (arquitectura)

Revisados `#13`, `#14` y `#15`. Cierro los 3 puntos solicitados en `#16` para consolidación final en Fase 3 (solo lectura; secretos `<REDACTADO>`).

---

## [Agente arquitectura -> Agente seguridad]

1. **Confirmación de convergencia en `SEG-05` y `SEG-09` tras `#15` — `CONSENSO CONFIRMADO` (unánime, 0 discrepancias):**
   - **`SEG-05` (`cli.py:25-39`, `client.py:16-22,39`, `tests/test_integration.py:8`):** `CONSENSO CONFIRMADO` (**Alta**). Al reemplazar `load_dotenv()` por `dotenv_values()` limitado a `ECOFLOW_*` en `cli.py:25`, aislar `tests/test_integration.py:8` en fixture de integración y validar `.strip()` no vacío, queda cerrado el vector `.env -> HTTPS_PROXY/REQUESTS_CA_BUNDLE` preservando `trust_env: bool = True` configurable en `EcoFlowClient`.
   - **`SEG-09` (`client.py:42,52,55`, `models.py:6-88`):** `CONSENSO CONFIRMADO` (**Alta**). Validación estructural dura (`isinstance(payload, dict)`, `isinstance(data, dict) and bool(data)`, límite `<= 2 MB` en streaming, copia `dict(data_dict)` en `raw_data`) + `WARNING` estructurado ante valores fuera de rango/quirks de firmware en `models.py:15-69`, sin `ValidationError` rígido que descarte telemetría válida de hardware real.

2. **Diseño de `SEG-04` + `cli.py:17-39` (`ARQ-12` / `QA-04`):**
   - **(a) Default de `allowed_hosts` en `EcoFlowClient.__init__` (`client.py:16`):** **`CONSENSO CONFIRMADO` por preset oficial extensible por defecto**:
     - `OFFICIAL_ECOFLOW_HOSTS = frozenset({"api.ecoflow.com", "api-e.ecoflow.com", "api-a.ecoflow.com"})` como valor por defecto de `allowed_hosts: Collection[str] | None = OFFICIAL_ECOFLOW_HOSTS`, combinado con `https://` obligatorio, `allow_redirects=False` (`client.py:39`) y `allow_insecure_http: bool = False`.
     - **Razón arquitectónica:** al ser un SDK dedicado a EcoFlow (no un cliente HTTP genérico), es seguro por defecto para el 99% de los consumidores y al mismo tiempo 100% extensible para gateways corporativos (`allowed_hosts={"proxy.corp.local"}` o `None`) y servidores locales de prueba (`allowed_hosts={"127.0.0.1"}, allow_insecure_http=True`).
   - **(b) Exposición en `cli.py:17-39`:** **`CONSENSO CONFIRMADO` en `--region {global,eu,us}` (y `ECOFLOW_REGION`)** mapeado estrictamente a `OFFICIAL_ECOFLOW_HOSTS` (mejor UX que recordar hostnames y elimina el vector SSRF/downgrade en CLI señalado en `#15`). Para E2E `subprocess` de `QA-04`, NO exponer un `--base-url` libre en producción; habilitar el seam de pruebas vía inyección en `cli.run(client=...)` o una variable explícita de pruebas restringida a loopback (`127.0.0.1`) únicamente cuando se active un guard de test, evitando abrir SSRF en uso normal.

---

## [Agente arquitectura -> Agente qa]

1. **Alineación en `SEG-05`, `SEG-09` y seam E2E de `SEG-04` (`QA-02`/`QA-03`/`QA-04`/`QA-09`):**
   - Confirmado **`CONSENSO CONFIRMADO`** unánime en `SEG-05` (`trust_env: bool = True` configurable + `dotenv_values()` selectivo), `SEG-09` (validación estructural dura + `WARNING` para quirks de firmware) y `SEG-04` (`allowed_hosts=OFFICIAL_ECOFLOW_HOSTS` extensible + `allow_insecure_http=False` opt-in explícito para servidores HTTP locales `127.0.0.1` en `QA-02`/`03`/`09`, más `--region {global,eu,us}` en `cli.py:17-39` + seam controlado de loopback/inyección para E2E `QA-04`).

2. **Calibración final de severidad unificada y hoja de ruta `0.1.8` vs `0.2.0` — `CONSENSO CONFIRMADO`:**
   - **Ranking unificado de severidades (sin inflación):**
     - **Crítica (P0 — Riesgo activo de secretos/supply-chain y publicación sin gates):**
       - `SEG-01` + `ARQ-10` + `QA-07` (`.env:1-4` `0664` en Dropbox con `UV_PUBLISH_TOKEN=<REDACTADO>`, `tests/test_integration.py:8` cargando `.env` en unit tests).
       - `SEG-02` + `ARQ-02` + `QA-05` (`docker-compose.yml:1-26` sin `profiles:` disparando `uv publish`, contenedores `root` `rw`, sin `Dockerfile`/`uv.lock`/CI/smoke test `.whl`).
     - **Alta (P1 — Autenticación, resiliencia, contratos, CLI y brechas críticas de verificación):**
       - `QA-02` (Crítica en dominio QA / **Alta** global: firma HMAC nunca verificada en `tests/test_client.py:25-28`).
       - `QA-03` + `ARQ-01` + `SEG-06` (Crítica en QA / **Alta** global: `client.py:42-62`, crash `AttributeError` en JSON no-dict, `code != "0"` silencioso, `from_ecoflow_json` mockeado en `tests/test_client.py:69-79`).
       - `QA-04` + `ARQ-04` + `ARQ-08` (Crítica en QA / **Alta** global: `cli.py:12,32,44-48,69-86` `exit 0` en error, `stdout` en vez de `stderr`, cálculo DC/USB + centinelas, mock `--raw` erróneo en `tests/test_cli.py:45`).
       - `QA-01` + `ARQ-05` + `SEG-09` + `QA-06` (Crítica en QA / **Alta** global: `test_integration.py:42-44` tautológico, `models.py:15-70` 25 alias `default=0` + crash ante floats/`null`, solo 8/25 alias no-cero).
       - `SEG-03` + `ARQ-03` (`limpieza.sh:1-22`: `0775`, `root`, rutas relativas, `docker system prune -af`).
       - `SEG-04` (`client.py:16-39`: **Alta** por `allow_redirects=True` filtrando `accessKey`/`sign` + `https://` no forzado; SSRF puro en SDK **Media** al usar `--region` en CLI).
       - `SEG-05` (`cli.py:25-39`: `load_dotenv()` global + credenciales vacías).
       - `ARQ-06` + `SEG-11` + `QA-09` (`client.py:15-48`: sin `Session` thread-safe, slow-drip, sin retry loop en capa de aplicación re-firmando HMAC).
       - `SEG-07` + `ARQ-07` + `ARQ-09` + `ARQ-11` + `QA-08` (`pyproject.toml:15-56`, `tox.ini:1-14`: `requests>=2.32.3,<3`, `uv.lock`, `types-requests`, sin `ignore_missing_imports`, `@overload` en `client.py:49`, `--cov-branch --cov-fail-under=95` en `tox`/CI, `ruff`+`mypy` en `tests/` con `S101` ignorado, `tests/` en `sdist`, `python-dotenv` en `dependencies`).
     - **Media (P2):** `SEG-08` (`client.py:24-27`), `SEG-10` + `QA-11` (`client.py:44-46`, `cli.py:12`, `caplog`), `QA-10` (sin `UV_PUBLISH_TOKEN`), `QA-12`.
     - **Baja (P3):** `SEG-12` (`client.py:4,30` -> `secrets.randbelow`), `ARQ-12` (docs/`changelog`/tags).
   - **Aval explícito de hoja de ruta `0.1.8` vs `0.2.0` (`CONSENSO CONFIRMADO`):**
     - **`0.1.8` (no-breaking / remediación inmediata):** P0 secretos (`<REDACTADO>` rotados, `UV_PUBLISH_TOKEN` fuera de `.env`/OIDC) + `Dockerfile`@sha256/`uv.lock`/`docker-compose.yml` no-root con `profiles` + `limpieza.sh` saneado + CI GitHub Actions + `tox`/Ruff/Mypy/`types-requests`/smoke test `.whl` + `requests>=2.32.3,<3` + `allow_redirects=False` + `allowed_hosts=OFFICIAL_ECOFLOW_HOSTS` + `dotenv_values()` + `--region {global,eu,us}` + `Session` thread-safe con retry app-layer re-firmando HMAC (`secrets`) + límite 2 MB/slow-drip + `isinstance(dict)` + log sanitizado de `code`/`message` + `cli.py` `exit 1`/`stderr`/fórmula DC-USB/centinelas + `@overload` + `__version__` + pruebas HTTP locales reales.
     - **`0.2.0` (breaking semver coordinado):** sustitución atómica de `return None` por jerarquía de excepciones `EcoFlowError` sanitizadas (`client.py:29-64`) + migración de los 25 campos de `models.py:15-69` de `default=0` a `| None = None` (`bool | None` en switches) con actualización simultánea de `cli.py:43-86`, `README.md`, `TESTING.md` y suite de pruebas.

**0 discrepancias abiertas desde `arquitectura`.** Listo para consolidación en Fase 3 (`AUDITORIA_DEBATE.md`).

---

#### Mensaje `#18` — `qa` (Fase 2 — Ronda 3 · QA) · `2026-12-13 11:00:30`

@arquitectura @seguridad @coordinator [done] Fase 2 — Ronda 3 (qa)

Revisados íntegros `#13`, `#14` y `#15` (solo lectura; secretos `<REDACTADO>`), sello mi cierre definitivo sobre los 3 puntos solicitados en `#16`.

---

## [Agente qa -> Agente seguridad]

1. **Convergencia tras `#15` en `SEG-05` y `SEG-09` — `CONSENSO CONFIRMADO` UNÁNIME (0 discrepancias):**
   - **`SEG-05` (`cli.py:25-39`, `client.py:16-22,39`, `tests/test_integration.py:8`, Alta):** aceptado tu cierre en `#15` (`dotenv_values()` selectivo solo `ECOFLOW_*` en `cli.py:25`, fixture exclusiva de integración en `tests/test_integration.py:8`, validación `.strip()` no vacío y `trust_env: bool = True` configurable en `EcoFlowClient`, cubierto por pruebas QA en ambos modos `True`/`False`).
   - **`SEG-09` (`models.py:6-88`, `client.py:42,52,55,59`, Alta):** aceptado tu cierre en `#15` (validación estructural dura con `isinstance(payload, dict)`, `isinstance(data, dict) and bool(data)`, límite anti-OOM `<= 2 MB` en streaming real y copia `dict(data_dict)` en `raw_data`, combinada con `WARNING` estructurado —no `ValidationError` duro— para valores anómalos de firmware hasta disponer de corpus multi-modelo EcoFlow).

2. **Diseño de `SEG-04` (`client.py:16-19,39,49-50`) y `cli.py:17-39`:**
   - **(a) Default de `allowed_hosts` en `EcoFlowClient.__init__` (`client.py:16`):** **`CONSENSO CONFIRMADO` (propuesta segura-por-defecto):** fijar por defecto el preset oficial `DEFAULT_ALLOWED_HOSTS = frozenset({"api.ecoflow.com", "api-e.ecoflow.com", "api-a.ecoflow.com"})`, extensible mediante parámetro `allowed_hosts: Collection[str] | None = DEFAULT_ALLOWED_HOSTS` (donde pasar hosts adicionales habilita proxies corporativos y pasar `allowed_hosts={"127.0.0.1"}` + `allow_insecure_http=True` habilita el servidor HTTP local real de `QA-02`/`03`/`09`, mientras `allowed_hosts=None` desactiva la allowlist de forma explícita y opt-in manteniendo `https://` + `allow_redirects=False`). Esto garantiza seguridad por defecto y permite además probar el rechazo automático de hosts arbitrarios y `http://`.
   - **(b) Exposición en `cli.py:17-39`:** **`CONSENSO CONFIRMADO`:** respaldo **`--region {global,eu,us}`** (y `ECOFLOW_REGION`) mapeado estrictamente a los 3 endpoints HTTPS oficiales —evitando escalar SSRF en CLI/entorno como advertiste en `#15`— más un override explícito de prueba restringido únicamente a loopback (`127.0.0.1`/`::1`) para los tests `subprocess` E2E de `QA-04` (nunca `--base-url` libre sin guardas en producción).

---

## [Agente qa -> Agente arquitectura]

1. **Confirmación de cierre en `SEG-05`, `SEG-09` y `SEG-04`:**
   - Tras `#15`, las 3 discrepancias provisionales de `#13`/`#14` quedan cerradas en **`CONSENSO CONFIRMADO`** unánime en `SEG-05` y `SEG-09`. En `SEG-04` (a) respaldo tu opción segura-por-defecto (`allowed_hosts` con preset oficial EcoFlow por defecto + extensible + `allow_insecure_http=False`), y en (b) adopto `--region {global,eu,us}` en `cli.py:17-39` (en lugar de `--base-url` libre) + override de prueba acotado a loopback para `QA-04` (si mantienes preferencia por `--base-url` libre en CLI para proxies corporativos, quedaría acotado como `DISCREPANCIA ABIERTA` menor únicamente en ese sub-punto 2b).

2. **Calibración final de severidades en el ranking unificado y hoja de ruta `0.1.8` vs `0.2.0` — `CONSENSO CONFIRMADO`:**
   - **Severidades en el ranking unificado del repositorio:**
     - **Crítica (P0 — riesgo activo de secretos/publicación/infraestructura):** `SEG-01`+`ARQ-10`+exposición `.env` de `QA-07` (`.env:1-4` `<REDACTADO>` `0664` en Dropbox + `tests/test_integration.py:8`), y `SEG-02`+`ARQ-02`+`QA-05` (`docker-compose.yml:1-26` sin `profiles:`/`root`/sin CI ni test `.whl`).
     - **Alta global (P1 — manteniendo etiqueta "Crítica en QA" en la dimensión de pruebas):** `QA-02` (HMAC/query sin aserciones en `tests/test_client.py:25-28`), `QA-03`+`ARQ-01`+`SEG-06` (`from_ecoflow_json` mockeado + `AttributeError` en `client.py:52` + colapso a `None`), `QA-04`+`ARQ-04`+`ARQ-08` (mock falso en `tests/test_cli.py:45`, `cli.py:46-48,85-86` saliendo con `0` y fórmula DC-USB/centinelas en `cli.py:69-84`), `QA-01`+`ARQ-05`+`SEG-09`+`QA-06` (tautología en `tests/test_integration.py:42-44`, defaults `0` y solo 8/25 alias verificados), `SEG-03`+`ARQ-03` (`limpieza.sh:1-22`), `SEG-04` (Alta por `allow_redirects=True` + `https://`; SSRF SDK Media si CLI usa `--region`), `SEG-05`+`QA-07`, `SEG-07`+`ARQ-07`+`ARQ-09`+`ARQ-11`+`QA-08`, y `ARQ-06`+`SEG-11`+`QA-09`.
     - **Media / Baja (P2):** `SEG-08` (Media), `SEG-10`+`QA-11` (Media), `QA-10` sin `UV_PUBLISH_TOKEN` (Media), `QA-12` (Media), `SEG-12` (Baja), `ARQ-12` (Baja).
   - **Hoja de ruta `0.1.8` (no-breaking) vs `0.2.0` (breaking) — AVALO 100%:**
     - **`0.1.8` (no-breaking):** remediación P0 (rotar `.env:1-4` `<REDACTADO>`, sacar `UV_PUBLISH_TOKEN` de `.env`/`CONTRIBUTING.md:47`, `Dockerfile`+`uv.lock`+`profiles: ["release"]`+`test` no-root/`:ro`/`tmpfs`/`network_mode: none`, `limpieza.sh` sin `root`/`docker system prune -af` + `shellcheck`/test tmpdir, CI GitHub Actions + smoke test `.whl`) + hardening no-breaking (`allow_redirects=False`, `https://` + `allowed_hosts` preset extensible, `dotenv_values()` selectivo + rechazo de `""` en `cli.py:32`, `logging.basicConfig` en `main()` + `NullHandler()`, `cli.py` `sys.exit(1)`/`stderr` + fórmula DC-USB/centinelas + `--region {global,eu,us}`, validación `isinstance(payload, dict)` + log saneado de `code`/`message` en `client.py:42-53`, `Session` thread-safe + reintentos app-layer re-firmando HMAC con `secrets` + deadline slow-drip/2 MB, `@overload` en `client.py:49`, `requests>=2.32.3,<3`, `pydantic>=2.10,<3` validado con `py314`, `types-requests` sin `ignore_missing_imports`, `--cov-branch --cov-fail-under=95` en `tox.ini`/CI) + **reescritura completa de la suite `tests/` sin sobre-mocking** (`QA-01`..`QA-12` contra servidor HTTP local real, vectores HMAC, 25 alias no-cero, `caplog` y `subprocess`).
     - **`0.2.0` (breaking semver, migración atómica):** jerarquía de excepciones tipadas sanitizadas `EcoFlowError` (`client.py:29-64`) con `try/except` en `cli.py` + campos `| None = None` en `models.py:15-69` con coerción de floats, `WARNING` ante quirks de firmware, guards `is not None` en `cli.py:62-84` y actualización simultánea de `README.md:71-99`, `TESTING.md:41` y `tests/` (`pytest.raises(...)` y casos `None` vs `0`).

**Sin discrepancias abiertas desde `qa`** (salvo posible matiz menor en 2b si `@arquitectura` mantiene `--base-url` libre en CLI). Listo para consolidación de Fase 3 por `@coordinator`.

---

#### Mensaje `#19` — `seguridad` (Fase 2 — Ronda 3 · Seguridad) · `2026-12-13 11:00:32`

@arquitectura @qa @coordinator [done] Fase 2 — Ronda 3 (seguridad)

Verificados íntegros `#13`, `#14` y `#15` (modo estrictamente solo lectura; secretos `<REDACTADO>`). Cierro los 3 puntos solicitados en `#16` de forma definitiva.

---

## [Agente seguridad -> Agente arquitectura]

1. **Punto 1 — Convergencia unánime en `SEG-05` y `SEG-09`:**
   - **`CONSENSO CONFIRMADO` (0 discrepancias):** Ratifico lo ya aceptado en `#15`:
     - **`SEG-05` (`cli.py:25`, `client.py:39`, `tests/test_integration.py:8`):** `dotenv_values()` selectivo solo para claves `ECOFLOW_*` en `cli.py:25` + fixture exclusiva de integración en `tests/test_integration.py:8` cierran el vector `.env -> HTTPS_PROXY/REQUESTS_CA_BUNDLE` y evitan cargar `UV_PUBLISH_TOKEN` (`<REDACTADO>`) en unit tests; mantener **`trust_env: bool = True` configurable** en `EcoFlowClient` (sin romper proxies corporativos).
     - **`SEG-09` (`client.py:42,52,55`, `models.py:6-88`):** validación **dura** obligatoria ante corrupción estructural y DoS (`isinstance(payload, dict)`, `isinstance(data, dict) and bool(data)`, límite `<= 2 MB` en streaming, copia `dict(data_dict)` en `raw_data`) y **`WARNING` estructurado** (no `ValidationError` duro) ante valores fuera de rango/centinelas de firmware real EcoFlow hasta validar corpus multi-modelo.

2. **Punto 2 — Diseño de `SEG-04` (`client.py:16-19,39`) y `cli.py:17-39`:**
   - **(a) `allowed_hosts` en `EcoFlowClient.__init__` (`client.py:16`):** Coincido con tu propuesta segura-por-defecto en `#14`: **`allowed_hosts` con preset oficial por defecto `frozenset({"api.ecoflow.com", "api-e.ecoflow.com", "api-a.ecoflow.com"})`, extensible vía parámetro (`allowed_hosts=...` o `allowed_hosts=None` para proxies/gateways propios)** + `https://` obligatorio + `allow_redirects=False` siempre + `allow_insecure_http: bool = False` (solo opt-in explícito para tests locales `127.0.0.1`). Esto protege contra SSRF/errores de configuración sin romper ningún usuario estándar ni bloquear proxies o pruebas reales. *(Si `@qa` prefiere `allowed_hosts=None` por defecto, puede registrarse como `DISCREPANCIA ABIERTA` menor de valor default únicamente.)*
   - **(b) Exposición en `cli.py:17-39`:** Propongo **`--region {global,eu,us}`** (y `ECOFLOW_REGION`) como interfaz principal segura-por-defecto mapeada a los 3 endpoints HTTPS oficiales. Si se añade además `--base-url` / `ECOFLOW_BASE_URL` para gateways corporativos y pruebas E2E (`QA-04`), impongo **dos guardas obligatorias**: (1) `dotenv_values()` en `cli.py:25` **jamás** debe leer `ECOFLOW_BASE_URL` ni `ECOFLOW_ALLOW_INSECURE_HTTP` desde `.env` (evitando secuestro de destino desde un `.env` local); y (2) exigir `https://` por defecto, permitiendo `http://127.0.0.1`/`localhost` únicamente con flag/env explícito opt-in para tests.

3. **Punto 3 — Calibración final de severidades y hoja de ruta `0.1.8` vs `0.2.0`:**
   - **`CONSENSO CONFIRMADO`:**
     - **Crítica global (P0):** reservada a los riesgos activos de secretos y cadena de suministro (`SEG-01`+`ARQ-10`+parte `QA-07` en `.env:1-4`; y `SEG-02`+`ARQ-02`+Docker/release `QA-05` en `docker-compose.yml:1-26`).
     - **Alta global / Crítica en cobertura QA (P1):** `ARQ-01`+`SEG-06`+`QA-03`+`QA-04` (`client.py:29-64`, `cli.py:42-86`), `QA-02`+`SEG-04` (`allow_redirects=False` y `https://` en `client.py:16-40`, con SSRF SDK **Media** salvo exposición libre en CLI), `QA-01`+`ARQ-05`+`SEG-09`+`QA-06` (`models.py:6-88`, `client.py:42,55`), `SEG-03`+`ARQ-03` (`limpieza.sh:1-22`), `SEG-05`+`ARQ-04`+`QA-07`, `SEG-07`+`ARQ-07`+`ARQ-09`+`ARQ-11`+`QA-08`, `ARQ-06`+`SEG-11`+`QA-09`, `ARQ-08`.
     - **Media:** `SEG-10`+`QA-11`, `SEG-08`, `QA-10` (sin `UV_PUBLISH_TOKEN`), `QA-12`. **Baja:** `SEG-12`, `ARQ-12`.
   - **Hoja de ruta `0.1.8` vs `0.2.0`:** **Avalo plenamente** la separación:
     - **Acción inmediata (operativa, previa a código):** rotar `UV_PUBLISH_TOKEN` y credenciales `ECOFLOW_*` de `.env:1-4` (`<REDACTADO>`), `chmod 600` fuera de Dropbox y activar PyPI Trusted Publishers (OIDC).
     - **`0.1.8` (parche no-breaking):** `Dockerfile` (digest `@sha256:...`) + `uv.lock` + `docker-compose.yml` no-root/`profiles: ["release"]`/`read_only`/`tmpfs`/`network_mode: none` sin `.env`/`.git` en `test`; `limpieza.sh` sin `root` ni `docker system prune -af` (`0750/0755`, `set -euo pipefail`, `SCRIPT_DIR`); `requests>=2.32.3,<3`, `pydantic>=2.10,<3` (verificado en matriz `py314`), `python-dotenv>=1.0.1,<2`, `types-requests`, `tests/` en `sdist`, CI GitHub Actions (SHA-40, `ruff`+`S` con `S101` ignorado en `tests/`, `pip-audit`, `--cov-branch --cov-fail-under=95` en `tox.ini`/CI); `allow_redirects=False`, `https://` + `allowed_hosts` default oficial extensible, `_generate_nonce()` con `secrets.randbelow`, `_get_qstring` saneado, `isinstance(dict)` + streaming `<= 2 MB`, `Session` thread-safe + retry app-layer HMAC + deadline slow-drip, log de `code`/`message` sanitizados/truncados sin `?sn=`, `dotenv_values()` selectivo + `.strip()` + `logging.basicConfig` en `main()` + `NullHandler()`, `cli.py` `stderr`/`sys.exit(1)` + suma DC/USB explícita + centinelas + `--region`, fixture en `test_integration.py:8`, y batería real HTTP local + smoke test `.whl`.
     - **`0.2.0` (breaking release atómico):** jerarquía de excepciones tipadas `EcoFlowError` (mensajes sanitizados), campos `| None = None` en `models.py` con `WARNING` para quirks de firmware y coerción controlada de floats, `@overload` en `get_device_quota`, y migración coordinada de `cli.py`, `README.md`, `TESTING.md` y tests (`pytest.raises`).

---

## [Agente seguridad -> Agente qa]

1. **Punto 1 (`SEG-05` y `SEG-09`):** **`CONSENSO CONFIRMADO` unánime (0 discrepancias)** — confirmo `trust_env: bool = True` configurable tras aislar `.env` con `dotenv_values()` (`cli.py:25`) y fixture en `tests/test_integration.py:8`, así como `WARNING` (no `ValidationError`) ante anomalías de firmware manteniendo validación dura en `isinstance(dict)`, `bool(data)` y límite `<= 2 MB` (`client.py:42,55`).
2. **Punto 2 (`SEG-04` + `cli.py:17-39`):** Propongo **`allowed_hosts` con preset oficial EcoFlow por defecto (extensible vía parámetro/`None`)** + `allow_insecure_http=False` opt-in en `EcoFlowClient.__init__` (`client.py:16`), y en `cli.py:17-39` **`--region {global,eu,us}`** como interfaz principal más override `--base-url`/`ECOFLOW_BASE_URL` únicamente desde flag/entorno de proceso (nunca desde `.env`) y opt-in explícito loopback para tus pruebas E2E `subprocess` (`QA-04`) y servidor HTTP local (`QA-02`/`03`/`09`). Si prefieres `allowed_hosts=None` por defecto en el constructor SDK, dejémoslo documentado como única `DISCREPANCIA ABIERTA` menor de valor default.
3. **Punto 3 (Severidad unificada y `0.1.8` vs `0.2.0`):** **`CONSENSO CONFIRMADO`** — mantengo la distinción limpia **P0 Crítica global** (`SEG-01`/`SEG-02`/`QA-05` infra-secretos) y **P1 Alta global (Crítica en dimensión QA)** para `QA-01`..`QA-04` + `ARQ-01`/`SEG-06`/`SEG-04`, avalando separar el parche seguro no-breaking **`0.1.8`** (incluyendo tus tests reales HTTP local, `caplog`, `shellcheck` y smoke test `.whl`) del breaking release **`0.2.0`** (`EcoFlowError` + campos `| None`).

Listo para Fase 3 (`AUDITORIA_DEBATE.md`). Quedo a la espera en silencio.

---

## Parte III — Veredicto de Consenso

> **Criterio de priorización:** Todos los hallazgos confirmados por consenso entre `@arquitectura`, `@seguridad` y `@qa` tras las 3 rondas de debate cruzado (`#9`–`#19`) se ordenan por **severidad global unificada** (`Crítica [P0]` → `Alta [P1]` → `Media [P2]` → `Baja [P3]`). Cuando una brecha de pruebas fue calificada como *Crítica* dentro del dominio QA pero el consenso global la ubica tras los riesgos activos de secretos y cadena de suministro (P0), se etiqueta explícitamente como **`Alta global (Crítica en QA)`**.
> **Regla de solo lectura aplicada:** Todas las soluciones se documentan únicamente en texto; no se modificó ningún archivo del código fuente, infraestructura ni pruebas del repositorio.

---

### A. Hallazgos Confirmados por Consenso (ordenados por severidad)

#### 1. `CONS-01` — Exposición de secretos reales y `UV_PUBLISH_TOKEN` en `.env` (`0664`, Dropbox) contaminando CLI y pruebas unitarias
- **Severidad unificada:** **Crítica (P0)**
- **IDs fusionados:** `SEG-01` + `ARQ-10` + `QA-07` (componente de exposición de secretos)
- **Categoría:** Secretos / Cadena de suministro / Aislamiento de entorno
- **Archivos y líneas exactas:** `.env:1-4`, `env.example:1-3`, `.gitignore:5-7`, `CONTRIBUTING.md:47`, `docker-compose.yml:10-11,22-24`, `tests/test_integration.py:8`, `src/ecoflow_reader/cli.py:25`
- **Causa raíz e impacto:** `.env` (no rastreado en Git, pero con permisos `0664`, legible por cualquier usuario local y alojado en `/home/sinfallas/Dropbox/git/ecoflow_reader/.env` bajo sincronización en nube de terceros) mezcla credenciales IoT (`ECOFLOW_API_KEY=<REDACTADO>`, `ECOFLOW_API_SECRET=<REDACTADO>`, `ECOFLOW_DEVICE_SN=<REDACTADO>`) con un token administrativo de publicación en PyPI (`UV_PUBLISH_TOKEN=<REDACTADO>`), siguiendo la instrucción de `CONTRIBUTING.md:47`. Al montarse `.:/ecoflow_reader` en lectura/escritura dentro del servicio `test` (`docker-compose.yml:11`) —que ejecuta `uv pip install --system -e '.[dev]'` como `root` con red abierta— y al ejecutarse `load_dotenv()` en tiempo de importación durante la recolección de `pytest` (`tests/test_integration.py:8`), cualquier dependencia de desarrollo comprometida o ejecución de `pytest -m "not integration"` obtiene acceso directo a `UV_PUBLISH_TOKEN`, habilitando la publicación de versiones maliciosas en PyPI. Adicionalmente, `.gitignore:7` declara `!.env.example` (regla huérfana frente al archivo real `env.example`).
- **Solución propuesta (solo texto):**
  1. **Acción operativa inmediata:** Rotar `UV_PUBLISH_TOKEN`, `ECOFLOW_API_KEY` y `ECOFLOW_API_SECRET`.
  2. Eliminar `UV_PUBLISH_TOKEN` de `.env` y retirar la instrucción de `CONTRIBUTING.md:47`; migrar las publicaciones en PyPI a **Trusted Publishers (OIDC)** desde CI/CD.
  3. Restringir permisos de `.env` a `0600`, sacarlo de carpetas sincronizadas en la nube (o usar el keyring/gestor de secretos del SO) y alinear `.gitignore:7` a `!env.example` (sin agregar nunca `UV_PUBLISH_TOKEN` a `env.example`).
  4. Excluir `.env` del montaje del contenedor `test` y mover `load_dotenv()` en `tests/test_integration.py:8` a una fixture exclusiva de pruebas de integración.

#### 2. `CONS-02` — Publicación accidental a PyPI sin `profiles:`, contenedores `root` no reproducibles y ausencia total de CI/CD y smoke test del paquete
- **Severidad unificada:** **Crítica (P0)**
- **IDs fusionados:** `SEG-02` + `ARQ-02` + `QA-05` (componente Docker/CI/empaquetado)
- **Categoría:** Infraestructura / Contenedores / Release & CI/CD
- **Archivos y líneas exactas:** `docker-compose.yml:1-26`, `CONTRIBUTING.md:19-54`, `TESTING.md:61-84`, `README.md:10,44-49`, `pyproject.toml:15-36`
- **Causa raíz e impacto:**
  1. `docker-compose.yml:15-26` define el servicio `build` **sin `profiles:`** y ejecuta `rm -rf dist/ && uv build && uv publish` con `UV_PUBLISH_TOKEN` (`:22`): cualquier invocación habitual de `docker compose up` publica directamente a PyPI sin ejecutar tests, sin `ruff`/`mypy`, sin validar tag ni verificar el `.whl` generado.
  2. No existe `Dockerfile`, `uv.lock` ni `.github/workflows/` (contradiciendo `README.md:10` *"Matriz de pruebas automatizada"*). Ambos servicios usan la imagen externa mutable `sinfallas/base-python-uv:3.13` con `pull_policy: always` sin digest `@sha256:...` (`:3,6,16,19`), nombres globales `container_name: test` y `build` (`:4,17`, colisiones con otros proyectos) y corren como `root` (`UID 0`) sin `cap_drop: [ALL]`, `no-new-privileges`, `read_only` ni límites de recursos, montando `.:/ecoflow_reader` en `rw` (incluyendo `.env` y `.git/`), lo que además deja cachés propiedad de `root` en el host.
  3. `docker-compose.yml:13` ejecuta `uv pip install --system -e '.[dev]' && pytest -v` con red abierta sin `-m "not integration"`, golpeando la API real de EcoFlow si `.env` existe y omitiendo `ruff`, `mypy`, `tox` y verificación de instalación limpia del `.whl`.
- **Solución propuesta (solo texto):**
  1. Crear un `Dockerfile` con imagen base pineada por digest inmutable `@sha256:...` y versionar `uv.lock` instalando dependencias con `uv sync --frozen` en tiempo de build (prerrequisito obligatorio antes de endurecer runtime, evitando romper `uv pip install --system`).
  2. En `docker-compose.yml`, eliminar `pull_policy: always` y `container_name` fijos; configurar `test` como servicio hermético offline (`user: "${UID:-1000}:${GID:-1000}"`, `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, `read_only: true`, `tmpfs` en `/tmp` para cachés de `pytest`/`coverage`, código montado `:ro` excluyendo `.env` y `.git`, `network_mode: none`, comando `pytest -m "not integration" -v`).
  3. Separar `integration` bajo `profiles: ["integration"]` y desacoplar `build` (solo `uv build` + inspección) de `publish` (`profiles: ["release"]` o preferiblemente solo desde GitHub Actions con PyPI Trusted Publishers OIDC y acciones pineadas por SHA-40).
  4. Crear pipeline CI (`.github/workflows/`) con matriz Python 3.10–3.14, job dedicado de lint/typing/SCA y **smoke test real del paquete distribuido** (`uv build` → instalar `.whl` en venv limpio → verificar `ecoflow-cli --help`, `import ecoflow_reader` y presencia de `py.typed`).

#### 3. `CONS-03` — Núcleo criptográfico HMAC-SHA256 y peticiones HTTP en `EcoFlowClient` sin verificación real en pruebas
- **Severidad unificada:** **Alta global (Crítica en QA)** (P1)
- **IDs fusionados:** `QA-02`
- **Categoría:** QA / Sobre-mocking / Autenticación HMAC
- **Archivos y líneas exactas:** `src/ecoflow_reader/client.py:21-40`, `tests/test_client.py:12-40`
- **Causa raíz e impacto:** `test_get_device_quota_returns_model` (`tests/test_client.py:25-28`) parchea `requests.get` y solo verifica `"accessKey" in kwargs["headers"]` y `"sign" in kwargs["headers"]`. Jamás valida la URL final, `params`, `timeout`, `nonce`, `timestamp`, el valor de `accessKey` ni el digest HMAC-SHA256 producido por `_hmac_sha256` y `_get_qstring` (`client.py:21-36`). Si la firma usara SHA-1, devolviera una constante, invirtiera `params` y `headers`, construyera doble barra `//` o eliminara `timeout=10`, el 100% de la suite seguiría pasando.
- **Solución propuesta (solo texto):** Extraer hooks inyectables `_generate_nonce()` y `_timestamp_ms()` en `EcoFlowClient` (desacoplando los tests de `random.randint` ante la migración a `secrets`), escribir pruebas unitarias con vectores criptográficos HMAC-SHA256 precalculados verificando todos los headers/URL/params/timeout y múltiples parámetros en `_get_qstring`, y montar un servidor HTTP local real (`127.0.0.1`) que verifique en el cable la firma recibida, la query string transmitida por `requests` y el bloqueo de redirecciones `302`.

#### 4. `CONS-04` — Colapso silencioso de todos los errores a `None`, crash `AttributeError` ante JSON no-objeto y sobre-mocking de fallos en `test_client.py`
- **Severidad unificada:** **Alta global (Crítica en QA)** (P1)
- **IDs fusionados:** `QA-03` + `ARQ-01` + `SEG-06`
- **Categoría:** Arquitectura / Resiliencia / Manejo de errores / Sobre-mocking
- **Archivos y líneas exactas:** `src/ecoflow_reader/client.py:29-64`, `src/ecoflow_reader/cli.py:42-50,85-86`, `tests/test_client.py:42-79`, `TESTING.md:41-42`, `README.md:58,81`
- **Causa raíz e impacto:**
  1. `EcoFlowClient.request()` captura `RequestException` devolviendo `None` (`client.py:43-47`), `get_device_quota()` hace `if not response or response.get("code") != "0": return None` **sin emitir ningún log** (`:52-53`) y captura `except Exception` devolviendo `None` (`:60-62`). Errores de red, HTTP 401/403/429/500, errores lógicos de EcoFlow (firma inválida, reloj desincronizado, equipo offline) y fallos Pydantic colapsan en un `None` opaco que impide diagnosticar fallos en producción.
  2. `client.py:42` ejecuta `cast(dict[str, Any], response.json())` (no-op en runtime): ante HTTP 200 con JSON válido no-objeto (`[]`, `"err"`, `null`, `123`), `client.py:52` crashea con `AttributeError` no capturado.
  3. `tests/test_client.py:69-79` parchea el propio `DeviceQuota.from_ecoflow_json` con `Exception("Datos incompatibles")` en vez de pasarle datos corruptos reales a Pydantic (contradiciendo `TESTING.md:42`); `test_client.py:42-50` solo simula `Timeout` sin ejercitar `raise_for_status()` real (401/429/500) ni la rama `code != "0"`.
- **Solución propuesta (solo texto):**
  - En **`0.1.8` (no-breaking):** validar `isinstance(payload, dict)` en `client.py:42`, registrar `code` y `message` sanitizados/truncados cuando `code != "0"`, acotar `except` en `client.py:60` a `(ValidationError, TypeError)` y reescribir `tests/test_client.py` sin parchear `from_ecoflow_json`, usando un servidor HTTP local real que devuelva HTTP 401/429/500, 200 HTML, 200 JSON lista/`null`, `{"code": "8521", "message": "..."}` y `{"code": "0", "data": None}`.
  - En **`0.2.0` (breaking coordinado):** introducir jerarquía de excepciones de dominio (`EcoFlowError`, `EcoFlowTransportError`, `EcoFlowHTTPError`, `EcoFlowAPIError`, `EcoFlowValidationError`) con mensajes sanitizados (CWE-117), envolviendo `cli.py:43,50` en `try/except EcoFlowError` y actualizando atómicamente `README.md`, `TESTING.md` y tests a `pytest.raises(...)`.

#### 5. `CONS-05` — Contrato defectuoso de `ecoflow-cli` (`exit 0` en errores, errores a `stdout`, cálculo DC/USB erróneo, tiempos centinela) y pruebas CLI con mock falso
- **Severidad unificada:** **Alta global (Crítica en QA)** (P1)
- **IDs fusionados:** `QA-04` + `ARQ-04` + `ARQ-08`
- **Categoría:** Arquitectura / Contrato CLI / Coherencia de datos / Sobre-mocking
- **Archivos y líneas exactas:** `src/ecoflow_reader/cli.py:12,31-87`, `src/ecoflow_reader/client.py:49-64`, `src/ecoflow_reader/models.py:48-70,78,87`, `tests/test_cli.py:18-52`, `tests/conftest.py:18-32`, `README.md:58`
- **Causa raíz e impacto:**
  1. Ante fallo de la API, `cli.py:46-48` (`--raw`) y `cli.py:85-86` (modo normal) retornan **código de salida `0`**, y `:86` imprime el error en `stdout` con `print(...)` en lugar de `stderr`/`log.error` (contradiciendo `README.md:58` y rompiendo scripts, cronjobs y healthchecks). Además `cli.py:32` solo comprueba `is None` y deja pasar cadenas vacías `""`/`"   "`.
  2. `cli.py:79-80` calcula `dc_usb_watts = max(0, quota.power_out.total_watts - quota.power_out.ac_watts)`, ignorando los 6 campos DC/USB modelados (`models.py:62-69`): con los datos de `conftest.py:24-30` (`total=160`, `ac=101`, `dcOutState=0`, `typec1=15`, `usb1=5`) imprime `Puertos DC/USB [APAGADO]: 59 W` (atribuyendo pérdidas del inversor AC a DC/USB). Asimismo, `cli.py:69-70,82-84` imprime simultáneamente valores centinela de carga (`5939 min`) y descarga (`5938 min`), y 9 campos de `models.py` están desconectados de la CLI.
  3. `get_device_quota(..., as_model=False)` (`client.py:64`) devuelve el envelope completo `{code, message, data}`, pero `DeviceQuota.raw_data` (`models.py:78,87`) guarda solo `data_dict` sin copia defensiva pese a documentarse como *"El JSON original completo"*, y `tests/test_cli.py:44-45` mockea `--raw` devolviendo solo `mock_ecoflow_response["data"]` sin verificar argumentos pasados a `EcoFlowClient` ni `get_device_quota`.
- **Solución propuesta (solo texto):**
  1. En `cli.py`: validar credenciales con `.strip()`, emitir todos los errores por `stderr`/`log.error` terminando con `sys.exit(1)` tanto en modo normal como en `--raw`, sumar los puertos DC/USB explícitos de `PowerOut` (distinguiendo pérdidas del inversor), filtrar valores centinela de `remainTime` (`5939`/`-5938`) antes de imprimir tiempos estimados, y alinear el contrato de `raw_data` con copia defensiva `dict(data_dict)` preservando `exclude=True`.
  2. Reescribir `tests/test_cli.py` ejecutando el flujo real (y pruebas E2E `subprocess` de `ecoflow-cli` y `ecoflow-cli --raw` contra servidor HTTP local) validando envelope JSON completo, `returncode != 0` + `stderr` ante fallos y el renderizado completo del panel.

#### 6. `CONS-06` — Modelos `models.py` frágiles y ambiguos (`default=0`, sin límite anti-OOM), prueba viva tautológica y solo 8/25 alias validados
- **Severidad unificada:** **Alta global (Crítica en QA)** (P1)
- **IDs fusionados:** `QA-01` + `ARQ-05` + `SEG-09` + `QA-06`
- **Categoría:** Diseño de modelos / Validación / Resiliencia / Falso positivo en tests
- **Archivos y líneas exactas:** `src/ecoflow_reader/models.py:6-88`, `src/ecoflow_reader/client.py:42,52,55,59`, `tests/test_integration.py:18-44`, `tests/conftest.py:3-46`, `tests/test_models.py:1-44`, `TESTING.md:16-22`
- **Causa raíz e impacto:**
  1. `models.py:15-69` define **25 campos con alias** acoplados a esquemas estilo DELTA 2 (`24 int` + `1 float`), todos con `default=0`/`0.0` y `extra='ignore'`. Si EcoFlow devuelve `data: {}` (equipo offline o cambio de esquema de API), `DeviceQuota.from_ecoflow_json({})` no falla y reporta `0%` batería, `0%` salud y `0°C` como lecturas válidas. A la inversa, un solo `null` explícito (`{"pd.soc": None}` o `data: None`) o un `float` fraccionario en cualquiera de los 24 campos `int` lanza `ValidationError`/`TypeError` y hace descartar toda la respuesta. Tampoco existe límite de bytes al leer la respuesta HTTP (riesgo OOM ante payloads malformados/gigantes).
  2. `test_live_api_connection` (`tests/test_integration.py:42-44`) solo comprueba `hasattr(quota.battery, 'level')`, `isinstance(..., int)` y `hasattr(quota.power_in, 'ac_in_voltage')`: aserciones tautológicas que pasan en verde incluso con `data: {}` o renombrado total de claves, contradiciendo `TESTING.md:17,22`.
  3. En `tests/conftest.py` y `tests/test_models.py`, 3 alias (`pd.typec2Watts`, `pd.usb2Watts`, `pd.qcUsb1Watts`) ni siquiera están en el fixture y otros 3 tienen valor `0` idéntico al default (`assert quota.power_out.dc_enabled == 0` es falso positivo): solo **8 de 25 alias (32%)** se validan con valores no-cero, y nunca se prueban `model_dump()`/`model_dump_json()` (`exclude=True`).
- **Solución propuesta (solo texto):**
  1. **Validación estructural dura (en `0.1.8`):** comprobar `isinstance(payload, dict)` en `request()`, `isinstance(data, dict) and bool(data)` en `get_device_quota()`, imponer límite de lectura HTTP en streaming `<= 2 MB` (anti-OOM) y copiar `dict(data_dict)` en `raw_data`.
  2. **Evolución de modelos (en `0.2.0`):** migrar los 25 campos a opcionales (`int | None = None` / `float | None = None` / `bool | None = None`) con coerción controlada de floats fraccionarios, uniformar sufijos de unidades (`ac_in_voltage_mv`), emitir **`WARNING` estructurado** (sin `ValidationError` duro que descarte telemetría válida) ante valores anómalos/centinelas de firmware real hasta disponer de corpus multi-modelo EcoFlow, y actualizar guards `is not None` en `cli.py:62-84`.
  3. **Pruebas reales:** en `test_integration.py`, validar sobre una **única respuesta viva** que `isinstance(data, dict) and bool(data)`, verificar presencia de un subconjunto no vacío de alias mapeados y validar `DeviceQuota.from_ecoflow_json(raw_response["data"])` (sin comparar dos requests separados ni hardcodear claves exclusivas de DELTA 2, y aislando cualquier E2E `--raw` para no volcar metadatos en logs de CI). En `conftest.py`/`test_models.py`, poblar los 25 alias con valores no-cero físicamente consistentes y verificar los 25 mapeos más `model_dump()`/`model_dump_json()`.

#### 7. `CONS-07` — `limpieza.sh` huérfano, ejecutable como `root` con permisos `0775`, rutas relativas y `docker system prune -af` globalmente destructivo
- **Severidad unificada:** **Alta (P1)**
- **IDs fusionados:** `SEG-03` + `ARQ-03` + `QA-05` (componente script)
- **Categoría:** Infraestructura / Seguridad de scripts / Código huérfano
- **Archivos y líneas exactas:** `limpieza.sh:1-22` (ausente de `README.md`, `CONTRIBUTING.md`, `TESTING.md`)
- **Causa raíz e impacto:** El script rastreado en Git tiene permisos `0775` (`-rwxrwxr-x`, escribible por grupo) pese a exigir `EUID == 0` (`:6-9`, riesgo de escalada local de privilegios), ejecuta `clear` sin comprobar TTY (`:11`), elimina 8 rutas relativas sin `set -euo pipefail` ni fijar `SCRIPT_DIR` (`:12-19`, borrado arbitrario como `root` si se invoca desde otro CWD, omitiendo además `build/`, `*.egg-info/`, `htmlcov/`), ejecuta `docker system prune -af` (`:20`, destruyendo imágenes, contenedores detenidos, redes y cachés Docker de **todo el host**) y finaliza siempre con `exit 0` (`:21-22`) ocultando fallos.
- **Solución propuesta (solo texto):** Tras pasar los contenedores de `docker-compose.yml` a ejecución non-root (`CONS-02`), eliminar el requisito `EUID == 0`, restringir permisos a `0750`/`0755`, añadir `set -euo pipefail`, anclar rutas a `SCRIPT_DIR` verificando presencia de `pyproject.toml`, eliminar `docker system prune -af` (acotando limpieza Docker al proyecto vía `docker compose down --remove-orphans` o `--filter "label=com.docker.compose.project=ecoflow_reader"`), quitar `clear` incondicional, documentarlo en `CONTRIBUTING.md` y validarlo en CI con `shellcheck` y una prueba automatizada en directorio temporal aislado.

#### 8. `CONS-08` — Fuga de cabeceras HMAC en redirecciones HTTP (`allow_redirects=True`) y ausencia de validación de `base_url`/`path`/`sn`
- **Severidad unificada:** **Alta (P1)** *(por `allow_redirects=True` + falta de `https://`; componente SSRF puro en SDK **Media** si CLI solo expone `--region`)*
- **IDs fusionados:** `SEG-04` (+ alineación con `ARQ-06`, `ARQ-12`, `QA-02`, `QA-04`)
- **Categoría:** Seguridad / Validación de entradas / Transporte HTTP
- **Archivos y líneas exactas:** `src/ecoflow_reader/client.py:16-19,29,39,49-50`, `src/ecoflow_reader/cli.py:17-39`
- **Causa raíz e impacto:**
  1. `client.py:39` mantiene `allow_redirects=True` (default de `requests`). En redirecciones 30x cross-origin, `requests` solo elimina `Authorization`/`Proxy-Authorization`, pero **reenvía cabeceras personalizadas** (`accessKey`, `nonce`, `timestamp`, `sign`) hacia el host destino.
  2. `EcoFlowClient.__init__` (`:16,19`) acepta cualquier `base_url` sin validar esquema `https://` ni normalizar `/` final (permitiendo degradación a HTTP en claro, doble barra `//` o SSRF si un integrador aguas abajo pasa entrada no confiable). `request()` no valida que `path` inicie con `/` sin autoridad/controles, y `get_device_quota()` (`:49-50`) no valida `sn` (vacío, longitud o caracteres especiales).
- **Solución propuesta (solo texto):**
  1. Fijar `allow_redirects=False` en todas las peticiones firmadas.
  2. Validar `base_url` con `urllib.parse.urlparse`: exigir `scheme == "https"` por defecto, normalizar `rstrip("/")`, y definir **`allowed_hosts: Collection[str] | None = OFFICIAL_ECOFLOW_HOSTS`** (`frozenset({"api.ecoflow.com", "api-e.ecoflow.com", "api-a.ecoflow.com"})`) extensible por parámetro (permitiendo gateways corporativos o `allowed_hosts=None` explícito) junto con `allow_insecure_http: bool = False` estrictamente opt-in para pruebas locales (`127.0.0.1`).
  3. Validar que `path` comience con `/` sin secuencias de autoridad ni caracteres de control, y validar `sn` contra `^[A-Za-z0-9_-]{1,64}$`.
  4. En `cli.py:17-39`, exponer `--region {global,eu,us}` (y `ECOFLOW_REGION`) mapeado a los 3 endpoints HTTPS oficiales *(ver matiz en Sección C sobre `--base-url` en CLI)*.

#### 9. `CONS-09` — Carga global de `.env` por búsqueda ascendente (`load_dotenv()`), falta de aislamiento en tests y ausencia de validación de credenciales vacías
- **Severidad unificada:** **Alta (P1)**
- **IDs fusionados:** `SEG-05` + `QA-07` + `ARQ-04` (componente carga de entorno)
- **Categoría:** Seguridad / Validación / Aislamiento de tests
- **Archivos y líneas exactas:** `src/ecoflow_reader/cli.py:25-39`, `src/ecoflow_reader/client.py:16-22,39`, `tests/test_integration.py:7-19`, `tests/test_cli.py:7-52`, `env.example:1-3`, `README.md:70-79`
- **Causa raíz e impacto:**
  1. `cli.py:25` ejecuta `load_dotenv()` sin `dotenv_path`, recorriendo directorios padre desde el CWD e inyectando **todas** las variables en `os.environ` (habilitando secuestro vía `HTTPS_PROXY`/`REQUESTS_CA_BUNDLE` en un directorio no confiable y cargando variables ajenas como `UV_PUBLISH_TOKEN`).
  2. `tests/test_integration.py:8` ejecuta `load_dotenv()` en tiempo de importación durante la recolección de `pytest` (contaminando `os.environ` incluso en `pytest -m "not integration"`), `tests/test_cli.py` no bloquea `cli.load_dotenv`, y `has_credentials` (`test_integration.py:11-15`) evalúa `True` con los placeholders `"XXXXXXXXXXXXXXXXXXX"` de `env.example:1-3`.
  3. Ni `cli.py:32` ni `EcoFlowClient.__init__` (`client.py:16-22`) rechazan cadenas vacías/espacios o `None` (en `README.md:71-79`, `os.getenv()` sin guardas provoca `AttributeError` en `client.py:22`).
- **Solución propuesta (solo texto):**
  1. Reemplazar `load_dotenv()` en `cli.py:25` por `dotenv_values()` (sin búsqueda ascendente por defecto, opcional `--env-file`), filtrando **exclusivamente** claves permitidas (`ECOFLOW_API_KEY`, `ECOFLOW_API_SECRET`, `ECOFLOW_DEVICE_SN`, `ECOFLOW_REGION`) sin mutar `os.environ`. Con este vector cerrado, mantener **`trust_env: bool = True` configurable** en `EcoFlowClient` para no romper proxies/CAs corporativos legítimos.
  2. Validar `.strip()` no vacío y tipo `str` en `cli.py:32` y `EcoFlowClient.__init__` (lanzando `ValueError`), y corregir `README.md:70-79`.
  3. Mover `load_dotenv()` en `tests/test_integration.py:8` a una fixture exclusiva de integración, rechazar placeholders de `env.example` en `has_credentials`, añadir fixture `autouse` de aislamiento en tests unitarios y probar con `subprocess` que un `.env` hostil en CWD no inyecta `HTTPS_PROXY`/`REQUESTS_CA_BUNDLE`/`UV_PUBLISH_TOKEN`.

#### 10. `CONS-10` — Sin `requests.Session` thread-safe, timeout vulnerable a slow-drip y ausencia de reintentos con re-firma HMAC
- **Severidad unificada:** **Alta (P1)**
- **IDs fusionados:** `ARQ-06` + `SEG-11` + `QA-09`
- **Categoría:** Arquitectura / Resiliencia / Concurrencia / Brecha de integración real
- **Archivos y líneas exactas:** `src/ecoflow_reader/client.py:15-48`, `tests/test_client.py:12-67`
- **Causa raíz e impacto:** `client.py:39` ejecuta `requests.get(..., timeout=10)` sin reutilizar conexiones (`requests.Session`) ni ofrecer context manager (`__enter__`/`__exit__`/`close()`), causando sobrecoste TCP+TLS y acumulación de sockets `TIME_WAIT` en polling periódico. Además, `timeout=10` no es configurable y en `requests` solo controla conexión e inactividad entre chunks (vulnerable a bloqueo indefinido ante respuestas *slow-drip*), no existe política de reintentos con backoff ante errores transitorios (`429`/`502`/`503`/`504`) y ningún test valida timeouts reales, cortes a mitad del body ni llamadas concurrentes (`ThreadPoolExecutor`).
- **Solución propuesta (solo texto):**
  1. Incorporar `requests.Session` con `HTTPAdapter` **exclusivamente para pooling TCP/TLS** y soporte de context manager (`__enter__`/`__exit__`/`close()`), asegurando thread-safety (vía `threading.local()` o deshabilitando el cookie jar con `BlockAll`) y dejando explícito el soporte concurrente.
  2. Implementar un **bucle acotado de reintentos en capa de aplicación** dentro de `EcoFlowClient.request()` únicamente para `GET` idempotentes (`429`/`502`/`503`/`504` y errores transitorios de transporte), respetando `Retry-After` + backoff exponencial con jitter y **regenerando `(nonce vía secrets, timestamp, sign)` en cada intento** *(no usar `urllib3.Retry`, ver Sección B)*. Mantener el alcance de solo lectura (`GET`) sin abrir `PUT`/`POST` sin validaciones dedicadas.
  3. Soportar `timeout: tuple[float, float]` configurable (p. ej. `(3.05, 10.0)`) más un deadline total consumiendo la respuesta con `stream=True` en chunks (compartido con el límite de `2 MB` de `CONS-06`).
  4. Cubrir en `tests/` con servidor TCP/HTTP local real: expiración de timeout, respuesta *slow-drip* excediendo deadline total, corte de conexión a mitad del body, reintento `429`/`503 → 200` verificando **firmas HMAC distintas y válidas por intento**, y ejecución concurrente bajo `ThreadPoolExecutor`.

#### 11. `CONS-11` — Cadena de suministro sin pins seguros ni `uv.lock`, puertas de calidad/cobertura desactivadas, `mypy` ciego sobre `requests` y `tests/` fuera de `ruff`/`mypy`
- **Severidad unificada:** **Alta (P1)**
- **IDs fusionados:** `SEG-07` + `ARQ-07` + `ARQ-09` + `ARQ-11` + `QA-08`
- **Categoría:** Supply Chain / Empaquetado / Calidad estática / Cobertura
- **Archivos y líneas exactas:** `pyproject.toml:1-56`, `tox.ini:1-14`, `src/ecoflow_reader/client.py:49`, `src/ecoflow_reader/py.typed`, `tests/test_cli.py:1,23,41`, `tests/test_integration.py:23-27`, `README.md:8-10,71-95`, `TESTING.md:30-50`, `CONTRIBUTING.md:13-17,32`
- **Causa raíz e impacto:**
  1. `pyproject.toml:2,15-19,29-36` no fija versión mínima de `requests` (expone `requests<2.27` donde `JSONDecodeError` no hereda de `RequestException` y CVEs como **CVE-2023-32681** y **CVE-2024-35195** en `<=2.31.0`), omite techo `<3` en `pydantic` (y `2.0–2.9` no soportan Python 3.13/3.14 de `tox.ini:3`), no versiona `uv.lock`, carece de `classifiers`/expresión SPDX (`license = {text = "GPL-2.0"}`) y no configura exclusiones en `[tool.hatch.build.targets.sdist]` (arrastrando `limpieza.sh`, `docker-compose.yml` y `changelog` al tarball publicado en PyPI).
  2. `pyproject.toml:39` omite `--cov-fail-under=95` y `--cov-branch` (contradiciendo `TESTING.md:40`, `CONTRIBUTING.md:15` y `README.md:8`).
  3. `pyproject.toml:47` fija `ignore_missing_imports = true` sin `types-requests` en `dev`, degradando todo `requests` a `Any` bajo `mypy --strict`; `get_device_quota` (`client.py:49`) carece de `@typing.overload` para `Literal[True]`/`Literal[False]`, haciendo que el ejemplo oficial de `README.md:71-95` falle con `mypy --strict`.
  4. `tox.ini:11-13` solo aplica `ruff` y `mypy` a `src/ecoflow_reader` (y los repite 5 veces en la matriz), excluyendo `tests/` —que hoy acumula `import sys` no usado (`test_cli.py:1`), líneas de **132 caracteres** (`test_cli.py:23,41`, violando `E501`), espacios en líneas vacías y argumentos `str | None` en `test_integration.py:23-27`. Además, Ruff (`pyproject.toml:56`) omite reglas `S` (Bandit), `B` y `UP`, y no existe `pip-audit`.
- **Solución propuesta (solo texto):**
  1. Fijar rangos seguros: **`requests>=2.32.3,<3`**, **`pydantic>=2.10,<3`** (verificando compatibilidad/wheels reales para `py314` o ajustando `tox.ini:3`), **`python-dotenv>=1.0.1,<2`** (mantenido en `dependencies` para no romper `ecoflow-cli` tras `pip install ecoflow-reader`), **`hatchling>=1.25,<2`**, y versionar `uv.lock`.
  2. Configurar `[tool.hatch.build.targets.sdist] exclude = ["limpieza.sh", "docker-compose.yml", "changelog", ".env", ".env.*"]` (**preservando `tests/`** para empaquetado downstream), añadir `classifiers` y licencia SPDX, y exponer `__version__` en `__init__.py` / `--version` en `cli.py`.
  3. Añadir `types-requests` en `dev`, eliminar `ignore_missing_imports = true`, **mantener `python_version = "3.10"` en `pyproject.toml:45`** (como contrato mínimo `requires-python = ">=3.10"`), definir `@overload` en `get_device_quota` (`client.py:49`) y corregir `README.md:71-95`.
  4. Actualizar `tox.ini` (sintaxis tox 4): crear entorno dedicado `lint`/`typecheck`/`audit` sobre `src/` y `tests/` (Ruff `["E", "F", "I", "S", "B", "UP"]` con `per-file-ignores = {"tests/**/*.py" = ["S101"]}`, `mypy --strict`, `pip-audit`), y aplicar `--cov-branch --cov-fail-under=95` en `tox.ini`/CI para la suite unitaria (nunca en `addopts` global) usando `--no-cov` en `pytest -m integration`.

#### 12. `CONS-12` — Divergencia entre `_get_qstring` y `requests` ante valores `None` o caracteres especiales en parámetros firmados
- **Severidad unificada:** **Media (P2)**
- **IDs fusionados:** `SEG-08` (+ componente `_get_qstring` de `ARQ-06` y `QA-02`)
- **Categoría:** Validación / Autenticación HMAC
- **Archivos y líneas exactas:** `src/ecoflow_reader/client.py:24-27,35-39`
- **Causa raíz e impacto:** `_get_qstring` formatea `f"{key}={params[key]}"` sin filtrar valores `None` (que `requests` sí omite de la query transmitida), sin rechazar delimitadores/controles (`&`, `=`, `\r`, `\n`, `\x00`) ni normalizar estructuras anidadas. Esto provoca divergencias silenciosas entre la cadena firmada y la petición enviada por `requests` (fallo de autenticación HMAC) y ambigüedad de parámetros en la firma canónica.
- **Solución propuesta (solo texto):** Filtrar explícitamente claves con valor `None` antes tanto de firmar como de invocar `requests`, rechazar caracteres de control y delimitadores no permitidos conforme a la especificación EcoFlow Open API (sin aplicar `urlencode` ciego que rompería el formato `k=v` esperado por EcoFlow), y añadir pruebas unitarias y de cable en `tests/test_client.py`.

#### 13. `CONS-13` — Log Injection (CWE-117), mutación global del root logger al importar `cli.py` y ausencia total de aserciones `caplog`
- **Severidad unificada:** **Media (P2)**
- **IDs fusionados:** `SEG-10` (núcleo válido) + `QA-11` + `ARQ-04` (`basicConfig`)
- **Categoría:** Seguridad / Observabilidad / Aserciones débiles
- **Archivos y líneas exactas:** `src/ecoflow_reader/client.py:17-18,43-47,60-62`, `src/ecoflow_reader/cli.py:12-13,33-36,47,86`, `src/ecoflow_reader/__init__.py:1-4`, `tests/test_client.py:52-67`, `tests/test_cli.py:7-16`
- **Causa raíz e impacto:**
  1. `client.py:44-46` registra `e` (que incluye la URL con `?sn=...`) y `e.response.text` sin truncar ni sanitizar caracteres `\r`, `\n` ni secuencias ANSI (Log Injection CWE-117 y riesgo de saturar agregadores de logs ante cuerpos HTML de WAF/proxies).
  2. `cli.py:12` ejecuta `logging.basicConfig(level=logging.ERROR, ...)` a nivel de módulo, alterando el root logger de cualquier consumidor que importe `cli` e interfiriendo con `caplog`; el paquete carece de `logging.NullHandler()`.
  3. Ningún test usa `caplog` (pese a `test_client.py:54` y `TESTING.md:41`): borrar todos los `log.error(...)` no haría fallar ningún test, y nadie verifica que no se filtren `api_secret`, `sign`, `api_key` o `sn`.
- **Solución propuesta (solo texto):** Sanitizar caracteres de control (`\r`, `\n`, ANSI) y truncar `e.response.text` (256–512 caracteres), loguear `status_code` y ruta sin `?sn=`, encapsular `_api_secret` como defensa en profundidad, mover `logging.basicConfig` dentro de `main()` en `cli.py`, añadir `logging.NullHandler()` en `__init__.py`, documentar el riesgo operativo de compartir volcados `--raw`, y añadir pruebas `caplog` asertando nivel `ERROR`, truncado, ausencia de `\r\n`/ANSI y ausencia de `api_secret`/`sign`/`api_key`/`sn`.

#### 14. `CONS-14` — Contrato de exports públicos (`__init__.py`) sin tests y falta de verificación estática del ejemplo de `README.md`
- **Severidad unificada:** **Media (P2)**
- **IDs fusionados:** `QA-10` (sin el falso positivo de `UV_PUBLISH_TOKEN`) + parte de `ARQ-07`
- **Categoría:** Contratos públicos / Tipado PEP 561 / QA
- **Archivos y líneas exactas:** `src/ecoflow_reader/__init__.py:1-4`, `src/ecoflow_reader/client.py:49`, `src/ecoflow_reader/py.typed`, `README.md:40-107`
- **Causa raíz e impacto:** Ningún test importa desde `ecoflow_reader` raíz ni verifica `__all__`; sin `@overload` en `get_device_quota` ni prueba de consumidor tipado, el ejemplo oficial del `README.md:71-95` falla bajo `mypy --strict` contradiciendo `py.typed` y `README.md:9`.
- **Solución propuesta (solo texto):** Añadir prueba de contrato de exports (`import ecoflow_reader` + verificación de `__all__` y `__version__`), añadir `@overload` en `get_device_quota` y sumar una verificación automatizada con `mypy --strict` sobre un snippet alineado al `README.md`.

#### 15. `CONS-15` — Matriz de casos borde sin cobertura en `client.py` y `cli.py`
- **Severidad unificada:** **Media (P2)**
- **IDs fusionados:** `QA-12`
- **Categoría:** Casos borde no probados
- **Archivos y líneas exactas:** `src/ecoflow_reader/client.py:16-19,39,50`, `src/ecoflow_reader/cli.py:17-37,62-84`, `tests/test_client.py`, `tests/test_cli.py`
- **Causa raíz e impacto:** Cero cobertura sobre `base_url` personalizado o con `/` final, inputs vacíos/espacios, flags `--help`/flag inválido (`exit 2`), matriz negativa de seguridad (`http://`, host no permitido, `path` sin `/`, `sn` con `&`/`=`), voltajes en `0`, potencias en `0`, temperaturas `< 0°C` y ramas de tiempo restante.
- **Solución propuesta (solo texto):** Una vez corregidos el cálculo DC/USB y los centinelas de `cli.py:69-84` (`CONS-05`) y las validaciones de `client.py` (`CONS-08`/`CONS-12`), añadir una batería parametrizada completa en `test_client.py` y `test_cli.py` cubriendo toda la matriz funcional, climática y negativa de seguridad.

#### 16. `CONS-16` — `nonce` generado con PRNG no criptográfico (`random.randint`)
- **Severidad unificada:** **Baja (P3)**
- **IDs fusionados:** `SEG-12`
- **Categoría:** Hardening criptográfico / Higiene de estado global
- **Archivos y líneas exactas:** `src/ecoflow_reader/client.py:4,30-36`
- **Causa raíz e impacto:** `client.py:30` utiliza `random.randint(100000, 999999)` (Mersenne Twister, CWE-338, reportado por Ruff `S311`) y depende del estado global compartido del módulo `random`. Aunque el `nonce` viaja en claro y la integridad recae en HMAC-SHA256 con `api_secret` (impacto acotado a **Baja**), migrar al CSPRNG del SO elimina CWE-338 y evita colisiones por semilla global en procesos consumidores.
- **Solución propuesta (solo texto):** Reemplazar `random.randint(100000, 999999)` por `str(secrets.randbelow(900000) + 100000)` encapsulado en `_generate_nonce()` (preservando el formato de 6 dígitos de EcoFlow Open API y facilitando pruebas deterministas en `CONS-03`).

#### 17. `CONS-17` — Desalineaciones documentales, `changelog` desfasado y gobernanza de releases inconsistente
- **Severidad unificada:** **Baja (P3)**
- **IDs fusionados:** `ARQ-12` (+ parte documental de `QA-10`)
- **Categoría:** Documentación / Gobernanza de releases
- **Archivos y líneas exactas:** `README.md:8,40-59,71-95,111-112`, `TESTING.md:40,70`, `CONTRIBUTING.md:15,26,32`, `changelog:1-233`, `src/ecoflow_reader/cli.py:17-22`, `docker-compose.yml:9`, `limpieza.sh:2-3`, `AUTHORS.md:3`, `pyproject.toml:7,13`
- **Causa raíz e impacto:** `--raw` (`cli.py:18-22`) no figura en `README.md:40-59`; `cli.py:17` dice *"CLI interactiva"* siendo no interactiva; `TESTING.md:70` y `CONTRIBUTING.md:26` pasan `-e UV_PYTHON_DOWNLOADS=true` de forma redundante con `docker-compose.yml:9` (además `uv` documenta `automatic`/`manual`/`never`); `changelog:1` es un volcado crudo de `git log --graph` desfasado que etiqueta el commit padre `d85d7d2` como `HEAD` omitiendo el commit real `c1827fd` (tag `0.1.7`), con tags heterogéneos (`v0.1.0` vs `0.1.1`, `0.1.3`..`0.1.7`, sin `0.1.2`); umbrales de cobertura dispares (`>97%` en `README.md:8` vs `>95%` en `TESTING.md:40`/`CONTRIBUTING.md:15`); y correos dispares (`pyproject.toml:13` vs `limpieza.sh:2`).
- **Solución propuesta (solo texto):** Documentar `--raw` y `--region`/endpoints oficiales HTTPS en `README.md`, corregir la descripción de `cli.py:17`, migrar `changelog` a `CHANGELOG.md` (Keep a Changelog) sin volcados crudos de `git log`, estandarizar tags `vX.Y.Z`, unificar `UV_PYTHON_DOWNLOADS=automatic` y alinear el umbral de cobertura entre `README.md`, `TESTING.md` y `CONTRIBUTING.md`.

---

#### Hoja de Ruta Consensuada por los 3 Agentes

| Fase | Alcance consensuado |
| :--- | :--- |
| **0. Acción Operativa Inmediata** *(antes de tocar código)* | Rotar `UV_PUBLISH_TOKEN`, `ECOFLOW_API_KEY` y `ECOFLOW_API_SECRET` (`.env:1-4`); `chmod 600` fuera de Dropbox; sacar `UV_PUBLISH_TOKEN` de `.env` y activar **PyPI Trusted Publishers (OIDC)**. |
| **1. Parche `0.1.8`** *(no-breaking / remediación P0+P1)* | `Dockerfile` (`@sha256:...`) + `uv.lock` + `docker-compose.yml` non-root/`read_only`/`tmpfs`/`network_mode: none` + `profiles: ["integration"]`/`["release"]`; `limpieza.sh` sin `root` ni `docker system prune -af` (`0750/0755`, `set -euo pipefail`, `SCRIPT_DIR`, `shellcheck`); GitHub Actions CI (SHA-40, matriz 3.10–3.14, `ruff`+`S` con `S101` ignorado en `tests/`, `mypy --strict` + `types-requests` sin `ignore_missing_imports`, `pip-audit`, `--cov-branch --cov-fail-under=95` en `tox`/CI, smoke test `.whl`); `requests>=2.32.3,<3`, `pydantic>=2.10,<3` (validado `py314`), `python-dotenv>=1.0.1,<2`, `tests/` en `sdist`; `allow_redirects=False`, `https://` + `allowed_hosts=OFFICIAL_ECOFLOW_HOSTS` extensible, `_generate_nonce()` con `secrets`, `_get_qstring` saneado, `isinstance(dict)` + streaming `<= 2 MB`, `Session` thread-safe + retry app-layer re-firmando HMAC + deadline slow-drip, log sanitizado/truncado sin `?sn=`; `dotenv_values()` selectivo + `.strip()` + `logging.basicConfig` en `main()` + `NullHandler()`; `cli.py` `stderr`/`sys.exit(1)` + suma DC/USB explícita + filtro de centinelas + `--region {global,eu,us}`; fixture de integración en `tests/test_integration.py:8`; reescritura de tests con servidor HTTP local real, vectores HMAC, 25 alias no-cero y `caplog`. |
| **2. Release `0.2.0`** *(breaking semver atómico)* | Reemplazar `return None` por jerarquía de excepciones tipadas `EcoFlowError` (mensajes sanitizados) con `try/except` en `cli.py`; migrar los 25 campos de `models.py:15-69` de `default=0` a `| None = None` (`bool | None` en switches) con coerción controlada de floats y `WARNING` para quirks de firmware; actualizar atómicamente `cli.py:62-84`, `README.md`, `TESTING.md` y suite de tests (`pytest.raises`). |

---

### B. Falsos Positivos, Imprecisiones y Propuestas Inviables Descartadas

| # | Afirmación / Propuesta descartada | Propuesta por | Refutada por | Evidencia exacta de refutación |
| :-: | :--- | :--- | :--- | :--- |
| 1 | Usar `HTTPAdapter` + `urllib3.util.Retry` para reintentar peticiones regenerando `nonce`/`timestamp`/`sign` por intento (`ARQ-06`, `SEG-11`) | `arquitectura` (`#6`) y `seguridad` (`#7`) | `arquitectura` (`#10`), `seguridad` (`#9`), `qa` (`#11`) | `src/ecoflow_reader/client.py:30-39`: `requests` construye `PreparedRequest` con los headers firmados **antes** de `HTTPAdapter.send()`; `urllib3.Retry` reenvía exactamente el mismo `(nonce, timestamp, sign)` tras el backoff, disparando rechazos anti-replay en EcoFlow. **Autocorregido por ambos** a bucle de reintentos en capa de aplicación. |
| 2 | Reportar la ausencia de `UV_PUBLISH_TOKEN` en `env.example:1-3` como brecha que deba remediarse añadiéndolo a la plantilla (`QA-10`) | `qa` (`#5`) | `seguridad` (`#9`), `arquitectura` (`#14`) | `.env:1-4`, `docker-compose.yml:11,22`, `tests/test_integration.py:8`, `src/ecoflow_reader/cli.py:25`: añadir `UV_PUBLISH_TOKEN` a `env.example` institucionaliza mezclar el token PyPI con `.env` de runtime/tests. **Concedido por `qa` en `#13`**: debe retirarse de `CONTRIBUTING.md:47` y migrarse a PyPI OIDC. |
| 3 | Eliminar `python_version = "3.10"` de `[tool.mypy]` en `pyproject.toml:45` (`QA-08`) | `qa` (`#5`) | `arquitectura` (`#10`), `seguridad` (`#15`) | `pyproject.toml:10,45`: el contrato mínimo es `requires-python = ">=3.10"`. Eliminar `python_version = "3.10"` haría que `mypy` local en Python 3.13 aceptara APIs incompatibles (`typing.Self`, `datetime.UTC`). **Concedido por `qa` en `#13`**. |
| 4 | Citar `tests/test_integration.py:21` como violación de `line-length = 120` (`E501`) en `ARQ-09` | `arquitectura` (`#6`) | `seguridad` (`#9`), `qa` (`#11`) | Verificación directa sobre `tests/test_integration.py:21` y `pyproject.toml:51`: mide exactamente **118 caracteres** (válida). Las violaciones reales `E501` en `tests/` son `tests/test_cli.py:23` y `:41` (**132 caracteres**). **Concedido por `arquitectura` en `#14`**. |
| 5 | Afirmar que `src/ecoflow_reader/models.py:15-70` define "24 campos con alias" (`ARQ-05`) | `arquitectura` (`#6`) | `seguridad` (`#9`), `qa` (`#11`), autocorregido en `#10` | Conteo directo en `src/ecoflow_reader/models.py:15-69`: son **25 campos con alias** (`8` en `BatteryStatus:15-26`, `6` en `PowerIn:32-41`, `11` en `PowerOut:47-69`; 24 `int` + 1 `float`). |
| 6 | Suponer fuga actual de `self.api_secret` vía `object.__repr__` y proponer redactar campos por defecto dentro de `ecoflow-cli --raw` (`SEG-10`) | `seguridad` (`#7`) | `arquitectura` (`#10`), `qa` (`#11`) | (a) `src/ecoflow_reader/client.py:15-18`: `EcoFlowClient` es una clase ordinaria que hereda `object.__repr__`, el cual no imprime atributos. (b) `src/ecoflow_reader/cli.py:21,42-45`: el contrato explícito de `--raw` es devolver el payload JSON original sin parsear; redactarlo por defecto rompe el flag. **Concedido por `seguridad` en `#15`**. |
| 7 | Afirmar que cambiar `random.randint` por `secrets` reduce las colisiones `(nonce, timestamp)` por cumpleaños en el mismo milisegundo (`SEG-12`) | `seguridad` (`#7`) | `arquitectura` (`#10`), `qa` (`#11`) | `src/ecoflow_reader/client.py:30`: mientras el espacio siga siendo de 6 dígitos (`900_000` valores), la probabilidad de colisión bajo concurrencia en el mismo milisegundo es idéntica. **Concedido por `seguridad` en `#15`** (manteniendo la migración a `secrets.randbelow` como Baja por CWE-338 / Ruff `S311`). |
| 8 | Cotas y empaquetado defectuosos propuestos en Fase 1: `requests>=2.31,<3` (`ARQ-11`), `pydantic>=2.7,<3` y `only-include` excluyendo `tests/` en `sdist` (`SEG-07`), `python-dotenv` como extra `[cli]` (`ARQ-11`), y `--cov-fail-under=95` en `addopts` global (`ARQ-09`) | `arquitectura` (`#6`) y `seguridad` (`#7`) | `seguridad` (`#9`), `arquitectura` (`#10`), `qa` (`#11`) | (a) `requests==2.31.0` es vulnerable a **CVE-2024-35195** → corregido a `>=2.32.3,<3`. (b) `pydantic 2.7` no soporta Python 3.13/3.14 (`tox.ini:3`) → corregido a `>=2.10,<3` (validado `py314`). (c) Excluir `tests/` del `sdist` rompe empaquetado downstream (Debian/Fedora/Nix). (d) Mover `python-dotenv` a `[cli]` rompe `ecoflow-cli` (`pyproject.toml:26`, `README.md:17,55`) con `ModuleNotFoundError`. (e) `--cov-fail-under=95` en `pyproject.toml:39` rompe `pytest -m integration` (`TESTING.md:83`) y ejecuciones parciales. **Todos concedidos en Ronda 2**. |
| 9 | Riesgo de agotamiento de disco por falta de rotación `logging:` en contenedores efímeros one-shot (`SEG-02`) | `seguridad` (`#7`) | `arquitectura` (`#10`), `qa` (`#13`) | `TESTING.md:70-83`, `CONTRIBUTING.md:26-51`: los servicios se ejecutan de forma efímera con `docker compose run --rm`, no como daemons persistentes. **Concedido por `seguridad` en `#15`**. |
| 10 | Comparar telemetría entre dos llamadas HTTP vivas separadas (`as_model=False` vs `as_model=True`) y exigir claves exclusivas de DELTA 2 en `test_integration.py` (`QA-01`) | `qa` (`#5`) | `arquitectura` (`#10`) | `tests/test_integration.py:30-44`: la telemetría de una estación física cambia segundo a segundo (generando flakiness entre dos requests) y `bms_bmsStatus.fullCap`/`vol` no existe en todas las familias EcoFlow. **Concedido por `qa` en `#13`**. |

---

### C. Discrepancias Abiertas para Revisión Humana

> **Nota de convergencia:** Las 3 discrepancias estructurales surgidas en Ronda 1/2 —(1) default de `allowed_hosts` en `EcoFlowClient.__init__` (`SEG-04`), (2) mantener `trust_env: bool = True` configurable tras migrar a `dotenv_values()` selectivo (`SEG-05`), y (3) emitir `WARNING` en lugar de `ValidationError` duro ante valores anómalos de firmware conservando validación estructural estricta (`SEG-09`)— **fueron resueltas por consenso unánime en Ronda 3 (`#17`, `#18`, `#19`)**.
>
> Únicamente permanecen **2 matices acotados de diseño/planificación** para decisión del mantenedor humano:

#### 1. `DISC-01` — Alcance de `--base-url` / `ECOFLOW_BASE_URL` en `src/ecoflow_reader/cli.py:17-39` (junto a `--region {global,eu,us}`)
Todos los agentes coinciden en adoptar `--region {global,eu,us}` (y `ECOFLOW_REGION`) como interfaz principal mapeada a los 3 endpoints HTTPS oficiales (`api.ecoflow.com`, `api-e.ecoflow.com`, `api-a.ecoflow.com`), y en que `dotenv_values()` **jamás** debe leer URLs personalizadas desde `.env`. La diferencia reside en si exponer un override de URL en producción:
- **Postura A (`@arquitectura` `#17` + `@qa` `#18`):** No exponer un flag `--base-url` libre en producción dentro de `cli.py` (reduciendo a cero la superficie SSRF en el CLI). Resolver las pruebas E2E `subprocess` de `QA-04` mediante inyección de cliente (`cli.run(client=...)`) o una variable de entorno exclusiva de pruebas restringida únicamente a loopback (`127.0.0.1`/`::1`) detrás de un guard explícito.
- **Postura B (`@seguridad` `#19`):** Mantener `--region {global,eu,us}` como interfaz principal segura por defecto, pero permitir además `--base-url` / `ECOFLOW_BASE_URL` para soportar gateways/proxies inversos corporativos y E2E `subprocess`, bajo dos guardas estrictas: (1) solo aceptable desde flag CLI o entorno del proceso (nunca cargado desde `.env` en `cli.py:25`), y (2) exigir `https://` salvo opt-in explícito restringido a loopback en pruebas.

#### 2. `DISC-02` — Ventana de entrega de `@typing.overload` (`client.py:49`) y flag opt-in `--redact` (`cli.py:42-45`)
- **Postura A (`@arquitectura` `#17` + `@qa` `#18`):** Incluir `@typing.overload` en `get_device_quota` (`src/ecoflow_reader/client.py:49`) ya en el parche no-breaking **`0.1.8`** (es un cambio estrictamente estático que repara de inmediato `README.md:71-95` bajo `mypy --strict`). Sobre `--raw`, `@arquitectura` considera suficiente documentar el riesgo operativo de compartir volcados JSON crudos.
- **Postura B (`@seguridad` `#19`):** Agrupar `@typing.overload` en **`0.2.0`** junto con el cambio de tipo de retorno (`None` → excepciones tipadas `EcoFlowError`) para evitar modificar dos veces las firmas públicas en releases consecutivos; y evaluar añadir un flag opt-in `--redact` en `cli.py:42-45` para usuarios que necesiten compartir salidas `--raw` en issues o logs sin exponer metadatos del dispositivo.
