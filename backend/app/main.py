from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.agent.graph import init_graph
from app.api.v1.auth import limiter
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.environment)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Sync psycopg connection, kept open for the app's lifetime - the agent
    # graph's HITL gates (web_search_gate, review_gate) need a checkpointer
    # to pause/resume across separate HTTP requests (see agent/graph.py).
    conn = psycopg.connect(
        settings.psycopg_database_url, autocommit=True, prepare_threshold=0, row_factory=dict_row
    )
    checkpointer = PostgresSaver(conn)
    checkpointer.setup()
    init_graph(checkpointer)
    # Indexing runs in this process, so anything still "processing" at startup was interrupted.
    # On a new install the table does not exist until the migrations have run.
    if conn.execute("SELECT to_regclass('sources') AS t").fetchone()["t"]:
        conn.execute(
            "UPDATE sources SET status = 'failed', error_message = 'Interrupted by a restart - delete and add again' "
            "WHERE status = 'processing'"
        )
    app.state.checkpointer_conn = conn

    yield

    conn.close()


app = FastAPI(title="Agentic RAG API", version="1.0.0", lifespan=lifespan)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
