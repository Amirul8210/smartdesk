import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import read_token

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")


def current_user(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    try:
        user = db.get(User, read_token(token))
    except (jwt.PyJWTError, ValueError, KeyError):
        user = None
    if user is None:
        raise HTTPException(401, "Invalid or expired token")
    return user


def staff_user(user: User = Depends(current_user)) -> User:
    if user.role not in ("agent", "admin"):
        raise HTTPException(403, "Agents and admins only")
    return user
