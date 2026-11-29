import os
from functools import lru_cache
from typing import Annotated
import httpx
import boto3
from botocore.config import Config
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

bearer = HTTPBearer(auto_error=False)

@lru_cache
def settings():
    names = ("SUPABASE_URL","SUPABASE_PUBLISHABLE_KEY","SUPABASE_SECRET_KEY","R2_ENDPOINT","R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY","R2_BUCKET")
    values = {name: os.getenv(name) for name in names}
    if not all(values.values()):
        raise HTTPException(503, "Cloud configuration incomplete")
    return values

def current_user(auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if not auth:
        raise HTTPException(401, "Sign in required")
    s = settings()
    try:
        r = httpx.get(s["SUPABASE_URL"].rstrip("/")+"/auth/v1/user", headers={"apikey":s["SUPABASE_PUBLISHABLE_KEY"],"Authorization":"Bearer "+auth.credentials}, timeout=10)
    except httpx.RequestError:
        raise HTTPException(503,"Authentication service unavailable")
    if r.status_code != 200:
        raise HTTPException(401,"Invalid session")
    return r.json()["id"]

def db(method, table, params=None, data=None):
    s=settings()
    key=s["SUPABASE_SECRET_KEY"]
    headers={"apikey":key,"Prefer":"return=representation"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"]="Bearer "+key
    try:
        r=httpx.request(method,s["SUPABASE_URL"].rstrip("/")+"/rest/v1/"+table,params=params,json=data,headers=headers,timeout=15)
    except httpx.RequestError:
        raise HTTPException(503,"Database unavailable")
    if r.status_code >= 400:
        raise HTTPException(502,"Database operation failed")
    return r.json() if r.content else []

def owned(table, user, item):
    rows=db("GET",table,{"id":"eq."+str(item),"user_id":"eq."+user,"limit":1})
    if not rows:
        raise HTTPException(404,"Record not found")
    return rows[0]

@lru_cache
def storage():
    s=settings()
    return boto3.client("s3",endpoint_url=s["R2_ENDPOINT"],aws_access_key_id=s["R2_ACCESS_KEY_ID"],aws_secret_access_key=s["R2_SECRET_ACCESS_KEY"],region_name="auto",config=Config(signature_version="s3v4"))
