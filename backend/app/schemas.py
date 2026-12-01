from datetime import datetime
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, EmailStr, Field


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
    brand: str | None = None
    description: str
    price: Decimal
    image_url: str
    stock: int
    is_discontinued: bool
    category: CategoryOut
    model_config = {"from_attributes": True}


class CartItemOut(BaseModel):
    id: int
    product: ProductOut
    quantity: int
    variant: str | None = None
    model_config = {"from_attributes": True}


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=1, le=99)


class OrderItemOut(BaseModel):
    id: int
    product_id: int | None
    product_name: str
    product_description: str
    product_image: str
    quantity: int
    purchase_price: Decimal
    variant: str | None = None
    purchase_date: datetime
    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: int
    status: str
    total_amount: Decimal
    created_at: datetime
    shipping_address: str
    items: list[OrderItemOut] = Field(default_factory=list)
    model_config = {"from_attributes": True}


class PaymentOut(BaseModel):
    id: int
    order_id: int
    amount: Decimal
    status: str
    method: str
    created_at: datetime
    model_config = {"from_attributes": True}


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime
    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    answer: str


class CheckoutRequest(BaseModel):
    shipping_address: str = Field(min_length=5, max_length=1000)
    payment_method: Literal["simulated"] = "simulated"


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
    quantity: int = Field(default=1, ge=1, le=99)
    variant: str | None = None
