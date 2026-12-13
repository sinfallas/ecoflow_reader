# Guía de Contribución y Desarrollo

Gracias por contribuir a `ecoflow_reader`. Este repositorio aplica el estándar **QA-11X** (tier `standard`): todas las validaciones se ejecutan en contenedores Docker efímeros sin privilegios (`Rule Zero`) y las publicaciones en PyPI se realizan mediante **PyPI Trusted Publishers (OIDC)** desde CI.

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

## Publicación de Releases

Las publicaciones a PyPI están automatizadas y protegidas mediante **PyPI Trusted Publishers (OIDC)** en `.github/workflows/release.yml` (sin tokens estáticos en disco):

1. Actualiza la versión en `pyproject.toml`, `CHANGELOG.md` y `SECURITY.md`, y verifica `make qa-ci` y `make certify`.
2. Opcionalmente inspecciona localmente el `sdist` y `.whl` sin publicar:
   ```bash
   docker compose --profile build run --rm build
   ```
3. Crea un tag semántico anotado `vX.Y.Z` (ej. `git tag -a v0.1.8 -m "Release v0.1.8"`) y súbelo al repositorio para disparar el workflow de verificación, smoke test y publicación OIDC.

> **Seguridad:** **Nunca** guardes `UV_PUBLISH_TOKEN` en el archivo `.env` de desarrollo ni en `env.example`.

## Solución de Problemas

### Archivos de caché rastreados accidentalmente por Git
```bash
git rm -r --cached .ruff_cache/ .pytest_cache/
```
