from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, EmailStr


class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class CategoryOut(BaseModel):
    id: int
    name: str
    model_config = {"from_attributes": True}


class ProductOut(BaseModel):
    id: int
    name: str
    description: str
    price: Decimal
    image_url: str
    stock: int
    is_discontinued: bool
    category: CategoryOut
    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    phone: str | None = None
    address: str | None = None
    model_config = {"from_attributes": True}


class ProfileUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    address: str | None = None


class CartItemRequest(BaseModel):
    product_id: int
    quantity: int = 1
    variant: str | None = None


class CheckoutRequest(BaseModel):
    shipping_address: str
    payment_method: str = "simulated"
