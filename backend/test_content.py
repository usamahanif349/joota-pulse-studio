from unittest.mock import patch, MagicMock
from uuid import uuid4
import json
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from main import app
from core import current_user
import content

PRODUCT={"name":"Classic sneaker","brand":"Sample Brand","category":"Sneakers","description":"Canvas upper","price":None,"currency":"PKR"}

@pytest.mark.parametrize("language",["English","Roman Urdu","Urdu"])
def test_local_template_languages(language):
    brief=content.Brief(product_id=uuid4(),language=language)
    draft=content.template(PRODUCT,brief)
    assert "Classic sneaker" in draft.title
    assert "Sample Brand" in draft.description
    assert "footwear" in draft.tags

def test_ai_disabled_without_allowlist(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","fake")
    monkeypatch.setenv("GEMINI_MODEL","gemini-test")
    monkeypatch.delenv("AI_ALLOWED_USERS",raising=False)
    assert not content.ai_enabled("user")

def test_foreign_product_cannot_generate_draft():
    app.dependency_overrides[current_user]=lambda:"user"
    try:
        with TestClient(app) as client,patch("content.owned",side_effect=HTTPException(404,"Record not found")):
            assert client.post("/api/content/draft",json={"product_id":str(uuid4())}).status_code==404
    finally:
        app.dependency_overrides.pop(current_user,None)

def test_ai_requires_consent():
    brief=content.Brief(product_id=uuid4(),mode="ai")
    with patch("content.ai_enabled",return_value=True),patch("content.httpx.post") as post:
        with pytest.raises(HTTPException) as exc:
            content.generate_ai(PRODUCT,brief,"user")
        assert exc.value.status_code==422
        post.assert_not_called()

def test_ai_structured_result(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","fake")
    monkeypatch.setenv("GEMINI_MODEL","gemini-test")
    monkeypatch.setenv("AI_ALLOWED_USERS","user")
    brief=content.Brief(product_id=uuid4(),mode="ai",consent=True)
    response=MagicMock(status_code=200)
    response.json.return_value={"candidates":[{"content":{"parts":[{"text":json.dumps({"title":"Sneaker showcase","description":"Product view","tags":["sneakers"],"script":"Show product"})}]}}]}
    with patch("content.limit_ai"),patch("content.httpx.post",return_value=response) as post:
        result=content.generate_ai(PRODUCT,brief,"user")
        assert result.title=="Sneaker showcase"
        assert post.call_args.kwargs["headers"]["x-goog-api-key"]=="fake"
        assert "responseSchema" in post.call_args.kwargs["json"]["generationConfig"]
