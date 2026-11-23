from fastapi import APIRouter

from delve.core.deps import AdminUser

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/ping")
def ping(admin: AdminUser) -> dict:
    """Admin-only probe; the F9 dashboard endpoints join this router in phase 9."""
    return {"ok": True, "admin": admin.handle}
