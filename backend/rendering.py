"""Bounded image-to-video rendering pilot; no generative video provider."""
import os
import re
import shutil
import subprocess
import sys
from isolation import fingerprint, MODEL
import tempfile
import time
from collections import deque
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter, ImageColor
from core import current_user, owned, db, storage, settings
from media import persist
from audio_engine import mux_music
from voiceover import speech_enabled, request_speech, mix_voiceover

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
    motion:Literal["zoom","drift","still"]="zoom"
    seconds_per_image:Literal[3,4,5]=3
    composition:Literal["classic","cinematic"]="classic"
    closing_cta:str=Field(default="",max_length=60)
    music:Literal["silent","luxury","energetic","minimal","cinematic"]="silent"
    music_volume:int=Field(default=35,ge=0,le=100)
    narration:str=Field(default="",max_length=300)
    narration_language:Literal["English","Urdu"]="English"
    narration_voice:Literal["warm","deep"]="warm"
    narration_consent:bool=False
    isolate_product:bool=False
    authorized:bool=False

def enabled(user):
    allow=os.getenv("RENDER_ALLOWED_USERS",os.getenv("AI_ALLOWED_USERS",""))
    return user in {v.strip() for v in allow.split(",") if v.strip()} and bool(shutil.which("ffmpeg"))

@router.get("/capabilities")
def capabilities(user:User):
    return {"enabled":enabled(user),"max_images":4,"seconds_per_image":3,"durations":[3,4,5],"motions":["zoom","drift","still"],"isolation_enabled":enabled(user) and MODEL.is_file(),"voiceover_enabled":enabled(user) and speech_enabled(user)}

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

def photo_region(layout):
    return (48,212,624,760) if layout=="portrait" else (570,64,650,592)

def make_slide(source,destination,name,brand,caption,layout,theme,index,total):
    w,h=(720,1280) if layout=="portrait" else (1280,720)
    bg,fg,accent={"forest":("#14271c","#f2f6ed","#c9ef8b"),"studio":("#171b29","#ffffff","#a9c4ff"),"minimal":("#f5f1e8","#20251f","#47694b")}[theme]
    canvas=Image.new("RGB",(w,h),bg)
    draw=ImageDraw.Draw(canvas)
    px,py,pw,ph=photo_region(layout)
    # A padded photo stage keeps the original image visible during mild camera motion.
    card_bg={"forest":"#20382a","studio":"#252d40","minimal":"#e4e1d8"}[theme]
    draw.rectangle((px,py,px+pw-1,py+ph-1),fill=card_bg)
    with Image.open(source) as original:
        if original.width*original.height>24_000_000:
            raise ValueError("Image too large")
        image=ImageOps.exif_transpose(original).convert("RGBA")
        transparent=image.getchannel("A").getextrema()[0]<240
        image.thumbnail((int(pw*.86),int(ph*.82)),Image.Resampling.LANCZOS)
        ix,iy=px+(pw-image.width)//2,py+(ph-image.height)//2
        if transparent:
            shadow=Image.new("RGBA",canvas.size)
            shadow.paste((0,0,0,110),(ix+8,iy+16,ix+8+image.width,iy+16+image.height),image.getchannel("A").point(lambda p:int(p*.45)))
            canvas=Image.alpha_composite(canvas.convert("RGBA"),shadow.filter(ImageFilter.GaussianBlur(15))).convert("RGB")
            draw=ImageDraw.Draw(canvas)
        canvas.paste(image,(ix,iy),image)
    def text(value,y,size,font_path,color,width,x=48):
        label,font=fit_text(draw,str(value),font_path,size,width)
        draw.text((x,y),label,font=font,fill=color)
    if layout=="portrait":
        text(brand,52,32,BOLD,accent,624)
        text("PRODUCT SHOWCASE",108,20,FONT,fg,624)
        text(name,1008,46,BOLD,fg,624)
        text(caption,1080,28,FONT,fg,624)
        line_y=1180
        text(f"{index+1:02d} / {total:02d}",1200,22,BOLD,accent,624)
    else:
        text(brand,66,30,BOLD,accent,470)
        text("PRODUCT SHOWCASE",120,18,FONT,fg,470)
        text(name,264,48,BOLD,fg,470)
        text(caption,338,27,FONT,fg,470)
        line_y=588
        text(f"{index+1:02d} / {total:02d}",608,20,BOLD,accent,470)
    draw.rectangle((48,line_y, min(48+(470 if layout=="landscape" else 624),w-48),line_y+2),fill=accent)
    canvas.save(destination,"PNG")

def scene_region(layout,index,composition):
    if composition=="cinematic" and layout=="landscape" and index%2:
        return (60,64,650,592)
    return photo_region(layout)

def gradient_stage(size,theme,center):
    w,h=size
    colors={"forest":("#101b15","#365541"),"studio":("#10131f","#3b476a"),"minimal":("#e4dfd4","#fffdf6")}
    dark,light=map(ImageColor.getrgb,colors[theme])
    small=Image.new("RGB",(160,90))
    cx,cy=center
    pixels=[]
    for y in range(90):
        for x in range(160):
            d=((x/159-cx)**2+(y/89-cy)**2)**.5
            t=max(0,1-d*1.5)**1.25
            pixels.append(tuple(round(a+(b-a)*t) for a,b in zip(dark,light)))
    small.putdata(pixels)
    return small.resize((w,h),Image.Resampling.BICUBIC)

def normalized_product(image,pw,ph):
    image=image.convert("RGBA")
    if image.getchannel("A").getextrema()[0]<240:
        box=image.getchannel("A").point(lambda a:255 if a>=40 else 0).getbbox()
        if not box:
            raise ValueError("Empty product foreground")
        image=image.crop(box)
    # Normalize bounding-box scale, including smaller input photos, without stretching.
    ratio=min(pw*.82/image.width,ph*.73/image.height,3.0)
    return image.resize((max(1,round(image.width*ratio)),max(1,round(image.height*ratio))),Image.Resampling.LANCZOS)

def make_cinematic_scene(source,destination,text_path,name,brand,caption,cta,layout,theme,index,total):
    w,h=(720,1280) if layout=="portrait" else (1280,720)
    fg,accent={"forest":("#f2f6ed","#c9ef8b"),"studio":("#ffffff","#a9c4ff"),"minimal":("#20251f","#47694b")}[theme]
    px,py,pw,ph=scene_region(layout,index,"cinematic")
    canvas=gradient_stage((w,h),theme,((px+pw/2)/w,(py+ph/2)/h))
    with Image.open(source) as original:
        if original.width*original.height>24_000_000:
            raise ValueError("Image too large")
        image=normalized_product(ImageOps.exif_transpose(original),pw,ph)
    ix,iy=px+(pw-image.width)//2,py+(ph-image.height)//2
    if image.getchannel("A").getextrema()[0]<240:
        shadow=Image.new("RGBA",(w,h))
        sd=ImageDraw.Draw(shadow)
        sy=min(py+ph-42,iy+image.height+18)
        sd.ellipse((ix+image.width*.08,sy-12,ix+image.width*.92,sy+18),fill=(0,0,0,115))
        canvas=Image.alpha_composite(canvas.convert("RGBA"),shadow.filter(ImageFilter.GaussianBlur(18))).convert("RGB")
    canvas.paste(image,(ix,iy),image)
    canvas.save(destination,"PNG")
    layer=Image.new("RGBA",(w,h))
    draw=ImageDraw.Draw(layer)
    def text(value,x,y,size,font_path,color,width):
        if value:
            value,font=fit_text(draw,str(value),font_path,size,width)
            draw.text((x,y),value,font=font,fill=color)
    final=index==total-1
    kicker="PRODUCT SHOWCASE" if index==0 else "A CLOSER LOOK"
    if final and total>1:
        kicker="DISCOVER THE DETAILS"
    if layout=="landscape":
        tx=750 if index%2 else 48
        text(brand,tx,82,28,BOLD,accent,470)
        text(kicker,tx,142,18,FONT,fg,470)
        text(name,tx,250,48,BOLD,fg,470)
        text(caption,tx,330,26,FONT,fg,470)
        if final and cta:
            draw.rounded_rectangle((tx,430,tx+445,486),radius=12,fill=accent)
            text(cta,tx+16,445,23,BOLD,"#142019" if theme!="minimal" else "#ffffff",413)
        draw.line((tx,586,tx+430,586),fill=accent,width=2)
        text(f"{index+1:02d} / {total:02d}",tx,605,18,BOLD,accent,430)
    else:
        text(brand,48,52,32,BOLD,accent,624)
        text(kicker,48,108,20,FONT,fg,624)
        text(name,48,995,45,BOLD,fg,624)
        text(caption,48,1060,26,FONT,fg,624)
        if final and cta:
            draw.rounded_rectangle((48,1128,672,1186),radius=12,fill=accent)
            text(cta,64,1144,23,BOLD,"#142019" if theme!="minimal" else "#ffffff",592)
        text(f"{index+1:02d} / {total:02d}",48,1202,18,BOLD,accent,624)
    layer.save(text_path,"PNG")

def render_slides(slides,output,layout="landscape",motion="zoom",seconds=3,composition="classic",text_layers=None):
    root=Path(output).parent
    parts=[]
    frames=24*seconds
    deadline=time.monotonic()+55
    for i,slide in enumerate(slides):
        x,y,w,h=scene_region(layout,i,composition)
        part=root/f"part-{i}.mp4"
        fade=f"fade=t=in:st=0:d=0.22,fade=t=out:st={seconds-.22}:d=0.22"
        cmd=["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y","-loop","1","-framerate","24","-i",str(slide)]
        if text_layers:
            cmd+=["-loop","1","-framerate","24","-i",str(text_layers[i])]
        if motion=="still" and not text_layers:
            cmd+=["-vf",fade]
        else:
            if motion=="still":
                graph="[0:v]null[scene]"
            else:
                progress=f"on/{frames-1}"
                z=f"1+0.09*({progress})" if motion=="zoom" else "1.10"
                xpos="iw/2-iw/zoom/2" if motion=="zoom" else f"(iw-iw/zoom)*({progress})"
                ypos="ih/2-ih/zoom/2"
                graph=(f"[0:v]split=2[base][photo];[photo]crop={w}:{h}:{x}:{y},"
                       f"scale={w*2}:{h*2},zoompan=z='{z}':x='{xpos}':y='{ypos}':d={frames}:s={w}x{h}:fps=24[motion];"
                       f"[base][motion]overlay={x}:{y}[scene]")
            if text_layers:
                graph+=";[1:v]format=rgba,fade=t=in:st=0:d=0.5:alpha=1[words];[scene][words]overlay=x=0:y='if(lt(t,0.5),18*(1-t/0.5),0)':eval=frame[composed];[composed]"+fade+"[out]"
            else:
                graph+=";[scene]"+fade+"[out]"
            cmd+=["-filter_complex_threads","1","-filter_complex",graph,"-map","[out]"]
        cmd+=["-frames:v",str(frames),"-an","-c:v","libx264","-preset","ultrafast","-crf","22","-pix_fmt","yuv420p","-threads","2",str(part)]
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
    if brief.narration.strip():
        if not speech_enabled(user):
            raise HTTPException(403,"Voiceover is not enabled for this account")
        if not brief.narration_consent:
            raise HTTPException(422,"Confirm permission to send narration text to Google")
    if not brief.authorized:
        raise HTTPException(422,"Confirm permission to use the selected images")
    if brief.isolate_product and (not MODEL.is_file() or len(brief.image_ids)>2):
        raise HTTPException(422,"Product isolation pilot requires an available model and at most two images")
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
            text_layers=[]
            sources=[]
            fingerprints=set()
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
                with Image.open(source) as image:
                    if image.width*image.height>24_000_000:
                        raise ValueError("Image too large")
                    digest=fingerprint(image)
                if digest in fingerprints:
                    raise HTTPException(422,"Duplicate image content selected. Choose different product views.")
                fingerprints.add(digest)
                sources.append(source)
            for index,source in enumerate(sources):
                slide=root/f"slide-{index}.png"
                if brief.isolate_product:
                    cutout=root/f"cutout-{index}.png"
                    try:
                        subprocess.run([sys.executable,str(Path(__file__).with_name("isolation.py")),str(source),str(cutout)],check=True,timeout=15,capture_output=True)
                    except (OSError,subprocess.SubprocessError):
                        raise HTTPException(422,"Product isolation failed or timed out. Try original images instead.")
                    source=cutout
                if brief.composition=="cinematic":
                    words=root/f"words-{index}.png"
                    make_cinematic_scene(source,slide,words,product["name"],brand,brief.caption,brief.closing_cta,brief.layout,brief.theme,index,len(rows))
                    text_layers.append(words)
                else:
                    make_slide(source,slide,product["name"],brand,brief.caption,brief.layout,brief.theme,index,len(rows))
                slides.append(slide)
            output=root/"showcase.mp4"
            render_slides(slides,output,brief.layout,brief.motion,brief.seconds_per_image,brief.composition,text_layers or None)
            if brief.narration.strip():
                samples=request_speech(brief.narration.strip(),brief.narration_language,brief.narration_voice,user)
                final=root/"showcase-voice.mp4"
                mix_voiceover(output,final,samples,brief.seconds_per_image*len(rows),brief.music,brief.music_volume)
                output=final
            elif brief.music!="silent" and brief.music_volume>0:
                final=root/"showcase-audio.mp4"
                mux_music(output,final,brief.music,brief.seconds_per_image*len(rows),brief.music_volume)
                output=final
            key=f"{user}/{brief.product_id}/videos/{uuid4()}.mp4"
            client.upload_file(str(output),bucket,key,ExtraArgs={"ContentType":"video/mp4"})
            return persist("videos",{"user_id":user,"product_id":str(brief.product_id),"object_key":key,"file_name":"studio-showcase.mp4","file_size":output.stat().st_size,"duration_seconds":brief.seconds_per_image*len(rows),"title":title,"description":"Image-based product showcase rendered in Joota Pulse Studio. Review before publishing.","tags":[]})
    except HTTPException:
        raise
    except (OSError,ValueError,subprocess.SubprocessError,Image.DecompressionBombError):
        raise HTTPException(422,"Could not render these images within the pilot limits. Try fewer images or a shorter duration.")
    except Exception:
        raise HTTPException(502,"Video rendering or storage failed")
    finally:
        gate.release()
