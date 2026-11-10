from .common import router as common_router
from .content_gen import router as content_router
from .admin import router as admin_router
from .payment import router as payment_router

__all__ = ["common_router", "content_router", "admin_router", "payment_router"]
