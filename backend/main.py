"""SmartDoc application entry point: API + the two web UIs (kiosk and portal)."""
import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIR
from .db import connect, init_db
from .routers import account, assistant, auth, portal, reset
from .services import retention

# Kiosk routers and UI live in a sibling folder so the kiosk can be maintained
# separately. Add it to the path before importing those routers.
KIOSK_ROOT = Path(__file__).resolve().parent.parent.parent / "smartdoc-kiosk"
if str(KIOSK_ROOT) not in sys.path:
    sys.path.insert(0, str(KIOSK_ROOT))
from smartdoc_kiosk.backend.routers import kiosk, kiosk_auth

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def _purge_job() -> None:
    with connect() as conn:
        retention.purge_old_images(conn, retention.get_days(conn))


async def _retention_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(_purge_job)
        except Exception as err:  # keep the loop alive; the next run retries
            print("retention job failed:", err)
        await asyncio.sleep(24 * 3600)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    task = asyncio.create_task(_retention_loop())
    yield
    task.cancel()


app = FastAPI(title="SmartDoc", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def protect(request: Request, call_next):
    # CSRF: state-changing API calls must carry a header that cross-site forms cannot send.
    if request.url.path.startswith("/api") and request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("x-smartdoc") != "1":
            return JSONResponse({"detail": "Request blocked."}, status_code=403)
    response = await call_next(request)
    response.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                             "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin"})
    if request.url.path.startswith("/api") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


for module in (auth, reset, kiosk_auth, account, kiosk, portal, assistant):
    app.include_router(module.router)


@app.get("/healthz", include_in_schema=False)
def health():
    return {"ok": True}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/portal/login.html")


app.mount("/shared", StaticFiles(directory=FRONTEND_DIR / "shared"), name="shared")
app.mount("/kiosk", StaticFiles(directory=KIOSK_ROOT / "frontend" / "kiosk", html=True), name="kiosk")
app.mount("/portal", StaticFiles(directory=FRONTEND_DIR / "portal", html=True), name="portal")
