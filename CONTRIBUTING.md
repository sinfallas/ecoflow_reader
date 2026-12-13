# Guía de Contribución y Desarrollo

Gracias por contribuir a `ecoflow_reader`. Este repositorio aplica el estándar **QA-11X** (tier `standard`): todas las validaciones se ejecutan en contenedores Docker efímeros sin privilegios (`Rule Zero`) y las publicaciones en PyPI se realizan **exclusivamente desde local** mediante perfiles explícitos de Docker Compose tras pasar las puertas de calidad.

## Entorno de Trabajo

- No ejecutes `pip`, `pytest`, `ruff` ni `mypy` directamente en tu host: utiliza `make qa-lint`, `make qa-unit`, `make qa-ci` o `docker compose run --rm test`.
- Las dependencias están bloqueadas en `uv.lock` (`uv sync --frozen`) y la imagen base del `Dockerfile` está fijada por digest `@sha256:...`.
- Para limpiar cachés locales y contenedores efímeros sin afectar imágenes Docker del host ni requerir `sudo`, ejecuta `./limpieza.sh` (o `make clean`).

## Calidad de Código y Pruebas

1. **Linting, Formato y SAST:** `ruff check`, `ruff format --check` (`src/` y `tests/`), `radon` Grado A (`CC <= 5`), `bandit` y `pip-audit`.
2. **Tipado Estricto:** `mypy --strict` sobre `src/` y `tests/` con `python_version = "3.10"` y `types-requests`.
3. **Pruebas Unitarias Reales:** `pytest -m "not integration"` contra servidor HTTP local con cobertura de ramas y líneas `>= 95%`.
4. **Matriz CI:** `.github/workflows/ci.yml` valida Python `3.10`, `3.11`, `3.12`, `3.13` y `3.14`, `shellcheck` sobre scripts y smoke test de instalación limpia del `.whl`.

### Comandos de Validación

```bash
# Paridad pre-commit (lint + tipos + SAST + pruebas unitarias >= 95%)
make qa-ci

# Pruebas unitarias en el contenedor endurecido del proyecto (network_mode: none)
docker compose run --rm test

# Pruebas de integración contra API real (requiere .env con permisos 0600)
docker compose --profile integration run --rm integration

# Certificación QA-11X antes de git commit local
make certify
make clean
```

## Publicación Local de Releases

Las publicaciones a PyPI se ejecutan **exclusivamente desde local** (no se usa GitHub Actions para publicar) en dos pasos desacoplados y protegidos por `profiles:` en `docker-compose.yml`:

1. **Valida el código y certifica:** actualiza la versión en `pyproject.toml`, `CHANGELOG.md` y `SECURITY.md`, y ejecuta `make qa-ci` + `make certify` (o `docker compose run --rm test`).
2. **Construye e inspecciona los artefactos offline (sin publicar):**
   ```bash
   docker compose --profile build run --rm build
   ```
3. **Publica a PyPI desde local** pasando `UV_PUBLISH_TOKEN` de forma efímera en la sesión (o desde un archivo dedicado `.env.publish` con permisos `0600`, ignorado por `.gitignore` y `.dockerignore`):
   ```bash
   # Opción A: variable efímera solo para este comando (recomendada)
   UV_PUBLISH_TOKEN="<tu_token_pypi>" docker compose --profile release run --rm publish

   # Opción B: archivo dedicado .env.publish (chmod 600 .env.publish)
   docker compose --env-file .env.publish --profile release run --rm publish
   ```
4. Crea el tag semántico anotado `vX.Y.Z` (ej. `git tag -a v0.1.8 -m "Release v0.1.8"`) y súbelo manualmente cuando corresponda.

> **Seguridad:** **Nunca** guardes `UV_PUBLISH_TOKEN` dentro del archivo `.env` de runtime ni en `env.example` (mantenlo separado del entorno de `ecoflow-cli` y de las pruebas de integración).

## Solución de Problemas

### Archivos de caché rastreados accidentalmente por Git
```bash
git rm -r --cached .ruff_cache/ .pytest_cache/
```
