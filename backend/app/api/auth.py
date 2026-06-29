"""Authentication routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import hash_password, verify_password, create_access_token
from app.models.user import User
from app.schemas.user import LoginRequest, TokenResponse, UserResponse
from app.api.deps import get_current_user

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db=Depends(get_db)):
    """Authenticate user and return JWT token."""
    result = await db.execute(
        select(User).where(User.username == req.username, User.is_deleted == False)
    )
    user = result.scalar_one_or_none()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
        )
    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(
        access_token=token,
        expires_in=86400,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
async def me(current_user: dict = Depends(get_current_user), db=Depends(get_db)):
    """Get current authenticated user's profile."""
    result = await db.execute(select(User).where(User.id == current_user["id"]))
    user = result.scalar_one()
    return UserResponse.model_validate(user)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    current_user: dict = Depends(get_current_user), db=Depends(get_db)
):
    """Refresh JWT access token."""
    token = create_access_token(
        {"sub": str(current_user["id"]), "role": current_user["role"]}
    )
    result = await db.execute(select(User).where(User.id == current_user["id"]))
    user = result.scalar_one()
    return TokenResponse(
        access_token=token,
        expires_in=86400,
        user=UserResponse.model_validate(user),
    )
