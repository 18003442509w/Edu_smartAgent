"""FastAPI 应用入口 — Smart Education Multi-Agent System."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Configure root logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
    logger.info("Smart Education Multi-Agent System starting up...")

    # Pre-warm the orchestrator and register agents
    try:
        from app.orchestrator.agent import MetaOrchestrator
        from app.agents import TeachingAgent, NotetakingAgent, AnalyticsAgent

        orchestrator = MetaOrchestrator()
        orchestrator.register_agent(TeachingAgent())
        orchestrator.register_agent(NotetakingAgent())
        orchestrator.register_agent(AnalyticsAgent())
        logger.info("Orchestrator and agents initialized successfully")
    except Exception as exc:
        logger.warning("Could not pre-warm orchestrator: %s", exc)

    # Store orchestrator in app state for access by routes
    try:
        app.state.orchestrator = orchestrator
    except Exception:
        app.state.orchestrator = None
        logger.warning("Orchestrator not available in app state")

    yield

    logger.info("Smart Education Multi-Agent System shutting down...")
    # Cleanup connections
    try:
        from app.core.redis_client import redis_client
        await redis_client.close()
    except Exception:
        pass


app = FastAPI(
    title="智慧教育多智能体系统",
    description="Smart Education Multi-Agent System — AI-powered teaching, analytics, and note-taking platform",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:4321"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API Routers ──────────────────────────────────────────────────────
from app.api import auth, teaching, notes, analytics, scores, users, metrics, websocket

app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(teaching.router, prefix="/api/teaching", tags=["Teaching"])
app.include_router(notes.router, prefix="/api/notes", tags=["Notes"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["Analytics"])
app.include_router(scores.router, prefix="/api/scores", tags=["Scores"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(metrics.router, prefix="/api/metrics", tags=["Metrics"])
app.include_router(websocket.router, prefix="/ws", tags=["WebSocket"])

# ── Health checks ────────────────────────────────────────────────────


@app.get("/health/live")
async def health_live():
    """Kubernetes liveness probe."""
    return {"status": "ok"}


@app.get("/health/status")
async def health_status():
    """Detailed health status with component checks."""
    components = {
        "database": "unknown",
        "redis": "unknown",
        "neo4j": "unknown",
    }

    # Check DB connectivity
    try:
        from app.core.database import engine
        from sqlalchemy import text
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        components["database"] = "ok"
    except Exception:
        components["database"] = "error"

    # Check Redis
    try:
        from app.core.redis_client import redis_client
        await redis_client.ping()
        components["redis"] = "ok"
    except Exception:
        components["redis"] = "error"

    # Check Neo4j
    try:
        from app.core.neo4j_client import neo4j_manager
        neo4j_manager.driver.verify_connectivity()
        components["neo4j"] = "ok"
    except Exception:
        components["neo4j"] = "not_available"

    all_ok = all(v == "ok" for v in components.values())
    return {
        "status": "healthy" if all_ok else "degraded",
        "version": "1.0.0",
        "components": components,
    }
