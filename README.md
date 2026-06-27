# LocalScribe — Backend API

API FastAPI + faster-whisper. **No guarda audios ni historial.** El archivo se procesa en memoria/temp y se borra al terminar.

## Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| POST | `/api/transcriptions` | Subir audio (multipart) e iniciar transcripción |
| GET | `/api/transcriptions/{id}` | Estado y resultado (solo en memoria) |
| GET | `/api/transcriptions/{id}/download.txt` | Descargar .txt |
| GET | `/api/transcriptions/{id}/download.srt` | Descargar .srt |
| WS | `/ws/transcriptions/{id}` | Progreso en tiempo real |
| GET | `/api/health` | Health check |

## Local

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Docker

```bash
docker compose up --build
```

Imagen publicada en GitHub Packages (GHCR) al hacer push a `main` (ver `.github/workflows/docker-publish.yml`).

---

## Dónde desplegar el backend (gratis o casi)

Whisper necesita **~2 GB RAM** mínimo con modelo `small`. Opciones realistas:

| Plataforma | Gratis | RAM | Notas |
|------------|--------|-----|-------|
| **[Hugging Face Spaces](https://huggingface.co/spaces)** | Sí | 2–16 GB CPU | **Mejor opción gratis para ML.** Sube el Docker. |
| **[Fly.io](https://fly.io)** | Créditos limitados | Configurable | `fly launch` + Dockerfile. ~512MB gratis no alcanza; usa VM de 2GB+. |
| **[Render](https://render.com)** | No para Whisper | 512 MB free | Free tier **no sirve** para Whisper. Plan de pago ~$7/mes. |
| **[Railway](https://railway.app)** | Trial | Variable | Fácil con Docker; luego de pago. |
| **[Oracle Cloud Free](https://www.oracle.com/cloud/free/)** | Sí (Always Free) | 24 GB ARM | VM gratis, tú corres `docker compose`. Más setup, 100% gratis. |

### Recomendación

1. **Demo pública rápida:** Hugging Face Spaces (Docker Space).
2. **Producción estable barata:** Fly.io o Render con 2 GB RAM.
3. **100% gratis sin límites de tiempo:** Oracle Cloud VM + `docker compose`.

### Variables en producción

```env
WHISPER_MODEL=small
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=int8
CORS_ORIGINS_RAW=https://tu-frontend.vercel.app
HOST=0.0.0.0
PORT=8000
```

`CORS_ORIGINS_RAW=*` permite cualquier frontend (útil para pruebas).

---

## Conectar con el frontend

En el repo del **frontend**, configura:

```env
VITE_API_URL=https://tu-backend.fly.dev
VITE_WS_URL=https://tu-backend.fly.dev
```

---

## Subir a GitHub (repo separado)

```bash
cd backend
git init
git add .
git commit -m "feat: API de transcripción sin almacenamiento persistente

- Subida directa multipart, sin chunks ni historial en disco
- Jobs en memoria con TTL; audio temporal borrado tras transcribir
- Docker + GitHub Actions para GHCR
- CORS configurable para frontend en la nube"

git branch -M main
git remote add origin https://github.com/TU_USUARIO/localscribe-backend.git
git push -u origin main
```

Reemplaza `TU_USUARIO/localscribe-backend` por tu repo real.
