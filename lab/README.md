# Laboratorio Pre-Publicación (`lab/`) — `ecoflow-reader`

Este laboratorio valida **todas las funciones públicas y de seguridad** de `ecoflow-reader` contra un dispositivo **EcoFlow real** antes de publicar una versión en PyPI.

> **Seguridad garantizada:** Todas las peticiones ejecutadas por este laboratorio son **100% de solo lectura (`GET`)**. No envía comandos de escritura ni modifica el estado de enchufes AC/DC ni configuraciones de carga del equipo. Los reportes generados en `lab/reports/` (ignorados por `.gitignore`) redactan automáticamente `ECOFLOW_API_KEY`, `ECOFLOW_API_SECRET` y el número de serie (`ECOFLOW_DEVICE_SN`). Además, `/lab` está excluido del `sdist` y `wheel` de PyPI.

---

## 1. Configuración de Credenciales

El laboratorio busca las credenciales en este orden (sin mutar `os.environ` y rechazando placeholders):
1. Ruta explícita vía `--env-file <ruta>`
2. Variables de entorno `ECOFLOW_API_KEY`, `ECOFLOW_API_SECRET`, `ECOFLOW_DEVICE_SN`, `ECOFLOW_REGION`
3. `lab/.env`
4. `.env` en la raíz del repositorio

Si prefieres mantener las credenciales dedicadas al laboratorio:

```bash
cp lab/env.example lab/.env
chmod 600 lab/.env
```

Edita `lab/.env` con tus credenciales del portal de desarrolladores de EcoFlow.

---

## 2. Comandos de Ejecución (Docker Efímero Non-Root — Rule Zero)

```bash
# 1. Ejecutar la batería completa contra tu EcoFlow real
./lab/run_lab.sh

# 2. Especificar región oficial (global | eu | us) o sondear las 3 regiones
./lab/run_lab.sh --region us
./lab/run_lab.sh --probe-regions

# 3. Ejecutar el laboratorio + la suite pytest -m integration
./lab/run_lab.sh --with-integration

# 4. Validación exacta pre-PyPI: construye el .whl, lo instala en un venv limpio y ejecuta el lab real
./lab/run_lab.sh --wheel-smoke

# 5. Ejecutar las pruebas unitarias offline del propio laboratorio (--network none)
./lab/run_lab.sh --self-test

# 6. Alternativa directa con docker compose (requiere .env en la raíz del repo)
docker compose --profile lab run --rm lab
```

### Opciones adicionales de `python -m lab.run_lab`

| Bandera | Propósito |
| :--- | :--- |
| `--env-file RUTA` | Carga un archivo `.env` específico. |
| `--region {global,eu,us}` | Selecciona el endpoint regional oficial de EcoFlow. |
| `--probe-regions` | Sondea `global`, `eu` y `us` (`GET /iot-open/sign/device/list`) para confirmar qué región acepta tus claves. |
| `--skip-negative` | Omite las 3 pruebas negativas en vivo (SN inexistente, firma inválida y corte anti-OOM). |
| `--skip-cli` | Omite las verificaciones de `ecoflow-cli`. |
| `--report-dir RUTA` | Cambia el directorio de salida de informes (por defecto `lab/reports`). |
| `--no-report` | Ejecuta sin escribir archivos en disco. |
| `--json` | Imprime el informe sanitizado completo en JSON por `stdout`. |

---

## 3. Matriz de Validaciones Cubiertas

| ID | Suite | Función / Capacidad Validada |
| :--- | :--- | :--- |
| `CORE-01` | Contrato | `__all__` (9 exports), `__version__`, marcador PEP 561 `py.typed` y `logging.NullHandler`. |
| `CORE-02` | Contrato | `REGION_BASE_URLS` (`global`, `eu`, `us`) y correspondencia exacta con `OFFICIAL_ECOFLOW_HOSTS`. |
| `CORE-03` | Seguridad | `EcoFlowClientConfig` y bloqueo de esquemas `http://`, hosts no autorizados y parámetros inválidos. |
| `CORE-04` | Seguridad | `EcoFlowClient`: `__repr__` redactado, `api_secret` solo lectura, validación de `path`/`sn`/`params`, `with` y `close()`. |
| `CORE-05` | Modelos | `DeviceQuota.from_ecoflow_json`, `CoercedInt`, `extra="forbid"`, `PowerOut.dc_usb_watts` y copia defensiva de `raw_data`. |
| `LIVE-00` | En vivo *(opt-in)* | Sondeo multi-región (`--probe-regions`) en `global`, `eu` y `us`. |
| `LIVE-01` | En vivo | `client.request("/iot-open/sign/device/list")` (firma HMAC-SHA256 sin query params + detección de modelo y estado online). |
| `LIVE-02` | En vivo | `client.request("/iot-open/sign/device/quota/all", {"sn": ..., "ignored_param": None})` (firma HMAC + filtrado de `None`). |
| `LIVE-03` | En vivo | `client.get_device_quota(sn, as_model=False)` (sobre JSON crudo `code == "0"` y `data` no vacío). |
| `LIVE-04` | En vivo | `client.get_device_quota(sn, as_model=True)` (`DeviceQuota`, invariantes físicos, `dc_usb_watts`, `model_dump` sin `raw_data`, captura de warnings). |
| `LIVE-05` | En vivo | Auditoría de cobertura de los **25 alias** de `models.py` contra el payload real del dispositivo (alias presentes, ausentes en `default=0` y claves extra por prefijo). |
| `LIVE-06` | En vivo | `EcoFlowClient.from_config(...)`, reutilización de `requests.Session` con política sin cookies (`0` cookies) y recreación tras `close()`. |
| `LIVE-07` | En vivo | Concurrencia thread-safe real (`ThreadPoolExecutor` con 3 lecturas simultáneas compartiendo un único cliente). |
| `LIVE-08` | Negativa | SN inexistente en vivo: retorno `None`, error lógico sanitizado y `0` fugas de credenciales en logs. |
| `LIVE-09` | Negativa | Firma HMAC con secreto efímero inválido: rechazo real por EcoFlow, retorno `None` y `0` fugas en logs. |
| `LIVE-10` | Negativa | Corte anti-OOM (`max_response_bytes=32`) contra respuesta real y `0` fugas en logs. |
| `CLI-01` | CLI | Entrypoint `ecoflow-cli`, `--version`, `--help` y preservación del root logger. |
| `CLI-02` | CLI vivo | `run_cli(["--env-file", ..., "--region", ...])` en modo formateado, `os.environ` intacto y `0` secretos en `stdout`. |
| `CLI-03` | CLI vivo | `run_cli(["--raw", "--env-file", ...])` con validación JSON real y `0` credenciales expuestas. |
| `CLI-04` | CLI | Retorno `exit=1` limpio ante archivo `.env` inexistente. |

---

## 4. Informes Generados

Tras cada ejecución (salvo `--no-report`), el laboratorio genera dos archivos sanitizados dentro de `lab/reports/`:
- `lab/reports/pre_release_report.md`: informe legible con tabla de checks, telemetría real resumida, cobertura de los 25 alias y veredicto **`GO` / `NO_GO`**.
- `lab/reports/pre_release_report.json`: evidencia estructurada para revisión o auditoría local.
