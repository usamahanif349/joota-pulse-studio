from fastapi.testclient import TestClient
from main import app
from core import current_user
from unittest.mock import patch
from media import valid_header

client=TestClient(app)

def test_private_endpoint():
    assert client.get("/api/products").status_code==401

def test_product_owner_filter():
    app.dependency_overrides[current_user]=lambda:"user-a"
    try:
        with patch("products.db",return_value=[]) as query:
            assert client.get("/api/products").status_code==200
            assert query.call_args.args[2]["user_id"]=="eq.user-a"
    finally:
        app.dependency_overrides.clear()

def test_media_headers():
    assert valid_header("image/jpeg",b"\xff\xd8\xff")
    assert not valid_header("image/jpeg",b"bad")
