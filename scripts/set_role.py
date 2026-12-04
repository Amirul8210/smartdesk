"""Usage: python -m scripts.set_role someone@example.com agent"""
import sys

from sqlalchemy import select

from app.database import SessionLocal
from app.models import User

email, role = sys.argv[1].lower(), sys.argv[2]
if role not in ("customer", "agent", "admin"):
    sys.exit("Role must be customer, agent or admin")
with SessionLocal() as db:
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        sys.exit("No such user")
    user.role = role
    db.commit()
    print(f"{email} is now {role}")
