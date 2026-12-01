from fastapi import FastAPI

app = FastAPI(title="Joota Pulse Studio API", version="0.1.0")

@app.get("/health")
def health():
    return {"status": "ok", "scope": "process", "version": "0.1.0"}

from products import router as products_router
from media import router as media_router
app.include_router(products_router)
app.include_router(media_router)

from youtube import router as youtube_router
from schedules import router as schedules_router
app.include_router(youtube_router)
app.include_router(schedules_router)

from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from hashlib import sha256
from auth import router as auth_router

app.include_router(auth_router)
from content import router as content_router
app.include_router(content_router)
from rendering import router as render_router
app.include_router(render_router)
from intelligence import router as intelligence_router
app.include_router(intelligence_router)
STATIC = Path(__file__).resolve().parent / "static"
app.mount("/assets",StaticFiles(directory=STATIC),name="assets")

# Each deployment uses content-versioned asset URLs to prevent stale browser JS.
DASHBOARD_HTML = (STATIC/"index.html").read_text(encoding="utf-8")
for asset in ("studio.js","studio.css"):
    version=sha256((STATIC/asset).read_bytes()).hexdigest()[:16]
    DASHBOARD_HTML=DASHBOARD_HTML.replace(f"/assets/{asset}\"",f"/assets/{asset}?v={version}\"")

@app.get("/",include_in_schema=False)
def dashboard():
    return HTMLResponse(DASHBOARD_HTML,headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https:; media-src 'self' https:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
