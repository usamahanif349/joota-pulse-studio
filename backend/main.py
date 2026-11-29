from fastapi import FastAPI

app = FastAPI(title="Joota Pulse Studio API", version="0.1.0")

@app.get("/health")
def health():
    return {"status": "ok", "scope": "process", "version": "0.1.0"}
