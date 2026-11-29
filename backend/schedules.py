from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from core import current_user, db, owned

router=APIRouter(prefix="/api")
User=Annotated[str,Depends(current_user)]

class Schedule(BaseModel):
    video_id:UUID
    channel_id:UUID
    title:str=Field(min_length=1,max_length=100)
    description:str=Field(default="",max_length=5000)
    tags:list[str]=Field(default_factory=list,max_length=30)
    scheduled_at:datetime
    visibility:Literal["private","unlisted","public"]="private"
    made_for_kids:bool
    thumbnail_image_id:UUID|None=None

def validate_schedule(s,user):
    if s.scheduled_at.tzinfo is None or s.scheduled_at<=datetime.now(timezone.utc):
        raise HTTPException(422,"Choose a future date and time with timezone")
    if not s.title.strip() or any(c in s.title+s.description for c in "<>"):
        raise HTTPException(422,"Invalid title or description")
    if sum(len(t)+3 for t in s.tags)>500:
        raise HTTPException(422,"Tags exceed YouTube limit")
    video=owned("videos",user,s.video_id)
    channel=owned("youtube_channels",user,s.channel_id)
    if not channel["is_active"]:
        raise HTTPException(409,"Reconnect the channel")
    values=s.model_dump(mode="json",exclude={"thumbnail_image_id"})
    values["thumbnail_key"]=None
    if s.thumbnail_image_id:
        image=owned("product_images",user,s.thumbnail_image_id)
        if image["product_id"]!=video["product_id"] or image["mime_type"] not in ("image/jpeg","image/png") or image["file_size"]>2*1024**2:
            raise HTTPException(422,"Select a JPEG or PNG thumbnail under 2 MB from this product")
        values["thumbnail_key"]=image["object_key"]
    return values

@router.get("/schedules")
def schedules(user:User):
    return db("GET","scheduled_posts",{"user_id":"eq."+user,"order":"scheduled_at.desc"})

@router.post("/schedules",status_code=201)
def create_schedule(s:Schedule,user:User):
    values=validate_schedule(s,user)
    return db("POST","scheduled_posts",data={**values,"status":"scheduled","user_id":user})[0]

@router.put("/schedules/{post_id}")
def update_schedule(post_id:UUID,s:Schedule,user:User):
    values=validate_schedule(s,user)
    rows=db("PATCH","scheduled_posts",{"id":"eq."+str(post_id),"user_id":"eq."+user,"status":"in.(draft,scheduled)"},values)
    if not rows: raise HTTPException(409,"Only pending schedules can be edited")
    return rows[0]

@router.delete("/schedules/{post_id}")
def cancel_schedule(post_id:UUID,user:User):
    rows=db("PATCH","scheduled_posts",{"id":"eq."+str(post_id),"user_id":"eq."+user,"status":"in.(draft,scheduled)"},{"status":"cancelled"})
    if not rows: raise HTTPException(409,"Only pending schedules can be cancelled")
    return rows[0]

@router.get("/schedules/{post_id}/logs")
def logs(post_id:UUID,user:User):
    owned("scheduled_posts",user,post_id)
    return db("GET","publish_logs",{"user_id":"eq."+user,"scheduled_post_id":"eq."+str(post_id),"order":"created_at.desc"})
