"""
User Models für das ERP-System
"""
from pydantic import BaseModel, Field, EmailStr
from typing import Optional
from datetime import datetime, timezone
import uuid

from .enums import UserRole


class UserPermissions(BaseModel):
    """Berechtigungen für einzelne Module"""
    # Verkauf
    can_view_sales: bool = False
    can_create_sales: bool = False
    can_edit_sales: bool = False
    can_delete_sales: bool = False
    
    # Einkauf
    can_view_purchase: bool = False
    can_create_purchase: bool = False
    can_edit_purchase: bool = False
    can_delete_purchase: bool = False
    
    # Stammdaten
    can_view_master_data: bool = False
    can_create_master_data: bool = False
    can_edit_master_data: bool = False
    can_delete_master_data: bool = False
    
    # Lagerbestand
    can_view_stock: bool = False
    can_edit_stock: bool = False
    
    # Logistik
    can_view_logistics: bool = False
    can_create_logistics: bool = False
    can_edit_logistics: bool = False
    can_delete_logistics: bool = False
    
    # Buchhaltung
    can_view_accounting: bool = False
    can_create_accounting: bool = False
    can_edit_accounting: bool = False
    can_delete_accounting: bool = False
    
    # Provisionen
    can_view_commissions: bool = False
    can_create_commissions: bool = False
    can_edit_commissions: bool = False
    can_delete_commissions: bool = False
    
    # Einstellungen
    can_view_settings: bool = False
    can_edit_settings: bool = False


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    role: UserRole = UserRole.EMPLOYEE
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    permissions: Optional[UserPermissions] = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    role: UserRole
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    permissions: Optional[UserPermissions] = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: Optional[UserRole] = None
    permissions: Optional[UserPermissions] = None
    is_active: Optional[bool] = None
