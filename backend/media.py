from typing import Annotated
from uuid import UUID, uuid4
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from botocore.exceptions import BotoCoreError, ClientError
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
