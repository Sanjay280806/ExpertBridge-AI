"""Finding people by what their roles allow."""

from sqlalchemy import Select, select

from app.core.permissions import ROLE_PERMISSIONS, Permission
from app.models import Role, User, UserRole


def who_may(permission: Permission) -> Select[tuple[User]]:
    """Active people with a role that has this permission."""
    roles = [role for role, may in ROLE_PERMISSIONS.items() if permission in may]
    with_role = select(UserRole.user_id).join(Role).where(Role.name.in_(roles))
    return select(User).where(User.is_active, User.id.in_(with_role))
