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
