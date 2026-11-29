import time
import tempfile
import logging
from datetime import datetime,timezone,timedelta
from pathlib import Path
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
from core import db,owned,storage,settings
from youtube import refresh_access

logging.basicConfig(level=logging.INFO)

def now():
    return datetime.now(timezone.utc).isoformat()

def patch(post,values):
    return db("PATCH","scheduled_posts",{"id":"eq."+post["id"],"user_id":"eq."+post["user_id"]},values)

def log(post,event,message):
    # An activity-log outage must not change a completed upload outcome.
    try:
        db("POST","publish_logs",data={"user_id":post["user_id"],"scheduled_post_id":post["id"],"event":event,"message":message})
    except Exception:
        logging.warning("Could not persist publication activity: %s", event)

def process(post):
    claimed=db("PATCH","scheduled_posts",{"id":"eq."+post["id"],"status":"eq.scheduled","scheduled_at":"lte."+now()},{"status":"uploading","claimed_at":now(),"attempts":post["attempts"]+1})
    if not claimed: return
    # PATCH returns the current, atomically claimed row; the queue snapshot may
    # predate an edit to metadata, channel, video, or publication visibility.
    post=claimed[0]
    started=False
    vid=None
    try:
        if post.get("made_for_kids") is None: raise ValueError("Audience designation required")
        channel=owned("youtube_channels",post["user_id"],post["channel_id"])
        if not channel["is_active"]: raise ValueError("Channel inactive")
        video=owned("videos",post["user_id"],post["video_id"])
        yt=build("youtube","v3",credentials=Credentials(refresh_access(channel)),cache_discovery=False)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/("video"+Path(video["object_key"]).suffix)
            storage().download_file(settings()["R2_BUCKET"],video["object_key"],str(path))
            req=yt.videos().insert(part="snippet,status",body={"snippet":{"title":post["title"],"description":post.get("description") or "","tags":post.get("tags") or [],"categoryId":"22"},"status":{"privacyStatus":post["visibility"],"selfDeclaredMadeForKids":post["made_for_kids"]}},media_body=MediaFileUpload(str(path),chunksize=8*1024**2,resumable=True))
            started=True
            result=None
            while result is None:
                _,result=req.next_chunk(num_retries=2)
            vid=result["id"]
            patch(post,{"youtube_video_id":vid,"youtube_url":"https://www.youtube.com/watch?v="+vid,"status":"processing"})
            if post.get("thumbnail_key"):
                try:
                    thumb=Path(directory)/("thumb"+Path(post["thumbnail_key"]).suffix)
                    storage().download_file(settings()["R2_BUCKET"],post["thumbnail_key"],str(thumb))
                    yt.thumbnails().set(videoId=vid,media_body=MediaFileUpload(str(thumb))).execute()
                except Exception:
                    log(post,"warning","Video uploaded; custom thumbnail could not be set.")
            log(post,"uploaded","YouTube accepted video; awaiting processing.")
    except Exception as exc:
        values={"status":"needs_review" if started else "failed","last_error":type(exc).__name__}
        if vid:
            values.update(youtube_video_id=vid,youtube_url="https://www.youtube.com/watch?v="+vid)
        patch(post,values)
        log(post,"error","Upload outcome requires review." if started else "Pre-upload failure; check credentials and media.")

def reconcile(post):
    try:
        channel=owned("youtube_channels",post["user_id"],post["channel_id"])
        yt=build("youtube","v3",credentials=Credentials(refresh_access(channel)),cache_discovery=False)
        rows=yt.videos().list(part="status,processingDetails",id=post["youtube_video_id"]).execute().get("items",[])
        if not rows: return
        status=rows[0]["status"]
        if status.get("uploadStatus")=="processed":
            if status.get("privacyStatus")!=post["visibility"]:
                patch(post,{"status":"needs_review","last_error":"YouTube visibility differs from request"})
            else:
                patch(post,{"status":"published","published_at":now(),"last_error":None})
                log(post,"published","YouTube processing completed with the requested visibility.")
        elif status.get("uploadStatus") in ("failed","rejected","deleted"):
            patch(post,{"status":"failed","last_error":"YouTube rejected or failed processing"})
    except Exception:
        logging.warning("Processing check failed; will check again")

def tick():
    db("PATCH","scheduled_posts",{"status":"eq.uploading","claimed_at":"lt."+(datetime.now(timezone.utc)-timedelta(hours=2)).isoformat()},{"status":"needs_review","last_error":"Stale upload; reconcile before retry"})
    for post in db("GET","scheduled_posts",{"status":"eq.scheduled","scheduled_at":"lte."+now(),"order":"scheduled_at","limit":10}):
        process(post)
    for post in db("GET","scheduled_posts",{"status":"eq.processing","limit":30}):
        reconcile(post)

if __name__=="__main__":
    while True:
        try: tick()
        except Exception: logging.exception("Worker tick failed")
        time.sleep(30)
