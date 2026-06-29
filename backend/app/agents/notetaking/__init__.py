"""Notetaking Agent — document parsing, note structuring, review generation, knowledge retrieval."""
from app.agents.notetaking.agent import NotetakingAgent
from app.agents.notetaking.doc_parser import DocParser
from app.agents.notetaking.note_structurer import NoteStructurer
from app.agents.notetaking.review_generator import ReviewGenerator
from app.agents.notetaking.knowledge_retriever import KnowledgeRetriever
from app.agents.notetaking.tools import NOTETAKING_TOOLS

__all__ = [
    "NotetakingAgent",
    "DocParser",
    "NoteStructurer",
    "ReviewGenerator",
    "KnowledgeRetriever",
    "NOTETAKING_TOOLS",
]
