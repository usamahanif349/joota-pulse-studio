from typing import Annotated
from uuid import UUID, uuid4
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, Field
from core import current_user, db, owned, storage, settings

router=APIRouter(prefix="/api")
User=Annotated[str,Depends(current_user)]
IMAGE_TYPES={"image/jpeg":".jpg","image/png":".png","image/webp":".webp"}
VIDEO_TYPES={"video/mp4":".mp4","video/webm":".webm","video/quicktime":".mov"}

def valid_header(mime, head):
    if mime=="image/jpeg": return head.startswith(b"\xff\xd8\xff")
    if mime=="image/png": return head.startswith(b"\x89PNG\r\n\x1a\n")
    if mime=="image/webp": return head[:4]==b"RIFF" and head[8:12]==b"WEBP"
    if mime in {"video/mp4","video/quicktime"}: return head[4:8]==b"ftyp"
    if mime=="video/webm": return head.startswith(b"\x1a\x45\xdf\xa3")
    return False

def upload(file, user, product, kind):
    types=IMAGE_TYPES if kind=="images" else VIDEO_TYPES
    limit=10*1024**2 if kind=="images" else 100*1024**2
    mime=file.content_type
    if mime not in types or not valid_header(mime,file.file.read(32)):
        raise HTTPException(415,"Unsupported media")
    file.file.seek(0,2)
    size=file.file.tell()
    file.file.seek(0)
    if not 0<size<=limit:
        raise HTTPException(413,"File exceeds allowed size")
    key=f"{user}/{product}/{kind}/{uuid4()}{types[mime]}"
    try:
        storage().upload_fileobj(file.file,settings()["R2_BUCKET"],key,ExtraArgs={"ContentType":mime})
    except (BotoCoreError,ClientError):
        raise HTTPException(502,"Storage upload failed")
    return {"user_id":user,"product_id":str(product),"object_key":key,"file_name":Path(file.filename or "media").name[:255],"file_size":size}

def persist(table,data):
    try:
        return db("POST",table,data=data)[0]
    except Exception:
        try:
            storage().delete_object(Bucket=settings()["R2_BUCKET"],Key=data["object_key"])
        except (BotoCoreError,ClientError):
            pass
        raise

@router.post("/products/{product_id}/images",status_code=201)
def image_upload(product_id:UUID,user:User,file:UploadFile=File(...),angle:str=Form("")):
    owned("products",user,product_id)
    data=upload(file,user,product_id,"images")
    return persist("product_images",{**data,"angle":angle[:100],"mime_type":file.content_type})

@router.post("/products/{product_id}/videos",status_code=201)
def video_upload(product_id:UUID,user:User,file:UploadFile=File(...),title:str=Form(...),description:str=Form("")):
    owned("products",user,product_id)
    if not title.strip() or len(title)>100 or len(description)>5000:
        raise HTTPException(422,"Invalid title or description")
    data=upload(file,user,product_id,"videos")
    return persist("videos",{**data,"title":title,"description":description})

@router.get("/products/{product_id}/images")
def images(product_id:UUID,user:User):
    owned("products",user,product_id)
    return db("GET","product_images",{"user_id":"eq."+user,"product_id":"eq."+str(product_id)})

@router.get("/videos")
def videos(user:User):
    return db("GET","videos",{"user_id":"eq."+user,"order":"created_at.desc"})

@router.get("/media/{kind}/{item_id}/preview")
def preview(kind:str,item_id:UUID,user:User):
    table={"images":"product_images","videos":"videos"}.get(kind)
    if not table: raise HTTPException(404,"Media not found")
    row=owned(table,user,item_id)
    return {"url":storage().generate_presigned_url("get_object",Params={"Bucket":settings()["R2_BUCKET"],"Key":row["object_key"]},ExpiresIn=300)}

class ImageMetadata(BaseModel):
    angle:str=Field(default="",max_length=100)

class VideoMetadata(BaseModel):
    title:str=Field(min_length=1,max_length=100)
    description:str=Field(default="",max_length=5000)
    tags:list[str]=Field(default_factory=list,max_length=30)

@router.patch("/media/images/{item_id}")
def update_image(item_id:UUID,data:ImageMetadata,user:User):
    owned("product_images",user,item_id)
    rows=db("PATCH","product_images",{"id":"eq."+str(item_id),"user_id":"eq."+user},{"angle":data.angle.strip()})
    if not rows: raise HTTPException(404,"Record not found")
    return rows[0]

@router.patch("/media/videos/{item_id}")
def update_video(item_id:UUID,data:VideoMetadata,user:User):
    owned("videos",user,item_id)
    title=data.title.strip()
    tags=list(dict.fromkeys(t.strip() for t in data.tags if t.strip()))
    if not title or any(c in title+data.description for c in "<>") or sum(len(t)+3 for t in tags)>500:
        raise HTTPException(422,"Invalid title, description or tags")
    rows=db("PATCH","videos",{"id":"eq."+str(item_id),"user_id":"eq."+user},{"title":title,"description":data.description,"tags":tags})
    if not rows: raise HTTPException(404,"Record not found")
    return rows[0]
