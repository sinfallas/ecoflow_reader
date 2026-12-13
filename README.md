# EcoFlow Reader

Librería en Python para interactuar con la API pública de EcoFlow. Permite consultar cuotas y telemetría de dispositivos vinculados a tu cuenta con autenticación HMAC-SHA256 endurecida, sesiones HTTP reutilizables y reintentos en capa de aplicación con re-firma criptográfica por intento.

A partir de la versión `0.2.0`, la librería incorpora estándares de seguridad y calidad **QA-11X**:
- **Modelos Estructurados:** Telemetría tipada con **Pydantic v2** (25 campos con alias, coerción controlada de decimales de firmware, advertencias estructuradas ante anomalías y copia defensiva de `raw_data`).
- **Transporte Endurecido:** `requests.Session` thread-safe con context manager, `allow_redirects=False`, validación `https://` + allowlist oficial EcoFlow extensible, límite anti-OOM (`<= 2 MB`), deadline anti-*slow-drip* y reintentos acotados con CSPRNG (`secrets`).
- **Código Auditado:** `ruff` (`E`, `F`, `I`, `S`, `B`, `UP`, `C90`, `PLR`), `mypy --strict` (sin `ignore_missing_imports`, con `@overload` PEP 561), `radon` Grado A (`CC <= 5`), `bandit` y `pip-audit`.
- **Cobertura Real:** Suite `pytest` sin sobre-mocking contra servidor HTTP local con cobertura de ramas y líneas `>= 95%`.
- **Compatibilidad Multi-Versión:** Matriz CI en GitHub Actions para Python 3.10, 3.11, 3.12, 3.13 y 3.14 más prueba de humo de instalación del `.whl`.

## Instalación

```bash
uv pip install ecoflow-reader
```

## Configuración

Copia la plantilla de entorno en la raíz de tu proyecto:

```bash
cp env.example .env
chmod 600 .env
```

Edita `.env` con tus credenciales obtenidas en el portal de desarrolladores de EcoFlow:

```ini
ECOFLOW_API_KEY="placeholder-ecoflow-access-key"
ECOFLOW_API_SECRET="placeholder-ecoflow-secret-key"
ECOFLOW_DEVICE_SN="placeholder-device-sn"
# Opcional: global | eu | us
# ECOFLOW_REGION="global"
```

> **Seguridad:** Mantén `.env` fuera de carpetas sincronizadas en la nube, con permisos `0600` y siempre excluido en `.gitignore`. **Nunca** mezcles tokens de publicación PyPI (`UV_PUBLISH_TOKEN`) dentro del `.env` de runtime; para publicar desde local utiliza una variable efímera de shell o un archivo dedicado `.env.publish` (`0600`, ignorado por `.gitignore`).

### Endpoints regionales oficiales

| Región (`--region` / `ECOFLOW_REGION`) | Endpoint HTTPS |
| :--- | :--- |
| `global` *(por defecto)* | `https://api.ecoflow.com` |
| `eu` | `https://api-e.ecoflow.com` |
| `us` | `https://api-a.ecoflow.com` |

## Uso

### 1. Desde la Terminal (`ecoflow-cli`)

```bash
# Resumen formateado de batería, entrada, salida AC y suma explícita DC/USB
ecoflow-cli

# Seleccionar región oficial (global, eu, us)
ecoflow-cli --region eu

# Volcar el payload JSON original sin parsear (útil para diagnóstico)
ecoflow-cli --raw

# Consultar versión y ayuda
ecoflow-cli --version
ecoflow-cli --help
```

> **Nota sobre `--raw`:** `--raw` imprime fielmente el sobre JSON devuelto por EcoFlow (`{"code": "0", "message": "...", "data": {...}}`). Revisa y redacta identificadores de red o números de serie antes de compartir volcados `--raw` en incidencias públicas. En caso de fallo de credenciales o API, `ecoflow-cli` escribe el diagnóstico a `stderr` y termina con código de salida `1`.

### 2. Como Librería en tu Código Python

El cliente soporta context manager (`with`) y `@overload` estricto para `mypy --strict`:

```python
import os
import sys
from dotenv import dotenv_values
from ecoflow_reader import EcoFlowClient, REGION_BASE_URLS

# 1. Leer solo variables ECOFLOW_* sin contaminar os.environ
env = dotenv_values(".env")
api_key = (os.getenv("ECOFLOW_API_KEY") or env.get("ECOFLOW_API_KEY") or "").strip()
api_secret = (os.getenv("ECOFLOW_API_SECRET") or env.get("ECOFLOW_API_SECRET") or "").strip()
device_sn = (os.getenv("ECOFLOW_DEVICE_SN") or env.get("ECOFLOW_DEVICE_SN") or "").strip()

if not all((api_key, api_secret, device_sn)):
    sys.exit("Faltan ECOFLOW_API_KEY, ECOFLOW_API_SECRET o ECOFLOW_DEVICE_SN.")

# 2. Inicializar el cliente con gestión segura de sesiones HTTP
with EcoFlowClient(
    api_key=api_key,
    api_secret=api_secret,
    base_url=REGION_BASE_URLS["global"],
) as client:
    # 3. Consultar la API (Mypy infiere DeviceQuota | None automáticamente)
    quota = client.get_device_quota(sn=device_sn)

    if quota is not None:
        print("=== BATERÍA ===")
        print(f"Nivel: {quota.battery.level}% ({quota.battery.remain_cap_mah} mAh)")
        print(f"Temperatura: {quota.battery.temp_c}°C")

        print("\n=== ENTRADA (CARGA) ===")
        print(f"Total: {quota.power_in.total_watts} W")
        if quota.power_in.ac_in_voltage > 0:
            print(f"Red Eléctrica: {quota.power_in.ac_in_voltage / 1000:.1f} V @ {quota.power_in.ac_in_freq} Hz")

        print("\n=== SALIDA (CONSUMO) ===")
        print(f"Total: {quota.power_out.total_watts} W")
        print(f"Enchufes AC Encendidos: {bool(quota.power_out.ac_enabled)}")
        print(f"Consumo AC: {quota.power_out.ac_watts} W | DC/USB: {quota.power_out.dc_usb_watts} W")

        # Serialización JSON estructurada (raw_data se excluye automáticamente)
        # print(quota.model_dump_json(indent=2))
    else:
        print("No se pudo obtener la información del equipo.", file=sys.stderr)
        sys.exit(1)
```

#### Acceso al JSON Original (`as_model=False`)

```python
with EcoFlowClient(api_key=api_key, api_secret=api_secret) as client:
    raw_envelope = client.get_device_quota(sn=device_sn, as_model=False)
```

## Laboratorio Pre-Publicación (`lab/`)

Antes de publicar una nueva versión en PyPI puedes validar todas las funciones de la librería (en modo 100% solo lectura) contra un EcoFlow real mediante el laboratorio incluido en [`lab/`](lab/README.md):

```bash
./lab/run_lab.sh                # Batería completa contra EcoFlow real en Docker non-root
./lab/run_lab.sh --wheel-smoke  # Valida el .whl construido contra el EcoFlow real
./lab/run_lab.sh --self-test    # Auto-pruebas offline del laboratorio
```

## Licencia y Autor

Desarrollado por Jesús Palencia (`sinfallas`).
Distribuido bajo la licencia `GPL-2.0-only`. Consulta el archivo [LICENSE](LICENSE) para más detalles.
