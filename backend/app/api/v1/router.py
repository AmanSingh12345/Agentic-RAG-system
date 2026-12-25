from fastapi import APIRouter

from app.api.v1 import auth, chat, health, reviews, sources, usage

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(health.router)
api_router.include_router(sources.router)
api_router.include_router(chat.router)
api_router.include_router(reviews.router)
api_router.include_router(usage.router)

# documents router is added in a later build phase
# (see AGENTIC_RAG_DESIGN.md §16) once its underlying upload module exists.
