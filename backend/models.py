import re
from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional

class RegisterRequest(BaseModel):
    email: EmailStr
    name: str
    password: str

    @field_validator("password")
    @classmethod
    def password_length(cls, v):
        if len(v) < 6:
            raise ValueError("Passwort muss mindestens 6 Zeichen haben")
        return v

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v):
        if not v.strip():
            raise ValueError("Name darf nicht leer sein")
        return v.strip()

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class EntryCreate(BaseModel):
    category: str
    description: str = ""
    duration: int
    date: str
    started_at: str

    @field_validator("duration")
    @classmethod
    def duration_positive(cls, v):
        if v < 1:
            raise ValueError("Dauer muss mindestens 1 Sekunde sein")
        return v

    @field_validator("category")
    @classmethod
    def category_not_empty(cls, v):
        if not v.strip():
            raise ValueError("Kategorie darf nicht leer sein")
        return v.strip()

class CategoryCreate(BaseModel):
    name: str
    color: str = "#534AB7"
    icon: str  = "ti-tag"
    sort_order: int = 0

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v):
        if not v.strip():
            raise ValueError("Name darf nicht leer sein")
        return v.strip()

    @field_validator("color")
    @classmethod
    def color_valid(cls, v):
        if not re.match(r'^#[0-9A-Fa-f]{6}$', v):
            raise ValueError("Ungültige Farbe (Format: #RRGGBB)")
        return v

class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    color: Optional[str] = None
    icon: Optional[str] = None
    sort_order: Optional[int] = None
    active: Optional[bool] = None

    @field_validator("color")
    @classmethod
    def color_valid(cls, v):
        if v is not None and not re.match(r'^#[0-9A-Fa-f]{6}$', v):
            raise ValueError("Ungültige Farbe (Format: #RRGGBB)")
        return v

class OrgCreate(BaseModel):
    name: str
    description: str = ""

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v):
        if not v.strip():
            raise ValueError("Name darf nicht leer sein")
        return v.strip()

class OrgUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    active: Optional[bool] = None

class AdminUserCreate(BaseModel):
    email: EmailStr
    name: str
    password: str
    organization_id: Optional[int] = None
    role: str = "user"

    @field_validator("password")
    @classmethod
    def password_length(cls, v):
        if len(v) < 6:
            raise ValueError("Passwort muss mindestens 6 Zeichen haben")
        return v

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v):
        if not v.strip():
            raise ValueError("Name darf nicht leer sein")
        return v.strip()

class AdminUserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    organization_id: Optional[int] = None
    role: Optional[str] = None
