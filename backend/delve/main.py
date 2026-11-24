from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from delve.api import (
    admin,
    assistant,
    auth,
    dashboard,
    health,
    library,
    notifications,
    papers,
    posts,
    recs,
    search,
    topics,
    users,
)
from delve.core.errors import install_error_handlers
from delve.core.logging import setup_logging
from delve.core.settings import get_settings


def create_app() -> FastAPI:
    setup_logging()
    settings = get_settings()
    app = FastAPI(title="Delve API", version="0.1.0", openapi_url="/api/openapi.json")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    for r in (
        health.router,
        auth.router,
        admin.router,
        dashboard.router,
        users.router,
        topics.router,
        posts.router,
        library.router,
        papers.router,
        notifications.router,
        search.router,
        recs.router,
        assistant.router,
    ):
        app.include_router(r, prefix="/api")
    return app


app = create_app()
