import pytest
from fastapi.testclient import TestClient
from main import app
from core import current_user
from intelligence import allocation, BRANDS

@pytest.mark.parametrize("brand",list(BRANDS))
@pytest.mark.parametrize("budget",[0,1,123456,1000000])
def test_allocation_exact_total(brand,budget):
    rows=allocation(BRANDS[brand]["shares"],budget)
    assert len(rows)==5
    assert all(r["amount_pkr"]>=0 for r in rows)
    assert sum(r["amount_pkr"] for r in rows)==budget

def test_brief_requires_authentication():
    with TestClient(app) as client:
        assert client.get("/api/intelligence/brief?brand=Borjan").status_code==401

def test_research_provenance_and_missing_data():
    app.dependency_overrides[current_user]=lambda:"owner"
    try:
        with TestClient(app) as client:
            result=client.get("/api/intelligence/brief?brand=Borjan&budget=1000000").json()
            assert result["snapshot"] is True
            assert result["sentiment"]["reviews"]==147
            assert "simulated" in result["budget"]["method"]
            assert "not a new optimization" in result["budget"]["method"]
            assert result["audience"]["comments"]==6724
            missing=client.get("/api/intelligence/brief?brand=Stylo").json()
            assert missing["sentiment"] is None
            assert missing["budget"] is None
            assert missing["creative"] is None
            assert client.get("/api/intelligence/brief?brand=Unknown").status_code==404
            assert client.get("/api/intelligence/brief?brand=Borjan&budget=-1").status_code==422
    finally:
        app.dependency_overrides.pop(current_user,None)
