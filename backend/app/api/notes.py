"""Notes API routes — document upload, note CRUD, flashcard & mindmap generation."""

import json
import logging
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select, func, or_, and_

from app.core.database import get_db
from app.core.redis_client import get_redis
from app.api.deps import get_current_user, require_role
from app.models.user import User
from app.models.note import Note
from app.schemas.notes import NoteCreate, NoteResponse, NoteSearchQuery, NoteSearchResult

logger = logging.getLogger(__name__)

router = APIRouter()


# ──────────────────────────────────────────────────────────────────────
# Helper: build note filter query
# ──────────────────────────────────────────────────────────────────────


def _build_note_filters(
    query_base,
    user_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    tags: Optional[List[str]] = None,
    search_text: Optional[str] = None,
):
    """Apply common note filters to a query."""
    if user_id is not None:
        query_base = query_base.where(Note.user_id == user_id)
    if subject_id is not None:
        query_base = query_base.where(Note.subject_id == subject_id)
    if tags:
        query_base = query_base.where(Note.tags.contain(tags))
    if search_text:
        query_base = query_base.where(
            or_(
                Note.title.ilike(f"%{search_text}%"),
                Note.source_doc.ilike(f"%{search_text}%"),
            )
        )
    return query_base


# ──────────────────────────────────────────────────────────────────────
# POST /upload — upload document, trigger parsing pipeline
# ──────────────────────────────────────────────────────────────────────


@router.post("/upload", response_model=NoteResponse, status_code=status.HTTP_201_CREATED)
async def upload_note(
    file: UploadFile = File(...),
    title: str = Form(...),
    subject_id: Optional[int] = Form(None),
    tags: Optional[str] = Form(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Upload a document file, parse it, and create a structured note entry.

    Supported formats: .txt, .md, .pdf stubs.  The content is read from the
    uploaded file, and a simple JSONB representation is created.  In production
    this would trigger the full DocParser pipeline.
    """
    # Validate file type
    allowed_extensions = {".txt", ".md", ".pdf", ".docx"}
    ext = file.filename.rsplit(".", 1)[-1].lower() if file.filename and "." in file.filename else ""
    if f".{ext}" not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type: .{ext}. Allowed: {allowed_extensions}",
        )

    # Read file content
    try:
        raw_content = await file.read()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to read file: {exc}",
        )

    # Parse tags
    tag_list = None
    if tags:
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    # Build structured content
    content_dict = {
        "raw_text": raw_content[:10000].decode("utf-8", errors="replace"),
        "source_filename": file.filename,
        "file_size_bytes": len(raw_content),
        "file_type": ext,
    }

    note = Note(
        user_id=current_user["id"],
        subject_id=subject_id,
        title=title,
        content=content_dict,
        source_doc=raw_content[:10000].decode("utf-8", errors="replace"),
        tags=tag_list,
        difficulty_level=None,
    )
    db.add(note)
    await db.flush()
    await db.refresh(note)

    logger.info("Note uploaded: id=%d, title=%s, user=%d", note.id, note.title, current_user["id"])
    return NoteResponse.model_validate(note)


# ──────────────────────────────────────────────────────────────────────
# GET / — list notes (with pagination, filters)
# ──────────────────────────────────────────────────────────────────────


@router.get("/", response_model=NoteSearchResult)
async def list_notes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user_id: Optional[int] = Query(None),
    subject_id: Optional[int] = Query(None),
    tag: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """List notes with pagination and optional filters.

    Students see only their own notes. Teachers can see student notes.
    Admins see everything.
    """
    # Enforce visibility rules
    query_user_id = user_id
    if current_user["role"] == "student":
        query_user_id = current_user["id"]
    elif current_user["role"] == "parent":
        if user_id and user_id != current_user["id"]:
            query_user_id = user_id
        else:
            query_user_id = None  # parents need child list; admins manage that

    tags = [tag] if tag else None

    # Count
    count_query = select(func.count()).select_from(Note)
    count_query = _build_note_filters(count_query, query_user_id, subject_id, tags, search)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Fetch
    fetch_query = select(Note).order_by(Note.updated_at.desc())
    fetch_query = _build_note_filters(fetch_query, query_user_id, subject_id, tags, search)
    fetch_query = fetch_query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(fetch_query)
    notes = result.scalars().all()

    return NoteSearchResult(
        total=total,
        page=page,
        page_size=page_size,
        items=[NoteResponse.model_validate(n) for n in notes],
    )


# ──────────────────────────────────────────────────────────────────────
# GET /{id} — get structured note detail
# ──────────────────────────────────────────────────────────────────────


@router.get("/{note_id}", response_model=NoteResponse)
async def get_note(
    note_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Get detailed note by ID."""
    result = await db.execute(select(Note).where(Note.id == note_id))
    note = result.scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    # RBAC: students can only view their own notes
    if current_user["role"] == "student" and note.user_id != current_user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    return NoteResponse.model_validate(note)


# ──────────────────────────────────────────────────────────────────────
# PUT /{id} — update note
# ──────────────────────────────────────────────────────────────────────


@router.put("/{note_id}", response_model=NoteResponse)
async def update_note(
    note_id: int,
    title: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    content: Optional[str] = Form(None),
    difficulty_level: Optional[str] = Form(None),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Update a note's metadata and/or content."""
    result = await db.execute(select(Note).where(Note.id == note_id))
    note = result.scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    if current_user["role"] == "student" and note.user_id != current_user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    if title is not None:
        note.title = title
    if tags is not None:
        note.tags = [t.strip() for t in tags.split(",") if t.strip()]
    if content is not None:
        try:
            import json

            note.content = json.loads(content)
        except (json.JSONDecodeError, Exception):
            note.content = {"text": content}
    if difficulty_level is not None:
        note.difficulty_level = difficulty_level

    note.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await db.refresh(note)

    return NoteResponse.model_validate(note)


# ──────────────────────────────────────────────────────────────────────
# DELETE /{id} — soft delete note
# ──────────────────────────────────────────────────────────────────────


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(
    note_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Soft-delete a note."""
    result = await db.execute(select(Note).where(Note.id == note_id))
    note = result.scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    if current_user["role"] == "student" and note.user_id != current_user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    # Notes don't have is_deleted — hard delete with owner check
    if current_user["role"] in ("admin", "teacher") or note.user_id == current_user["id"]:
        await db.delete(note)
        await db.flush()
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")


# ──────────────────────────────────────────────────────────────────────
# POST /{id}/flashcards — generate flashcards
# ──────────────────────────────────────────────────────────────────────


@router.post("/{note_id}/flashcards")
async def generate_flashcards(
    note_id: int,
    count: int = Query(10, ge=1, le=50),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Generate flashcards from a note using the NotetakingAgent / LLM."""
    result = await db.execute(select(Note).where(Note.id == note_id))
    note = result.scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    try:
        from app.orchestrator.agent import MetaOrchestrator

        orchestrator = MetaOrchestrator()
        gen_result = await orchestrator.process_user_request(
            user_input=f"Generate {count} flashcards from this content: {json.dumps(note.content, ensure_ascii=False)}",
            user_id=current_user["id"],
            session_id=str(__import__("uuid").uuid4()),
        )
        flashcards = gen_result.get("structured_data", {}).get("flashcards", [])
        return {
            "note_id": note_id,
            "flashcards": flashcards,
            "count": len(flashcards),
        }
    except ImportError:
        # Fallback: return stub flashcards
        stub_cards = [
            {"front": f"Key concept from '{note.title}'", "back": str(note.content.get("text", ""))[:200],
             "topic_tag": t}
            for t in (note.tags or ["general"])[:count]
        ]
        return {"note_id": note_id, "flashcards": stub_cards, "count": len(stub_cards)}


# ──────────────────────────────────────────────────────────────────────
# POST /{id}/mindmap — generate mindmap data
# ──────────────────────────────────────────────────────────────────────


@router.post("/{note_id}/mindmap")
async def generate_mindmap(
    note_id: int,
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Generate a mindmap tree structure from a note's content."""
    result = await db.execute(select(Note).where(Note.id == note_id))
    note = result.scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")

    try:
        from app.orchestrator.agent import MetaOrchestrator

        orchestrator = MetaOrchestrator()
        gen_result = await orchestrator.process_user_request(
            user_input=f"Generate a mindmap from this content titled '{note.title}': {json.dumps(note.content, ensure_ascii=False)}",
            user_id=current_user["id"],
            session_id=str(__import__("uuid").uuid4()),
        )
        mindmap = gen_result.get("structured_data", {}).get("mindmap")
        if mindmap:
            return mindmap
    except ImportError:
        pass

    # Fallback stub mindmap
    return {
        "root": {
            "id": "root",
            "label": note.title,
            "children": [
                {
                    "id": "child-1",
                    "label": "Key Concepts",
                    "children": [
                        {"id": "gc-1", "label": tag} for tag in (note.tags or ["concept"])[:3]
                    ],
                },
            ],
        },
        "subject_id": note.subject_id,
        "topic": note.title,
    }


# ──────────────────────────────────────────────────────────────────────
# GET /search — hybrid search (full-text + vector, if available)
# ──────────────────────────────────────────────────────────────────────


@router.get("/search", response_model=NoteSearchResult)
async def search_notes(
    query: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
    db=Depends(get_db),
):
    """Hybrid search over notes. Currently uses SQL ILIKE + tag matching.

    In production this would integrate the retrieval pipeline (vector search,
    BM25, RRF fusion) defined in app.retrieval.
    """
    # Determine visibility scope
    query_user_id = None
    if current_user["role"] == "student":
        query_user_id = current_user["id"]

    # Count
    count_query = select(func.count()).select_from(Note)
    if query_user_id is not None:
        count_query = count_query.where(Note.user_id == query_user_id)
    count_query = count_query.where(
        or_(
            Note.title.ilike(f"%{query}%"),
            Note.source_doc.ilike(f"%{query}%"),
        )
    )
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Fetch
    fetch_query = select(Note).order_by(Note.updated_at.desc())
    if query_user_id is not None:
        fetch_query = fetch_query.where(Note.user_id == query_user_id)
    fetch_query = fetch_query.where(
        or_(
            Note.title.ilike(f"%{query}%"),
            Note.source_doc.ilike(f"%{query}%"),
        )
    )
    fetch_query = fetch_query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(fetch_query)
    notes = result.scalars().all()

    return NoteSearchResult(
        total=total,
        page=page,
        page_size=page_size,
        items=[NoteResponse.model_validate(n) for n in notes],
    )


