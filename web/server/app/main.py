import os
from pathlib import Path

from dotenv import load_dotenv

_SERVER_DIR = Path(__file__).resolve().parents[1]
load_dotenv(_SERVER_DIR / '.env')

# Resolve the engine (bundled fork copy vs. newer installed yt-dlp) before any
# router imports yt_dlp.
from app.engine import configure_engine, runtime_info  # noqa: E402

_ENGINE = configure_engine()

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from app.download import router as download_router  # noqa: E402
from app.files import router as files_router  # noqa: E402
from app.preview import router as preview_router  # noqa: E402
from app.terminal import router as terminal_router  # noqa: E402

app = FastAPI(title='yt-dlp Web API', version='0.2.0')

_default_origins = [
    'http://127.0.0.1:5173',
    'http://localhost:5173',
    'https://downloader.humza.website',
    'https://humza.website',
    'https://www.humza.website',
]
_extra = os.environ.get('YTDLP_CORS_ORIGINS', '').strip()
_cors_origins = [
    *[o.strip() for o in _extra.split(',') if o.strip()],
    *_default_origins,
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)


@app.middleware('http')
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
    return response

app.include_router(terminal_router, prefix='/api')
app.include_router(download_router, prefix='/api')
app.include_router(preview_router, prefix='/api')
app.include_router(files_router, prefix='/api')


@app.get('/api/health')
def api_health() -> dict:
    return {
        'ok': True,
        'version': app.version,
        'engine': _ENGINE,
        'ffmpeg': runtime_info()['ffmpeg'],
    }


@app.get('/api/runtime')
def api_runtime() -> dict:
    info = runtime_info()
    return {'ok': True, **info}


# ---------------------------------------------------------------------------
# Serve the built SPA when ``web/client/dist`` exists (single-process deploy).
# ---------------------------------------------------------------------------
_DIST = Path(__file__).resolve().parents[2] / 'client' / 'dist'

if (_DIST / 'assets').is_dir():
    app.mount('/assets', StaticFiles(directory=_DIST / 'assets'), name='assets')


@app.get('/{full_path:path}', include_in_schema=False)
def spa(full_path: str):
    if full_path.startswith('api/'):
        raise HTTPException(status_code=404, detail='Not found')
    if _DIST.is_dir():
        candidate = (_DIST / full_path).resolve()
        if candidate.is_file() and _DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_DIST / 'index.html')
    return {
        'ok': True,
        'message': 'API is running. Start the Vite dev server with `npm run dev:client`, '
        'or build the UI with `npm run build:web` to serve it from here.',
        'docs': '/docs',
    }
