"""Notetaking Agent — document parsing, note structuring, review generation,
knowledge retrieval."""
from __future__ import annotations

from typing import Any

from openai import AsyncOpenAI

from app.agents.base import BaseAgent, TaskEnvelope
from app.agents.notetaking.tools import NOTETAKING_TOOLS
from app.agents.notetaking.doc_parser import DocParser
from app.agents.notetaking.note_structurer import NoteStructurer
from app.agents.notetaking.review_generator import ReviewGenerator
from app.agents.notetaking.knowledge_retriever import KnowledgeRetriever
from app.core.config import settings


class NotetakingAgent(BaseAgent):
    """Notetaking Agent with 4 core skill domains:

    1. doc_parsing       — parse documents (PDF, DOCX, MD, images/OCR)
    2. note_structuring  — extract knowledge points, identify difficulties,
                           generate exercises, create structured outlines
    3. review_generation — create flashcards, mindmaps, summaries, quizzes
    4. knowledge_retrieval — hybrid search, GraphRAG, cross-note linking
    """

    # ------------------------------------------------------------------
    # Skill ID constants
    # ------------------------------------------------------------------
    SKILL_DOC_PARSING: str = "doc_parsing"
    SKILL_NOTE_STRUCTURING: str = "note_structuring"
    SKILL_REVIEW_GENERATION: str = "review_generation"
    SKILL_KNOWLEDGE_RETRIEVAL: str = "knowledge_retrieval"

    # ------------------------------------------------------------------
    # Intent-to-skill routing map
    # ------------------------------------------------------------------
    INTENT_SKILL_MAP: dict[str, str] = {
        "parse_document": "doc_parsing",
        "parse": "doc_parsing",
        "ocr": "doc_parsing",
        "extract_knowledge": "note_structuring",
        "extract_knowledge_points": "note_structuring",
        "structure_note": "note_structuring",
        "structure_notes": "note_structuring",
        "structure": "note_structuring",
        "identify_difficulties": "note_structuring",
        "generate_exercises": "note_structuring",
        "generate_review": "review_generation",
        "generate_flashcards": "review_generation",
        "create_flashcards": "review_generation",
        "build_mindmap": "review_generation",
        "create_mindmap": "review_generation",
        "summarize_chapter": "review_generation",
        "summarize": "review_generation",
        "generate_quiz": "review_generation",
        "create_quiz": "review_generation",
        "search_knowledge": "knowledge_retrieval",
        "hybrid_search": "knowledge_retrieval",
        "search": "knowledge_retrieval",
        "link_notes": "knowledge_retrieval",
        "cross_note_link": "knowledge_retrieval",
        "graph_rag": "knowledge_retrieval",
        "graph_rag_search": "knowledge_retrieval",
    }

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def __init__(self) -> None:
        super().__init__("notetaking-agent", "Notetaking Agent", "notetaking")
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )
        self.doc_parser = DocParser()
        self.note_structurer = NoteStructurer()
        self.review_gen = ReviewGenerator()
        self.knowledge_retriever = KnowledgeRetriever()
        self.register_tools(NOTETAKING_TOOLS)
        self._register_skills()

    def _register_skills(self) -> None:
        """Register all skill handlers."""
        self.register_skill(self.SKILL_DOC_PARSING, self._skill_doc_parsing)
        self.register_skill(self.SKILL_NOTE_STRUCTURING, self._skill_note_structuring)
        self.register_skill(self.SKILL_REVIEW_GENERATION, self._skill_review_generation)
        self.register_skill(self.SKILL_KNOWLEDGE_RETRIEVAL, self._skill_knowledge_retrieval)

    # ------------------------------------------------------------------
    # Main execution entry point
    # ------------------------------------------------------------------

    async def execute(self, task: TaskEnvelope) -> dict[str, Any]:
        """Execute a notetaking task.

        Routes the task to the appropriate skill handler based on intent
        matching, then delegates to the corresponding helper class.

        Args:
            task: The task envelope from the orchestrator.

        Returns:
            A result dict with execution output.
        """
        intent = task.sub_task.get("intent", task.intent) if task.sub_task else task.intent
        params: dict[str, Any] = {}
        if task.sub_task:
            params.update(task.sub_task.get("params", task.sub_task))
        params.update(task.context)

        # Try intent-based routing
        intent_lower = intent.lower() if intent else ""
        skill_id = self._resolve_skill(intent_lower, task)
        if skill_id:
            try:
                result = await self.invoke_skill(skill_id, params)
                return result
            except ValueError:
                pass

        # Fallback: use the first skill listed in the task envelope
        if task.skills:
            try:
                result = await self.invoke_skill(task.skills[0], params)
                return result
            except ValueError:
                pass

        # Last resort: try note structuring with any content available
        content = params.get("content", params.get("text", ""))
        if content:
            result = await self._skill_note_structuring(params)
            return result

        return {
            "error": "No matching skill found",
            "intent": intent,
            "available_skills": list(self.skills.keys()),
        }

    def _resolve_skill(self, intent: str, task: TaskEnvelope) -> str | None:
        """Resolve a skill ID from the intent string.

        Checks the explicit intent-skill map first, then scans the intent
        and sub_task fields for keyword matches.
        """
        # Direct map lookup
        if intent in self.INTENT_SKILL_MAP:
            return self.INTENT_SKILL_MAP[intent]

        # Substring matching in intent
        for key, skill_id in self.INTENT_SKILL_MAP.items():
            if key in intent:
                return skill_id

        # Check sub_task content for keyword hints
        if task.sub_task:
            sub_task_str = str(task.sub_task).lower()
            for key, skill_id in self.INTENT_SKILL_MAP.items():
                if key in sub_task_str:
                    return skill_id

        return None

    # ------------------------------------------------------------------
    # Skill: Document Parsing
    # ------------------------------------------------------------------

    async def _skill_doc_parsing(self, params: dict[str, Any]) -> dict[str, Any]:
        """Parse a document from a file path.

        Expects params: file_path, file_type (optional).
        Derives file_type from extension if not provided.

        Returns: {parsed_content: dict, file_type: str, ...}
        """
        file_path = str(params.get("file_path", ""))
        file_type = str(params.get("file_type", ""))

        if not file_path:
            return {"error": "file_path is required for document parsing"}

        if not file_type and file_path:
            if "." in file_path:
                file_type = file_path.rsplit(".", 1)[-1]
            else:
                file_type = "txt"

        try:
            parsed = await self.doc_parser.parse(file_path, file_type)
            return {
                "parsed_content": parsed,
                "file_type": file_type,
                "file_path": file_path,
            }
        except FileNotFoundError:
            return {
                "error": f"File not found: {file_path}",
                "file_path": file_path,
            }
        except Exception as exc:
            return {
                "error": f"Document parsing failed: {exc}",
                "file_path": file_path,
                "file_type": file_type,
            }

    # ------------------------------------------------------------------
    # Skill: Note Structuring
    # ------------------------------------------------------------------

    async def _skill_note_structuring(self, params: dict[str, Any]) -> dict[str, Any]:
        """Structure raw content into organized notes.

        Expects params: content (str or dict), subject (str).

        Returns structured note dict with knowledge_points, difficulties,
        exercises, summary, and outline.
        """
        content = params.get("content", params.get("parsed_content", ""))
        subject = str(params.get("subject", "general"))

        # Normalize content to string
        if isinstance(content, dict):
            content = content.get("text", content.get("summary", str(content)))
        content_str = str(content) if content else ""

        if not content_str or not content_str.strip():
            return {
                "error": "No content provided for note structuring",
                "subject": subject,
            }

        try:
            result = await self.note_structurer.structure_note(content_str, subject)
            return result
        except Exception as exc:
            return {
                "error": f"Note structuring failed: {exc}",
                "subject": subject,
            }

    # ------------------------------------------------------------------
    # Skill: Review Generation
    # ------------------------------------------------------------------

    async def _skill_review_generation(self, params: dict[str, Any]) -> dict[str, Any]:
        """Generate review materials (flashcards, mindmaps, summaries, quizzes).

        Expects params: note_content (dict), type (str: "all", "flashcards",
        "mindmap", "summary", "quiz").

        Returns dict with requested review material types.
        """
        note_content = params.get("note_content", params)
        if isinstance(note_content, str):
            note_content = {"text": note_content}
        elif not isinstance(note_content, dict):
            note_content = {"text": str(note_content)}

        review_type = str(params.get("type", "all")).lower()
        result: dict[str, Any] = {}

        try:
            if review_type in ("all", "flashcards"):
                result["flashcards"] = await self.review_gen.create_flashcards(note_content)

            if review_type in ("all", "mindmap"):
                result["mindmap"] = await self.review_gen.build_mindmap(note_content)

            if review_type in ("all", "summary"):
                notes = [note_content]
                # If there are multiple notes passed, use them all
                if params.get("notes") and isinstance(params.get("notes"), list):
                    notes = params["notes"]
                result["summary"] = await self.review_gen.summarize_chapter(notes)

            if review_type in ("all", "quiz"):
                count = int(params.get("count", 5))
                result["quiz"] = await self.review_gen.generate_quiz(note_content, count)

            if not result:
                result["error"] = f"Unknown review type: {review_type}"

            return result
        except Exception as exc:
            return {
                "error": f"Review generation failed: {exc}",
                "type": review_type,
            }

    # ------------------------------------------------------------------
    # Skill: Knowledge Retrieval
    # ------------------------------------------------------------------

    async def _skill_knowledge_retrieval(self, params: dict[str, Any]) -> dict[str, Any]:
        """Retrieve and link knowledge across notes.

        Expects params: query (str), note_id (int), filters (dict),
        entities (list[str]).

        Returns dict with search_results, linked_notes, graph_results based
        on available inputs.
        """
        query = str(params.get("query", ""))
        note_id = params.get("note_id", 0)
        filters = params.get("filters", None)
        entities = params.get("entities", None)

        result: dict[str, Any] = {}

        try:
            if query:
                result["search_results"] = await self.knowledge_retriever.hybrid_search(
                    query, filters
                )

            if note_id:
                try:
                    note_id_int = int(note_id)
                except (ValueError, TypeError):
                    note_id_int = 0
                if note_id_int > 0:
                    result["linked_notes"] = await self.knowledge_retriever.cross_note_link(
                        note_id_int
                    )

            if query and entities:
                result["graph_results"] = await self.knowledge_retriever.graph_rag_search(
                    query, entities
                )
            elif query:
                # Try GraphRAG with auto-extracted entities from search results
                search_results = result.get("search_results", [])
                if search_results:
                    auto_entities = self._extract_entities_from_search_results(search_results)
                    if auto_entities:
                        result["graph_results"] = (
                            await self.knowledge_retriever.graph_rag_search(
                                query, auto_entities
                            )
                        )

            if not result:
                result["message"] = "No search query or note_id provided"

            return result
        except Exception as exc:
            return {
                "error": f"Knowledge retrieval failed: {exc}",
            }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_entities_from_search_results(
        search_results: list[dict[str, Any]],
    ) -> list[str]:
        """Extract potential entity names from search result titles and snippets."""
        import re

        entities: set[str] = set()
        for item in search_results[:10]:
            title = str(item.get("title", ""))
            snippet = str(item.get("content_snippet", ""))
            combined = f"{title} {snippet}"

            # Chinese phrases
            cn = re.findall(r"[一-鿿]{2,6}", combined)
            for phrase in cn:
                if len(phrase) >= 2:
                    entities.add(phrase)

            # English words
            en = re.findall(r"[A-Z][a-zA-Z]{2,}", combined)
            for term in en:
                entities.add(term)

            tags = item.get("tags", [])
            if isinstance(tags, list):
                for tag in tags:
                    if isinstance(tag, str):
                        entities.add(tag)

        return list(entities)[:15]
