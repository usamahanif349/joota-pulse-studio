from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import shutil
import pytest
from PIL import Image
from fastapi import HTTPException
from fastapi.testclient import TestClient
from main import app
from core import current_user
import rendering

def test_render_access_default_denied(monkeypatch):
    monkeypatch.delenv("AI_ALLOWED_USERS",raising=False)
    monkeypatch.delenv("RENDER_ALLOWED_USERS",raising=False)
    assert not rendering.enabled("user")

def test_cross_product_image_rejected():
    p=uuid4()
    brief=rendering.RenderBrief(product_id=p,image_ids=[uuid4()],authorized=True)
    with patch("rendering.enabled",return_value=True),patch("rendering.owned",side_effect=[{"name":"Shoe"},{"product_id":str(uuid4()),"file_size":100}]):
        with pytest.raises(HTTPException) as exc:
            rendering.create_video(brief,"user")
        assert exc.value.status_code==422

def test_render_requires_permission():
    brief=rendering.RenderBrief(product_id=uuid4(),image_ids=[uuid4()])
    with patch("rendering.enabled",return_value=True),patch("rendering.owned") as owned:
        with pytest.raises(HTTPException) as exc:
            rendering.create_video(brief,"user")
        assert exc.value.status_code==422
        owned.assert_not_called()

def test_duplicate_image_rejected():
    i=uuid4()
    brief=rendering.RenderBrief(product_id=uuid4(),image_ids=[i,i],authorized=True)
    with patch("rendering.enabled",return_value=True):
        with pytest.raises(HTTPException) as exc:
            rendering.create_video(brief,"user")
        assert exc.value.status_code==422

@pytest.mark.parametrize("layout,size",[("landscape",(1280,720)),("portrait",(720,1280))])
def test_slide_size_and_mp4(tmp_path,layout,size):
    if not shutil.which("ffmpeg") or not Path(rendering.FONT).exists():
        pytest.skip("FFmpeg and fonts required")
    source=tmp_path/"source.png"
    Image.new("RGB",(480,320),"#cde2af").save(source)
    slide=tmp_path/"slide.png"
    rendering.make_slide(source,slide,"Demo shoe","Demo brand","Showcase",layout,"forest",0,1)
    with Image.open(slide) as img:
        assert img.size==size
    output=tmp_path/"video.mp4"
    rendering.render_slides([slide],output)
    assert output.stat().st_size>1000
    assert output.read_bytes()[4:8]==b"ftyp"

def test_render_requires_sign_in():
    with TestClient(app) as client:
        assert client.get("/api/render/capabilities").status_code==401
