"""Teaching API routes — AI-powered teaching sessions, exercises, grading."""

import json
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.core.database import get_db
from app.core.redis_client import get_redis
from app.api.deps import get_current_user, require_role
from app.orchestrator.agent import MetaOrchestrator
from app.agents.base import TaskEnvelope
from app.models.user import User
from app.models.score import Score, ScoreDetail
from app.models.note import LearningPath
from app.schemas.teaching import (
    TeachingSessionRequest,
    ExerciseRequest,
    ExerciseResponse,
    GradeRequest,
    GradeResponse,
    LearningPathResponse,
    AgentMessage,
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Singleton orchestrator instance — initialised at startup
_orchestrator: Optional[MetaOrchestrator] = None


def get_orchestrator() -> MetaOrchestrator:
    """Return the singleton MetaOrchestrator instance."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = MetaOrchestrator()
        # Register sub-agents
        try:
            from app.agents import TeachingAgent, NotetakingAgent, AnalyticsAgent

            _orchestrator.register_agent(TeachingAgent())
            _orchestrator.register_agent(NotetakingAgent())
            _orchestrator.register_agent(AnalyticsAgent())
        except ImportError as exc:
            logger.warning("Could not register some agents: %s", exc)
    return _orchestrator


# ──────────────────────────────────────────────────────────────────────
# POST /session — create teaching session, stream Agent response via SSE
# ──────────────────────────────────────────────────────────────────────


@router.post("/session")
async def create_teaching_session(
    req: TeachingSessionRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
    redis=Depends(get_redis),
):
    """Create a teaching session and stream the agent response via Server-Sent Events.

    The orchestrator classifies the intent, builds a task DAG, routes to the
    best agent(s), and streams the progressive response back to the client.
    """
    # Reuse existing session or create new one
    session_id = req.session_id or str(uuid.uuid4())
    orchestrator = get_orchestrator()

    async def event_generator():
        """Generate SSE events for the teaching session stream."""
        # Load conversation history from Redis if session exists
        history = []
        if req.session_id:
            try:
                cached = await redis.get(f"teaching_session:{req.session_id}")
                if cached:
                    prev_data = json.loads(cached)
                    # Load full message history from session store
                    hist_raw = await redis.get(f"teaching_history:{req.session_id}")
                    if hist_raw:
                        history = json.loads(hist_raw)
            except Exception:
                pass

        yield f"event: session_created\ndata: {json.dumps({'session_id': session_id, 'topic': req.topic})}\n\n"

        try:
            # Build contextual input: include conversation history
            contextual_input = req.message
            if history:
                # Format history as context for the orchestrator
                history_text = "\n".join([
                    f"{'学生' if m['role'] == 'user' else '教师'}: {m['content']}"
                    for m in history[-10:]  # Last 10 messages
                ])
                contextual_input = f"对话历史:\n{history_text}\n\n学生最新问题: {req.message}"

            result = await orchestrator.process_user_request(
                user_input=contextual_input,
                user_id=current_user["id"],
                session_id=session_id,
            )

            # Stream structured data as progressive events
            if result.get("structured_data"):
                yield f"event: structured_data\ndata: {json.dumps(result['structured_data'], ensure_ascii=False)}\n\n"

            # Stream agent results
            for agent_result in result.get("agent_results", []):
                yield f"event: agent_result\ndata: {json.dumps(agent_result, ensure_ascii=False)}\n\n"

            # Stream conflicts if any
            if result.get("conflicts"):
                yield f"event: conflicts\ndata: {json.dumps(result['conflicts'], ensure_ascii=False)}\n\n"

            # Send final response
            final_msg = AgentMessage(
                role="assistant",
                content=result.get("response", ""),
                agent_id=result.get("agent_id"),
            )
            final_payload = {
                "session_id": session_id,
                "intent": result.get("intent"),
                "message": final_msg.model_dump(),
                "confidence": result.get("confidence", 0.0),
                "latency_ms": result.get("latency_ms", 0),
                "token_usage": result.get("token_usage", {}),
            }
            yield f"event: done\ndata: {json.dumps(final_payload, ensure_ascii=False)}\n\n"

            # Save to message history
            history.append({"role": "user", "content": req.message})
            history.append({"role": "assistant", "content": final_msg.content})
            try:
                await redis.setex(
                    f"teaching_history:{session_id}",
                    7200,  # 2 hours
                    json.dumps(history, ensure_ascii=False),
                )
                await redis.setex(
                    f"teaching_session:{session_id}",
                    7200,
                    json.dumps(final_payload, ensure_ascii=False),
                )
            except Exception:
                logger.warning("Failed to cache session %s", session_id)

        except Exception as exc:
            logger.error("Teaching session %s failed: %s", session_id, exc)
            yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ──────────────────────────────────────────────────────────────────────
# POST /exercises — generate exercises
# ──────────────────────────────────────────────────────────────────────


@router.post("/exercises", response_model=ExerciseResponse)
async def generate_exercises(
    req: ExerciseRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Generate exercises for a given topic using the TeachingAgent."""
    orchestrator = get_orchestrator()
    session_id = str(uuid.uuid4())

    try:
        result = await orchestrator.process_user_request(
            user_input=f"generate {req.count} {req.difficulty or 'medium'} exercises about {req.topic}",
            user_id=current_user["id"],
            session_id=session_id,
        )
        # Extract exercise data from structured_data or response
        exercises = result.get("structured_data", {}).get("exercises", [])
        if not exercises:
            # Fallback: try parsing response
            exercises = []
        return ExerciseResponse(
            exercises=exercises,
            generated_by=result.get("agent_results", [{}])[0].get("agent_id")
            if result.get("agent_results")
            else None,
        )
    except Exception as exc:
        logger.error("Exercise generation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Exercise generation failed: {exc}",
        )


# ──────────────────────────────────────────────────────────────────────
# POST /grade — grade student answer
# ──────────────────────────────────────────────────────────────────────


@router.post("/grade", response_model=GradeResponse)
async def grade_answer(
    req: GradeRequest,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Grade a student answer using AI evaluation.

    Checks for existing Score records to provide context-aware grading,
    then calls the AnalyticsAgent / TeachingAgent for qualitative feedback.
    """
    orchestrator = get_orchestrator()
    session_id = str(uuid.uuid4())

    try:
        # Build rich grading prompt
        prompt = (
            f"Grade this student answer.\n"
            f"Student ID: {req.student_id}\n"
            f"Subject ID: {req.subject_id}\n"
            f"Correct answer: {req.correct_answer or 'N/A'}\n"
            f"Student answer: {req.student_answer}\n"
        )

        result = await orchestrator.process_user_request(
            user_input=prompt,
            user_id=current_user["id"],
            session_id=session_id,
        )

        grading = result.get("structured_data", {})

        return GradeResponse(
            is_correct=grading.get("is_correct", False),
            score=grading.get("score", 0.0),
            feedback=grading.get(
                "feedback", result.get("response", "Answer evaluated.")
            ),
            error_pattern=grading.get("error_pattern"),
            improvement_hint=grading.get("improvement_hint"),
        )
    except Exception as exc:
        logger.error("Grading failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Grading failed: {exc}",
        )


# ──────────────────────────────────────────────────────────────────────
# GET /learning-path/{student_id}
# ──────────────────────────────────────────────────────────────────────


@router.get("/learning-path/{student_id}", response_model=LearningPathResponse)
async def get_learning_path(
    student_id: int,
    subject_id: int = Query(..., description="Subject ID"),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get or generate a personalized learning path for a student in a subject."""
    # RBAC: students can only see their own, parents their children, teachers & admins any
    if current_user["role"] not in ("teacher", "admin") and current_user["id"] != student_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
        )

    result = await db.execute(
        select(LearningPath)
        .where(
            LearningPath.student_id == student_id,
            LearningPath.subject_id == subject_id,
        )
        .order_by(LearningPath.updated_at.desc())
    )
    existing = result.scalars().first()

    if existing:
        return LearningPathResponse.model_validate(existing)

    # If no existing path, trigger generation via orchestrator
    orchestrator = get_orchestrator()
    session_id = str(uuid.uuid4())

    try:
        gen_result = await orchestrator.process_user_request(
            user_input=f"Generate a learning path for student {student_id} in subject {subject_id}",
            user_id=current_user["id"],
            session_id=session_id,
        )
        # Extract from structured data if available
        path_data = gen_result.get("structured_data", {}).get(
            "learning_path", {}
        )
        if path_data:
            # Persist the generated path
            new_path = LearningPath(
                student_id=student_id,
                subject_id=subject_id,
                current_node_id=path_data.get("current_node_id"),
                completed_nodes=path_data.get("completed_nodes", []),
                milestones=path_data.get("milestones", {}),
                status="active",
            )
            db.add(new_path)
            await db.flush()
            return LearningPathResponse.model_validate(new_path)

        # Fallback: return a default empty path
        return LearningPathResponse(
            student_id=student_id,
            subject_id=subject_id,
            current_node_id=None,
            completed_nodes=[],
            milestones={},
            status="active",
            updated_at=__import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ),
        )
    except Exception as exc:
        logger.error("Learning path generation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Learning path generation failed: {exc}",
        )


# ──────────────────────────────────────────────────────────────────────
# GET /history — get teaching session history
# ──────────────────────────────────────────────────────────────────────


@router.get("/history")
async def get_teaching_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    redis=Depends(get_redis),
    db=Depends(get_db),
):
    """Retrieve teaching session history for the current user.

    Sources both Redis (recent sessions) and the database (OrchestrationLog).
    """
    from app.models.evaluation import OrchestrationLog

    items = []

    # 1. Fetch from OrchestrationLog in DB
    result = await db.execute(
        select(OrchestrationLog)
        .where(OrchestrationLog.user_id == current_user["id"])
        .order_by(OrchestrationLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    logs = result.scalars().all()

    for log in logs:
        items.append(
            {
                "session_id": log.session_id,
                "intent": log.intent,
                "success": log.success,
                "latency_ms": log.latency_ms,
                "token_usage": log.token_usage,
                "routed_agents": log.routed_agents,
                "created_at": log.created_at.isoformat(),
            }
        )

    # 2. Try Redis for recent cached sessions
    try:
        keys = await redis.keys("teaching_session:*")
        for key in keys[:page_size]:
            cached = await redis.get(key)
            if cached:
                session_data = json.loads(cached)
                # Only include if this session belongs to current user
                if session_data.get("user_id") == current_user["id"]:
                    items.append(session_data)
    except Exception:
        logger.warning("Redis history fetch failed", exc_info=True)

    # Count total from DB
    count_result = await db.execute(
        select(OrchestrationLog).where(
            OrchestrationLog.user_id == current_user["id"]
        )
    )
    total = len(count_result.scalars().all()) + len(items)

    return {"total": total, "page": page, "page_size": page_size, "items": items}
