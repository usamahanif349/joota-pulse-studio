import os
import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from core import settings

router=APIRouter(prefix="/api/auth")
COOKIE="jp_refresh"
COOKIE_PATH="/api/auth"

class Login(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=6,max_length=256)

def check_origin(request:Request):
    # Browser-only session endpoints. Reject cross-origin and missing origins.
    redirect=os.getenv("GOOGLE_REDIRECT_URI","http://localhost:8000/auth/youtube/callback")
    from urllib.parse import urlsplit
    url=urlsplit(redirect)
    allowed=f"{url.scheme}://{url.netloc}"
    if request.headers.get("origin")!=allowed:
        raise HTTPException(403,"Invalid request origin")

def secure_cookie():
    return os.getenv("GOOGLE_REDIRECT_URI","").startswith("https://")

def set_session(response:Response,result):
    if result.get("refresh_token"):
        response.set_cookie(COOKIE,result["refresh_token"],httponly=True,secure=secure_cookie(),samesite="strict",path=COOKIE_PATH,max_age=7*24*3600)
    response.headers["Cache-Control"]="no-store"
    return {k:result[k] for k in ("access_token","expires_in","user") if k in result}

def token_request(path,data):
    s=settings()
    try:
        r=httpx.post(s["SUPABASE_URL"].rstrip("/")+"/auth/v1/"+path,headers={"apikey":s["SUPABASE_PUBLISHABLE_KEY"]},json=data,timeout=15)
    except httpx.RequestError:
        raise HTTPException(503,"Authentication service unavailable")
    if r.status_code==429:
        raise HTTPException(429,"Too many attempts. Try again later.")
    if r.status_code>=500:
        raise HTTPException(503,"Authentication service unavailable")
    if r.status_code>=400:
        raise HTTPException(401,"Authentication unsuccessful. Check your credentials or sign in again.")
    return r.json()

@router.post("/login")
def login(data:Login,request:Request,response:Response):
    check_origin(request)
    return set_session(response,token_request("token?grant_type=password",data.model_dump()))

@router.post("/signup")
def signup(data:Login,request:Request,response:Response):
    check_origin(request)
    return set_session(response,token_request("signup",data.model_dump()))

@router.post("/refresh")
def refresh(request:Request,response:Response):
    check_origin(request)
    token=request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401,"Session expired. Sign in again.")
    return set_session(response,token_request("token?grant_type=refresh_token",{"refresh_token":token}))

@router.post("/logout")
def logout(request:Request,response:Response):
    check_origin(request)
    s=settings()
    auth=request.headers.get("authorization","")
    # If the access token expired, renew it once to revoke this session.
    token=request.cookies.get(COOKIE)
    if token:
        try:
            refreshed=token_request("token?grant_type=refresh_token",{"refresh_token":token})
            auth="Bearer "+refreshed["access_token"]
        except HTTPException:
            # Still clear the local cookie if the upstream session cannot be renewed.
            pass
    revoked=False
    if auth.startswith("Bearer "):
        try:
            r=httpx.post(s["SUPABASE_URL"].rstrip("/")+"/auth/v1/logout",params={"scope":"local"},headers={"apikey":s["SUPABASE_PUBLISHABLE_KEY"],"Authorization":auth},timeout=15)
            revoked=r.is_success
        except httpx.RequestError:
            pass
    response.delete_cookie(COOKIE,path=COOKIE_PATH,httponly=True,secure=secure_cookie(),samesite="strict")
    response.headers["Cache-Control"]="no-store"
    return {"signed_out":True,"remote_revoked":revoked}
