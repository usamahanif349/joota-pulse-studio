from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
import shutil
import subprocess
import json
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

@pytest.mark.parametrize("layout,size,motion,seconds",[("landscape",(1280,720),"zoom",3),("portrait",(720,1280),"drift",4),("landscape",(1280,720),"still",5)])
def test_slide_size_and_mp4(tmp_path,layout,size,motion,seconds):
    if not shutil.which("ffmpeg") or not Path(rendering.FONT).exists():
        pytest.skip("FFmpeg and fonts required")
    source=tmp_path/"source.png"
    Image.new("RGB",(480,320),"#cde2af").save(source)
    slide=tmp_path/"slide.png"
    rendering.make_slide(source,slide,"Demo shoe","Demo brand","Showcase",layout,"forest",0,1)
    with Image.open(slide) as img:
        assert img.size==size
    output=tmp_path/"video.mp4"
    rendering.render_slides([slide],output,layout,motion,seconds)
    assert output.stat().st_size>1000
    assert output.read_bytes()[4:8]==b"ftyp"
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(output)]))
    stream=probe["streams"][0]
    assert (stream["width"],stream["height"])==size
    assert abs(float(probe["format"]["duration"])-seconds)<0.1
    assert stream["codec_name"]=="h264"

def test_render_requires_sign_in():
    with TestClient(app) as client:
        assert client.get("/api/render/capabilities").status_code==401

def test_normalized_product_scale():
    a=Image.new("RGBA",(100,50),(255,0,0,255))
    b=Image.new("RGBA",(400,200),(255,0,0,255))
    # The smaller source is upscaled only within the quality safeguard.
    assert rendering.normalized_product(a,650,592).size==(300,150)
    assert rendering.normalized_product(b,650,592).size==(533,266)
    c=Image.new("RGBA",(500,500))
    c.paste((255,0,0,255),(50,100,450,300))
    assert rendering.normalized_product(c,650,592).size==(533,266)

@pytest.mark.parametrize("layout,motion,size",[("landscape","zoom",(1280,720)),("portrait","still",(720,1280))])
def test_cinematic_scene_and_motion(tmp_path,layout,motion,size):
    if not shutil.which("ffmpeg") or not Path(rendering.FONT).exists():
        pytest.skip("FFmpeg and fonts required")
    source=tmp_path/"cutout.png"
    image=Image.new("RGBA",(500,300))
    image.paste((200,30,40,255),(40,80,460,230))
    image.save(source)
    slides=[]
    layers=[]
    for i in range(2):
        slide=tmp_path/f"scene-{i}.png"
        words=tmp_path/f"words-{i}.png"
        rendering.make_cinematic_scene(source,slide,words,"Sample product","Demo brand","Everyday style","Explore collection",layout,"studio",i,2)
        with Image.open(slide) as pic,Image.open(words) as text:
            assert pic.size==size and text.size==size
            assert text.mode=="RGBA" and text.getchannel("A").getbbox()
        slides.append(slide)
        layers.append(words)
    assert rendering.scene_region("landscape",0,"cinematic")!=rendering.scene_region("landscape",1,"cinematic")
    output=tmp_path/"cinematic.mp4"
    rendering.render_slides(slides,output,layout,motion,3,"cinematic",layers)
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(output)]))
    assert (probe["streams"][0]["width"],probe["streams"][0]["height"])==size
    assert abs(float(probe["format"]["duration"])-6)<0.1
