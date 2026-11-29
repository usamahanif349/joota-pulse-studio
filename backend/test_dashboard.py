from fastapi.testclient import TestClient
from main import app
from unittest.mock import patch

client=TestClient(app)

def test_dashboard():
    r=client.get("/")
    assert r.status_code==200
    assert "Joota Pulse" in r.text
    assert "Content-Security-Policy" in r.headers
    assert client.get("/assets/studio.js").status_code==200
    assert client.get("/assets/studio.css").status_code==200

def test_login_validation():
    assert client.post("/api/auth/login",json={"email":"x","password":"1"}).status_code==422

def test_login_returns_no_refresh_token():
    with patch("auth.settings",return_value={"SUPABASE_URL":"https://example.com","SUPABASE_PUBLISHABLE_KEY":"public"}),patch("auth.httpx.post") as post:
        post.return_value.status_code=200
        post.return_value.json.return_value={"access_token":"test","refresh_token":"private","user":{"email":"test@example.com"}}
        r=client.post("/api/auth/login",headers={"Origin":"http://localhost:8000"},json={"email":"test@example.com","password":"testpassword"})
        assert r.status_code==200
        assert "refresh_token" not in r.json()
        assert "HttpOnly" in r.headers["set-cookie"]
        assert "SameSite=strict" in r.headers["set-cookie"]

def test_dashboard_pipeline_controls():
    html=client.get("/").text
    for control in ("next-title","next-time","pipeline","pipeline-summary","schedule-filter","media-search","video-reset"):
        assert f'id="{control}"' in html
    js=client.get("/assets/studio.js").text
    assert "renderPipeline(schedules)" in js
    assert "filter.onchange=showQueue" in js
