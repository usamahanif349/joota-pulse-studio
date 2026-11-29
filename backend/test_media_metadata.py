from unittest.mock import patch
from uuid import uuid4
from fastapi.testclient import TestClient
from fastapi import HTTPException
from main import app
from core import current_user

def test_media_edit_requires_authentication():
    with TestClient(app) as client:
        assert client.patch(f"/api/media/images/{uuid4()}",json={"angle":"Side"}).status_code==401

def test_image_metadata_owner_scope():
    item=uuid4()
    app.dependency_overrides[current_user]=lambda:"owner"
    try:
        with TestClient(app) as client,patch("media.owned") as owned,patch("media.db",return_value=[{"angle":"Side"}]) as db:
            result=client.patch(f"/api/media/images/{item}",json={"angle":" Side "})
            assert result.status_code==200
            owned.assert_called_once_with("product_images","owner",item)
            db.assert_called_once_with("PATCH","product_images",{"id":"eq."+str(item),"user_id":"eq.owner"},{"angle":"Side"})
    finally:
        app.dependency_overrides.pop(current_user,None)

def test_foreign_video_cannot_be_edited():
    app.dependency_overrides[current_user]=lambda:"owner"
    try:
        with TestClient(app) as client,patch("media.owned",side_effect=HTTPException(404,"Record not found")),patch("media.db") as db:
            result=client.patch(f"/api/media/videos/{uuid4()}",json={"title":"Edited"})
            assert result.status_code==404
            db.assert_not_called()
    finally:
        app.dependency_overrides.pop(current_user,None)

def test_video_metadata_normalizes_tags():
    item=uuid4()
    app.dependency_overrides[current_user]=lambda:"owner"
    try:
        with TestClient(app) as client,patch("media.owned"),patch("media.db",return_value=[{"title":"New title"}]) as db:
            result=client.patch(f"/api/media/videos/{item}",json={"title":" New title ","tags":["shoe"," shoe ","","sale"]})
            assert result.status_code==200
            assert db.call_args.args[3]["tags"]==["shoe","sale"]
            assert db.call_args.args[3]["title"]=="New title"
    finally:
        app.dependency_overrides.pop(current_user,None)

def test_invalid_metadata_cannot_be_persisted():
    app.dependency_overrides[current_user]=lambda:"owner"
    try:
        with TestClient(app) as client,patch("media.owned"),patch("media.db") as db:
            for data in ({"title":" "},{"title":"<bad>"},{"title":"Good","tags":["x"*501]}):
                assert client.patch(f"/api/media/videos/{uuid4()}",json=data).status_code==422
            db.assert_not_called()
    finally:
        app.dependency_overrides.pop(current_user,None)
