from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from main import app

ORIGIN="https://studio.example"
CONFIG={"SUPABASE_URL":"https://example.supabase.co","SUPABASE_PUBLISHABLE_KEY":"public"}

def test_cross_origin_refresh_and_logout_rejected(monkeypatch):
    monkeypatch.setenv("GOOGLE_REDIRECT_URI",ORIGIN+"/auth/youtube/callback")
    with TestClient(app,base_url=ORIGIN) as client, patch("auth.httpx.post") as post:
        for path in ("refresh","logout"):
            assert client.post("/api/auth/"+path,headers={"Origin":"https://other.example"}).status_code==403
        post.assert_not_called()

def test_refresh_rotates_cookie_without_exposing_token(monkeypatch):
    monkeypatch.setenv("GOOGLE_REDIRECT_URI",ORIGIN+"/auth/youtube/callback")
    response=MagicMock(status_code=200)
    response.json.return_value={"access_token":"access","refresh_token":"rotated","expires_in":3600}
    with TestClient(app,base_url=ORIGIN) as client, patch("auth.settings",return_value=CONFIG),patch("auth.httpx.post",return_value=response) as post:
        client.cookies.set("jp_refresh","previous")
        result=client.post("/api/auth/refresh",headers={"Origin":ORIGIN})
        assert result.status_code==200
        assert result.json()["access_token"]=="access"
        assert "refresh_token" not in result.json()
        assert "jp_refresh=rotated" in result.headers["set-cookie"]
        assert "Secure" in result.headers["set-cookie"]
        assert post.call_args.kwargs["json"]=={"refresh_token":"previous"}

def test_missing_refresh_cookie(monkeypatch):
    monkeypatch.setenv("GOOGLE_REDIRECT_URI",ORIGIN+"/auth/youtube/callback")
    with TestClient(app,base_url=ORIGIN) as client:
        assert client.post("/api/auth/refresh",headers={"Origin":ORIGIN}).status_code==401

def test_logout_revokes_local_session(monkeypatch):
    monkeypatch.setenv("GOOGLE_REDIRECT_URI",ORIGIN+"/auth/youtube/callback")
    token=MagicMock(status_code=200)
    token.json.return_value={"access_token":"new"}
    revoked=MagicMock(is_success=True)
    with TestClient(app,base_url=ORIGIN) as client, patch("auth.settings",return_value=CONFIG),patch("auth.httpx.post",side_effect=[token,revoked]) as post:
        client.cookies.set("jp_refresh","previous")
        result=client.post("/api/auth/logout",headers={"Origin":ORIGIN})
        assert result.json()=={"signed_out":True,"remote_revoked":True}
        assert "Max-Age=0" in result.headers["set-cookie"]
        assert post.call_args.kwargs["params"]=={"scope":"local"}
        assert post.call_args.kwargs["headers"]["Authorization"]=="Bearer new"
