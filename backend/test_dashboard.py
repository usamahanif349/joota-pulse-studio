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

def test_dashboard_versioned_assets_and_page_registry():
    import re
    from hashlib import sha256
    from html.parser import HTMLParser
    html=client.get("/")
    assert html.headers["cache-control"]=="no-store"
    for asset in ("studio.js","studio.css"):
        url=re.search(r'/assets/'+re.escape(asset)+r'\?v=[0-9a-f]{16}',html.text).group()
        resource=client.get(url)
        assert resource.status_code==200
        assert url.endswith(sha256(resource.content).hexdigest()[:16])
    class Pages(HTMLParser):
        def __init__(self):
            super().__init__()
            self.pages=set()
            self.nav=set()
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if tag=="section" and "page" in a.get("class","").split():
                self.pages.add(a["id"])
            if "data-page" in a:
                self.nav.add(a["data-page"])
    parser=Pages()
    parser.feed(html.text)
    js=client.get("/assets/studio.js").text
    registry=re.search(r'const pages=\{([^\n]+)\};',js).group(1)
    assert parser.pages==parser.nav==set(re.findall(r'(?:^|,)\s*([a-z]+):\[',registry))
    assert "intelligence" in parser.pages
