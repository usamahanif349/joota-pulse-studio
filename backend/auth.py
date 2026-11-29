import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from core import settings

router=APIRouter(prefix="/api/auth")

class Login(BaseModel):
    email:str=Field(min_length=3,max_length=254)
    password:str=Field(min_length=6,max_length=256)

def authenticate(path,data):
    s=settings()
    try:
        r=httpx.post(s["SUPABASE_URL"].rstrip("/")+"/auth/v1/"+path,headers={"apikey":s["SUPABASE_PUBLISHABLE_KEY"]},json=data.model_dump(),timeout=15)
    except httpx.RequestError:
        raise HTTPException(503,"Authentication service unavailable")
    if r.status_code>=400:
        raise HTTPException(400,"Authentication unsuccessful. Check your credentials or email confirmation.")
    result=r.json()
    return {k:result[k] for k in ("access_token","expires_in","user") if k in result}

@router.post("/login")
def login(data:Login):
    return authenticate("token?grant_type=password",data)

@router.post("/signup")
def signup(data:Login):
    return authenticate("signup",data)
