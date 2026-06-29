"""JWT 认证 + RBAC 权限."""
from datetime import datetime, timedelta, timezone
from typing import Optional
import bcrypt
from jose import jwt, JWTError
from app.core.config import settings

ROLES = ["admin", "teacher", "student", "parent"]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.jwt_expire_minutes)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None


class PermissionChecker:
    PERMISSIONS = {
        "admin":   ["users:crud", "scores:write", "scores:read", "teaching:use",
                    "analytics:all", "notes:use", "metrics:view"],
        "teacher": ["scores:write", "scores:read", "teaching:use",
                    "analytics:class", "notes:use"],
        "student": ["scores:read:self", "teaching:use", "analytics:self", "notes:use"],
        "parent":  ["scores:read:child", "analytics:child"],
    }

    @classmethod
    def has_permission(cls, role: str, permission: str) -> bool:
        return permission in cls.PERMISSIONS.get(role, [])
