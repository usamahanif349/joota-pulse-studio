from typing import Annotated
from uuid import UUID
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from core import current_user, db, owned

router=APIRouter(prefix="/api")
User=Annotated[str,Depends(current_user)]

class Product(BaseModel):
    brand_id: int = Field(gt=0)
    name: str = Field(min_length=1,max_length=200)
    description: str | None = Field(default=None,max_length=5000)
    category: str | None = Field(default=None,max_length=100)
    price: Decimal | None = Field(default=None,ge=0,max_digits=12,decimal_places=2)

@router.get("/brands")
def brands(user:User):
    return db("GET","brands",{"order":"id"})

@router.get("/products")
def products(user:User):
    return db("GET","products",{"user_id":"eq."+user,"order":"created_at.desc"})

@router.post("/products",status_code=201)
def create_product(product:Product,user:User):
    data=product.model_dump(mode="json")
    return db("POST","products",data={**data,"user_id":user})[0]

@router.get("/products/{product_id}")
def get_product(product_id:UUID,user:User):
    return owned("products",user,product_id)

@router.put("/products/{product_id}")
def update_product(product_id:UUID,product:Product,user:User):
    owned("products",user,product_id)
    return db("PATCH","products",{"id":"eq."+str(product_id),"user_id":"eq."+user},product.model_dump(mode="json"))[0]
