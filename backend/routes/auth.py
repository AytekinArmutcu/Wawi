"""
Auth & User Routes für das ERP-System
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List

from models import User, UserCreate, UserLogin, UserUpdate, UserRole, UserPermissions
from .helpers import (
    get_db, get_current_user, create_access_token, 
    hash_password, verify_password
)

router = APIRouter()


# ============================================================================
# AUTH ROUTES
# ============================================================================

@router.post("/auth/register", response_model=User)
async def register(user_data: UserCreate):
    """Register a new user"""
    db = get_db()
    
    # Check if user exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Hash password and create user
    hashed_password = hash_password(user_data.password)
    
    # Set default permissions if not provided
    permissions = user_data.permissions
    if not permissions and user_data.role == UserRole.EMPLOYEE:
        # Default: Allow viewing all modules but no editing/deleting
        permissions = UserPermissions(
            can_view_sales=True,
            can_view_purchase=True,
            can_view_master_data=True,
            can_view_stock=True,
            can_view_logistics=True,
            can_view_accounting=True,
            can_view_commissions=True,
            can_view_settings=True
        )
    
    user = User(
        email=user_data.email, 
        role=user_data.role,
        first_name=user_data.first_name,
        last_name=user_data.last_name,
        permissions=permissions
    )
    user_dict = user.dict()
    user_dict["password_hash"] = hashed_password
    
    await db.users.insert_one(user_dict)
    return user


@router.post("/auth/login")
async def login(user_data: UserLogin):
    """Login and receive JWT token"""
    db = get_db()
    
    user = await db.users.find_one({"email": user_data.email})
    if not user or not verify_password(user_data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    access_token = create_access_token(data={"sub": user["id"]})
    return {"access_token": access_token, "token_type": "bearer", "user": User(**user)}


# ============================================================================
# USER MANAGEMENT ROUTES
# ============================================================================

@router.get("/users", response_model=List[User])
async def get_users(current_user: User = Depends(get_current_user)):
    """Get all users (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    users = await db.users.find({}, {"_id": 0}).to_list(1000)
    return [User(**user) for user in users]


@router.get("/users/{user_id}", response_model=User)
async def get_user(user_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific user"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    user = await db.users.find_one({"id": user_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return User(**user)


@router.put("/users/{user_id}", response_model=User)
async def update_user(user_id: str, user_update: UserUpdate, current_user: User = Depends(get_current_user)):
    """Update a user (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    existing_user = await db.users.find_one({"id": user_id})
    if not existing_user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Prepare update data
    update_data = {}
    if user_update.email is not None:
        update_data["email"] = user_update.email
    if user_update.first_name is not None:
        update_data["first_name"] = user_update.first_name
    if user_update.last_name is not None:
        update_data["last_name"] = user_update.last_name
    if user_update.role is not None:
        update_data["role"] = user_update.role
    if user_update.permissions is not None:
        update_data["permissions"] = user_update.permissions.dict()
    if user_update.is_active is not None:
        update_data["is_active"] = user_update.is_active
    
    if update_data:
        await db.users.update_one(
            {"id": user_id},
            {"$set": update_data}
        )
    
    user = await db.users.find_one({"id": user_id})
    return User(**user)


@router.delete("/users/{user_id}")
async def delete_user(user_id: str, current_user: User = Depends(get_current_user)):
    """Delete a user (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")
    
    result = await db.users.delete_one({"id": user_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted successfully"}
