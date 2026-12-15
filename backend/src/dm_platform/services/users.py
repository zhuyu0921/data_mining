"""Platform user profiles linked to verified Hub accounts."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from dm_platform.models.user import User


def resolve_user(db: Session, username: str, is_admin: bool) -> User:
    """Find or create the platform profile for a verified Hub username."""
    user = db.scalar(select(User).where(User.hub_username == username))
    if user is None:
        user = User(hub_username=username, is_admin=is_admin)
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    if user.is_admin != is_admin:
        user.is_admin = is_admin
        db.commit()
        db.refresh(user)
    return user
