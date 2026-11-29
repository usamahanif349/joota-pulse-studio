"""Bounded image-to-video rendering pilot; no generative video provider."""
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections import deque
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont, ImageOps
from core import current_user, owned, db, storage, settings
from media import persist

router=APIRouter(prefix="/api/render")
User=Annotated[str,Depends(current_user)]
gate=Lock()
history=deque()
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
Image.MAX_IMAGE_PIXELS=24_000_000

class RenderBrief(BaseModel):
    product_id:UUID
    image_ids:list[UUID]=Field(min_length=1,max_length=4)
    layout:Literal["landscape","portrait"]="landscape"
    theme:Literal["forest","studio","minimal"]="forest"
    caption:str=Field(default="Product showcase",max_length=70)
    authorized:bool=False

def enabled(user):
    allow=os.getenv("RENDER_ALLOWED_USERS",os.getenv("AI_ALLOWED_USERS",""))
    return user in {v.strip() for v in allow.split(",") if v.strip()} and bool(shutil.which("ffmpeg"))

@router.get("/capabilities")
def capabilities(user:User):
    return {"enabled":enabled(user),"max_images":4,"seconds_per_image":3}

def fit_text(draw,text,font_path,size,width):
    text=" ".join(text.split())
    while size>14:
        font=ImageFont.truetype(font_path,size)
        if draw.textlength(text,font=font)<=width:
            return text,font
        size-=2
    font=ImageFont.truetype(font_path,14)
    while text and draw.textlength(text+"…",font=font)>width:
        text=text[:-1]
    return text+"…",font

def make_slide(source,destination,name,brand,caption,layout,theme,index,total):
    w,h=(720,1280) if layout=="portrait" else (1280,720)
    bg,fg,accent={"forest":("#14271c","#f2f6ed","#c9ef8b"),"studio":("#171b29","#ffffff","#a9c4ff"),"minimal":("#f5f1e8","#20251f","#47694b")}[theme]
    canvas=Image.new("RGB",(w,h),bg)
    draw=ImageDraw.Draw(canvas)
    margin=48
    draw.rounded_rectangle((margin,margin,w-margin,h-margin),radius=28,outline=accent,width=2)
    with Image.open(source) as original:
        if original.width*original.height>24_000_000:
            raise ValueError("Image too large")
        image=ImageOps.exif_transpose(original).convert("RGBA")
        image.thumbnail((w-2*margin-40,h-260),Image.Resampling.LANCZOS)
        canvas.paste(image,((w-image.width)//2,110+(h-260-image.height)//2),image)
    for text,font_path,size,y,color in [(brand,BOLD,26,62,accent),(name,BOLD,38,h-140,fg),(caption,FONT,23,h-88,fg)]:
        label,font=fit_text(draw,text,font_path,size,w-2*margin-30)
        draw.text((margin+18,y),label,font=font,fill=color)
    canvas.save(destination,"PNG")

def render_slides(slides,output):
    # Every image receives exactly 72 frames (3 seconds at 24 fps).
    # Fade only the slide; preserve source product geometry and typography.
    root=Path(output).parent
    parts=[]
    deadline=time.monotonic()+35
    for i,slide in enumerate(slides):
        part=root/f"part-{i}.mp4"
        cmd=["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y","-loop","1","-framerate","24","-i",str(slide),
             "-frames:v","72","-vf","fade=t=in:st=0:d=0.18,fade=t=out:st=2.82:d=0.18","-an","-c:v","libx264","-preset","ultrafast","-crf","23","-pix_fmt","yuv420p","-threads","2",str(part)]
        subprocess.run(cmd,check=True,timeout=max(1,deadline-time.monotonic()),capture_output=True)
        parts.append(part)
    manifest=root/"concat.txt"
    manifest.write_text("".join("file '"+part.name+"'\n" for part in parts),encoding="utf-8")
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y","-f","concat","-safe","1","-i",str(manifest),"-c","copy","-movflags","+faststart",str(output)],check=True,timeout=max(1,deadline-time.monotonic()),capture_output=True)
    if not output.is_file() or not 0<output.stat().st_size<=100*1024**2:
        raise ValueError("Invalid rendered file")

@router.post("/video",status_code=201)
def create_video(brief:RenderBrief,user:User):
    if not enabled(user):
        raise HTTPException(403,"Video rendering is not enabled for this account")
    if not brief.authorized:
        raise HTTPException(422,"Confirm permission to use the selected images")
    if len(set(brief.image_ids))!=len(brief.image_ids):
        raise HTTPException(422,"Select distinct images")
    product=owned("products",user,brief.product_id)
    rows=[owned("product_images",user,image_id) for image_id in brief.image_ids]
    if any(r["product_id"]!=str(brief.product_id) or r["file_size"]>10*1024**2 for r in rows):
        raise HTTPException(422,"Select images belonging to this product")
    if not gate.acquire(blocking=False):
        raise HTTPException(429,"Renderer busy; try again later")
    try:
        now=time.monotonic()
        while history and now-history[0]>=86400:
            history.popleft()
        if len(history)>=10:
            raise HTTPException(429,"Daily rendering pilot limit reached")
        history.append(now)
        brands=db("GET","brands",{"id":"eq."+str(product["brand_id"]),"select":"name","limit":1})
        brand=brands[0]["name"] if brands else "Product showcase"
        title=f"{product['name']} | Showcase"[:100]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            slides=[]
            client=storage()
            bucket=settings()["R2_BUCKET"]
            for index,row in enumerate(rows):
                source=root/f"source-{index}"
                slide=root/f"slide-{index}.png"
                # Bound actual downloaded bytes, not only the database metadata.
                response=client.get_object(Bucket=bucket,Key=row["object_key"])
                stream=response["Body"]
                try:
                    data=stream.read(10*1024**2+1)
                finally:
                    stream.close()
                if len(data)>10*1024**2: raise ValueError("Image exceeds size limit")
                source.write_bytes(data)
                make_slide(source,slide,product["name"],brand,brief.caption,brief.layout,brief.theme,index,len(rows))
                slides.append(slide)
            output=root/"showcase.mp4"
            render_slides(slides,output)
            key=f"{user}/{brief.product_id}/videos/{uuid4()}.mp4"
            client.upload_file(str(output),bucket,key,ExtraArgs={"ContentType":"video/mp4"})
            return persist("videos",{"user_id":user,"product_id":str(brief.product_id),"object_key":key,"file_name":"studio-showcase.mp4","file_size":output.stat().st_size,"duration_seconds":3*len(rows),"title":title,"description":"Image-based product showcase rendered in Joota Pulse Studio. Review before publishing.","tags":[]})
    except HTTPException:
        raise
    except (OSError,ValueError,subprocess.SubprocessError,Image.DecompressionBombError):
        raise HTTPException(422,"Could not render these images. Try smaller supported images.")
    except Exception:
        raise HTTPException(502,"Video rendering or storage failed")
    finally:
        gate.release()
