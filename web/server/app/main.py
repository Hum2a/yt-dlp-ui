import base64
import binascii
import contextlib
import hashlib
import hmac
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

_SERVER_DIR = Path(__file__).resolve().parents[1]
load_dotenv(_SERVER_DIR / '.env')

# Resolve the engine (bundled fork copy vs. newer installed yt-dlp) before any
# router imports yt_dlp.
from app.engine import configure_engine, runtime_info  # noqa: E402

_ENGINE = configure_engine()

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from starlette.routing import Route  # noqa: E402

from app.download import router as download_router  # noqa: E402
from app.files import router as files_router  # noqa: E402
from app.mcp_server import mcp_runtime  # noqa: E402
from app.mcp_tokens import router as mcp_tokens_router  # noqa: E402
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
# Optional session-cookie + HTTP Basic auth.
#
# This server can delete files and run yt-dlp on the host, so exposing it on a
# public hostname without a gate is a bad idea. Set ``YTDLP_AUTH="user:pass"``
# (or YTDLP_AUTH_USER / YTDLP_AUTH_PASS) to require a login. Browsers get a
# sleek sign-in page backed by an HttpOnly HMAC-signed session cookie; API
# clients may still send ``Authorization: Basic ...``. ``/healthz`` stays open
# so uptime probes and Cloudflare health checks keep working.
# ---------------------------------------------------------------------------
_SESSION_COOKIE = 'ytdlp_session'
_SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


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


def _session_secret(auth: tuple[str, str]) -> bytes:
    configured = os.environ.get('YTDLP_SESSION_SECRET', '').strip()
    if configured:
        return configured.encode('utf-8')
    # Derive from credentials so sessions survive restarts and auto-invalidate
    # whenever credentials change.
    return hashlib.sha256(f'ytdlp-ui-session:{auth[0]}:{auth[1]}'.encode('utf-8')).digest()


def _make_session_token(auth: tuple[str, str], *, now: int | None = None) -> str:
    exp = (int(time.time()) if now is None else now) + _SESSION_TTL_SECONDS
    payload = str(exp)
    sig = hmac.new(_session_secret(auth), payload.encode('utf-8'), hashlib.sha256).hexdigest()
    return f'{payload}.{sig}'


def _verify_session_token(token: str | None, auth: tuple[str, str] | None) -> bool:
    if not token or auth is None or '.' not in token:
        return False
    payload, _, sig = token.partition('.')
    if not payload.isdigit() or not sig:
        return False
    if int(payload) < int(time.time()):
        return False
    expected = hmac.new(_session_secret(auth), payload.encode('utf-8'), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def _check_basic_header(header: str, auth: tuple[str, str]) -> bool:
    if header[:6].lower() != 'basic ':
        return False
    try:
        decoded = base64.b64decode(header[6:].strip()).decode('utf-8')
    except (binascii.Error, UnicodeDecodeError):
        return False
    user, _, password = decoded.partition(':')
    return hmac.compare_digest(user, auth[0]) and hmac.compare_digest(password, auth[1])


def _is_request_authenticated(request: Request, auth: tuple[str, str] | None) -> bool:
    if auth is None:
        return True
    if _verify_session_token(request.cookies.get(_SESSION_COOKIE), auth):
        return True
    return _check_basic_header(request.headers.get('authorization', ''), auth)


def _is_https(request: Request) -> bool:
    proto = request.headers.get('x-forwarded-proto', '').split(',')[0].strip().lower()
    return proto == 'https' or request.url.scheme == 'https'


@app.get('/healthz', include_in_schema=False)
def healthz() -> dict:
    return {'ok': True}


class LoginBody(BaseModel):
    username: str
    password: str


@app.get('/api/auth/status')
def api_auth_status(request: Request) -> dict:
    enabled = _AUTH is not None
    authenticated = _is_request_authenticated(request, _AUTH)
    return {
        'ok': True,
        'auth_enabled': enabled,
        'authenticated': authenticated,
        'user': _AUTH[0] if (enabled and authenticated and _AUTH) else None,
    }


@app.post('/api/auth/login')
def api_auth_login(body: LoginBody, request: Request, response: Response) -> dict:
    if _AUTH is None:
        return {'ok': True, 'user': None}
    expected_user, expected_password = _AUTH
    user_ok = hmac.compare_digest(body.username.strip(), expected_user)
    pass_ok = hmac.compare_digest(body.password, expected_password)
    if not (user_ok and pass_ok):
        raise HTTPException(status_code=401, detail='Invalid username or password.')

    token = _make_session_token(_AUTH)
    response.set_cookie(
        key=_SESSION_COOKIE,
        value=token,
        max_age=_SESSION_TTL_SECONDS,
        httponly=True,
        samesite='lax',
        secure=_is_https(request),
        path='/',
    )
    return {'ok': True, 'user': expected_user}


@app.post('/api/auth/logout')
def api_auth_logout(response: Response) -> dict:
    response.delete_cookie(key=_SESSION_COOKIE, path='/', samesite='lax')
    return {'ok': True}


def _is_auth_exempt(path: str) -> bool:
    if path in ('/healthz', '/login', '/favicon.svg', '/robots.txt'):
        return True
    if path.startswith('/assets/'):
        return True
    # Auth endpoints must stay reachable so users can sign in or check status.
    if path in ('/api/auth/status', '/api/auth/login', '/api/auth/logout'):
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
    path = request.url.path
    if _AUTH is None or _is_auth_exempt(path):
        return await call_next(request)

    if _is_request_authenticated(request, _AUTH):
        return await call_next(request)

    # API routes return JSON 401 without WWW-Authenticate so browsers do NOT
    # pop up the native Basic Auth alert dialog.
    if path.startswith('/api/'):
        return JSONResponse(status_code=401, content={'detail': 'Authentication required.'})

    # Non-API browser routes fall through to the SPA so the React sign-in page
    # can render seamlessly (even for deep links like /jobs or /library).
    return await call_next(request)

app.include_router(terminal_router, prefix='/api')
app.include_router(download_router, prefix='/api')
app.include_router(preview_router, prefix='/api')
app.include_router(files_router, prefix='/api')
app.include_router(mcp_tokens_router, prefix='/api')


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
