import os
import secrets
import hashlib
import base64
import json
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
from typing import Annotated
import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from core import current_user, db

router=APIRouter()
User=Annotated[str,Depends(current_user)]
SCOPES="https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"

def config():
    values={k:os.getenv(k) for k in ("GOOGLE_CLIENT_ID","GOOGLE_CLIENT_SECRET","GOOGLE_REDIRECT_URI","TOKEN_ENCRYPTION_KEY")}
    if not all(values.values()):
        raise HTTPException(503,"YouTube configuration incomplete")
    return values

def cipher():
    return Fernet(config()["TOKEN_ENCRYPTION_KEY"].encode())

def token_request(data):
    c=config()
    try:
        r=httpx.post("https://oauth2.googleapis.com/token",data={**data,"client_id":c["GOOGLE_CLIENT_ID"],"client_secret":c["GOOGLE_CLIENT_SECRET"]},timeout=20)
    except httpx.RequestError:
        raise HTTPException(502,"Google authorization unavailable")
    if r.status_code!=200:
        raise HTTPException(401,"Google authorization expired or denied; reconnect channel")
    return r.json()

@router.get("/api/channels")
def channels(user:User):
    return db("GET","youtube_channels",{"user_id":"eq."+user,"select":"id,channel_id,channel_name,thumbnail_url,is_active,connected_at"})

@router.post("/api/youtube/connect")
def connect(user:User,response:Response):
    c=config()
    nonce=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(64)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state=cipher().encrypt(json.dumps({"user":user,"nonce":nonce,"verifier":verifier}).encode()).decode()
    response.set_cookie("jp_oauth",nonce,max_age=600,httponly=True,secure=c["GOOGLE_REDIRECT_URI"].startswith("https:"),samesite="lax",path="/auth/youtube/callback")
    return {"url":"https://accounts.google.com/o/oauth2/v2/auth?"+urlencode({"client_id":c["GOOGLE_CLIENT_ID"],"redirect_uri":c["GOOGLE_REDIRECT_URI"],"response_type":"code","scope":SCOPES,"access_type":"offline","prompt":"consent","state":state,"code_challenge":challenge,"code_challenge_method":"S256"})}

@router.get("/auth/youtube/callback")
def callback(request:Request,state:str="",code:str="",error:str=""):
    try:
        data=json.loads(cipher().decrypt(state.encode(),ttl=600))
        if not secrets.compare_digest(data["nonce"],request.cookies.get("jp_oauth","")) or not code or error:
            raise ValueError()
    except (InvalidToken,ValueError,KeyError):
        raise HTTPException(400,"Invalid or expired authorization; reconnect")
    c=config()
    token=token_request({"code":code,"grant_type":"authorization_code","redirect_uri":c["GOOGLE_REDIRECT_URI"],"code_verifier":data["verifier"]})
    if not token.get("refresh_token"):
        raise HTTPException(400,"No offline access granted; reconnect")
    r=httpx.get("https://www.googleapis.com/youtube/v3/channels",params={"part":"snippet","mine":"true"},headers={"Authorization":"Bearer "+token["access_token"]},timeout=20)
    if r.status_code!=200 or not r.json().get("items"):
        raise HTTPException(400,"Create a YouTube channel first, then reconnect")
    channel=r.json()["items"][0]
    row={"user_id":data["user"],"channel_id":channel["id"],"channel_name":channel["snippet"]["title"],"thumbnail_url":channel["snippet"].get("thumbnails",{}).get("default",{}).get("url"),"access_token_ciphertext":cipher().encrypt(token["access_token"].encode()).decode(),"refresh_token_ciphertext":cipher().encrypt(token["refresh_token"].encode()).decode(),"token_expires_at":(datetime.now(timezone.utc)+timedelta(seconds=token.get("expires_in",3600))).isoformat(),"is_active":True}
    existing=db("GET","youtube_channels",{"user_id":"eq."+data["user"],"channel_id":"eq."+channel["id"],"select":"id"})
    if existing:
        db("PATCH","youtube_channels",{"id":"eq."+existing[0]["id"],"user_id":"eq."+data["user"]},row)
    else:
        db("POST","youtube_channels",data=row)
    response=RedirectResponse("/?connected=1",status_code=303)
    response.delete_cookie("jp_oauth",path="/auth/youtube/callback")
    return response

def refresh_access(channel):
    refresh=cipher().decrypt(channel["refresh_token_ciphertext"].encode()).decode()
    return token_request({"grant_type":"refresh_token","refresh_token":refresh})["access_token"]
