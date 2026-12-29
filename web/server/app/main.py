import base64
import binascii
import contextlib
import hmac
import os
from pathlib import Path

from dotenv import load_dotenv

_SERVER_DIR = Path(__file__).resolve().parents[1]
load_dotenv(_SERVER_DIR / '.env')

# Resolve the engine (bundled fork copy vs. newer installed yt-dlp) before any
# router imports yt_dlp.
from app.engine import configure_engine, runtime_info  # noqa: E402

_ENGINE = configure_engine()

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from starlette.routing import Route  # noqa: E402

from app.download import router as download_router  # noqa: E402
from app.files import router as files_router  # noqa: E402
from app.mcp_server import mcp_runtime  # noqa: E402
from app.preview import router as preview_router  # noqa: E402
from app.terminal import router as terminal_router  # noqa: E402


@contextlib.asynccontextmanager
async def _lifespan(_app: FastAPI):
    async with mcp_runtime.lifespan():
        yield


app = FastAPI(title='yt-dlp Web API', version='0.2.0', lifespan=_lifespan)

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


# ---------------------------------------------------------------------------
# Optional HTTP Basic auth.
#
# This server can delete files and run yt-dlp on the host, so exposing it on a
# public hostname without a gate is a bad idea. Set ``YTDLP_AUTH="user:pass"``
# (or YTDLP_AUTH_USER / YTDLP_AUTH_PASS) to require a login. ``/healthz`` stays
# open so uptime probes and Cloudflare health checks keep working.
# ---------------------------------------------------------------------------
def _resolve_auth() -> tuple[str, str] | None:
    raw = os.environ.get('YTDLP_AUTH', '').strip()
    if raw and ':' in raw:
        user, _, password = raw.partition(':')
        if user and password:
            return user, password
    user = os.environ.get('YTDLP_AUTH_USER', '').strip()
    password = os.environ.get('YTDLP_AUTH_PASS', '').strip()
    if user and password:
        return user, password
    return None


_AUTH = _resolve_auth()


@app.get('/healthz', include_in_schema=False)
def healthz() -> dict:
    return {'ok': True}


def _is_basic_auth_exempt(path: str) -> bool:
    if path == '/healthz':
        return True
    # MCP uses its own per-agent Bearer token authentication (rejects Basic).
    if path == '/api/mcp' or path == '/api/mcp/':
        return True
    # Signed file download links verify HMAC signature + expiry in the handler.
    if path.startswith('/api/files/signed/'):
        return True
    return False


@app.middleware('http')
async def require_auth(request: Request, call_next):
    if _AUTH is None or _is_basic_auth_exempt(request.url.path):
        return await call_next(request)

    expected_user, expected_password = _AUTH
    header = request.headers.get('authorization', '')
    if header[:6].lower() == 'basic ':
        try:
            decoded = base64.b64decode(header[6:].strip()).decode('utf-8')
        except (binascii.Error, UnicodeDecodeError):
            decoded = ''
        user, _, password = decoded.partition(':')
        if hmac.compare_digest(user, expected_user) and hmac.compare_digest(
            password, expected_password
        ):
            return await call_next(request)

    return Response(
        status_code=401,
        content='Authentication required.\n',
        headers={'WWW-Authenticate': 'Basic realm="yt-dlp studio", charset="UTF-8"'},
        media_type='text/plain',
    )

app.include_router(terminal_router, prefix='/api')
app.include_router(download_router, prefix='/api')
app.include_router(preview_router, prefix='/api')
app.include_router(files_router, prefix='/api')


class _McpAsgiApp:
    async def __call__(self, scope, receive, send):
        await mcp_runtime.handle_asgi(scope, receive, send)


# Register exact ASGI routes for /api/mcp (and /api/mcp/) without 307 redirect.
_mcp_asgi = _McpAsgiApp()
app.router.routes.append(
    Route('/api/mcp', endpoint=_mcp_asgi, methods=['GET', 'POST', 'DELETE', 'HEAD', 'OPTIONS'], include_in_schema=False)
)
app.router.routes.append(
    Route('/api/mcp/', endpoint=_mcp_asgi, methods=['GET', 'POST', 'DELETE', 'HEAD', 'OPTIONS'], include_in_schema=False)
)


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
