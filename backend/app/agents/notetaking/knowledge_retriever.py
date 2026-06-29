"""Knowledge Retriever — hybrid search, GraphRAG, and cross-note linking."""
from __future__ import annotations

import asyncio
import re
from collections import Counter
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.neo4j_client import neo4j_manager


class KnowledgeRetriever:
    """Retrieves knowledge across notes using hybrid search (keyword + vector),
    GraphRAG via Neo4j, and cross-note similarity linking.
    """

    MAX_KEYWORD_RESULTS: int = 30
    MAX_VECTOR_RESULTS: int = 20
    MAX_HYBRID_RESULTS: int = 20
    DEFAULT_SEARCH_SCORE: float = 0.6

    def __init__(self) -> None:
        self._api_key: str = settings.deepseek_api_key
        self._base_url: str = settings.deepseek_base_url.rstrip("/")
        self._chat_model: str = settings.deepseek_chat_model

    # ------------------------------------------------------------------
    # Hybrid Search
    # ------------------------------------------------------------------

    async def hybrid_search(
        self, query: str, filters: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Hybrid search combining keyword matching on note content with vector
        similarity where available.

        Falls back to keyword-only search on the notes table if vector search
        is unavailable.

        Args:
            query: Search query string.
            filters: Optional filters dict (e.g. {"subject_id": 1, "tags": ["math"],
                     "difficulty": "medium"}).

        Returns list of dicts with keys:
            note_id, title, content_snippet, score, relevance_reason.
        """
        if not query or not query.strip():
            return []

        filters = filters or {}

        # Run keyword and vector searches concurrently
        keyword_task = asyncio.create_task(
            self._keyword_search(query, filters)
        )

        vector_task = asyncio.create_task(
            self._vector_search(query, filters)
        )

        keyword_results = await keyword_task
        vector_results = await vector_task

        # Merge and rank results
        merged = self._merge_search_results(keyword_results, vector_results, query)
        return merged[: self.MAX_HYBRID_RESULTS]

    async def _keyword_search(
        self, query: str, filters: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Search notes table by title/content ILIKE match."""
        results: list[dict[str, Any]] = []

        try:
            db: AsyncSession
            async for db in get_db():
                conditions = ["(n.title ILIKE :q OR n.content::text ILIKE :q)"]
                params: dict[str, Any] = {"q": f"%{query}%"}

                if filters.get("subject_id"):
                    conditions.append("n.subject_id = :subject_id")
                    params["subject_id"] = filters["subject_id"]

                if filters.get("difficulty"):
                    conditions.append("n.difficulty_level = :difficulty")
                    params["difficulty"] = filters["difficulty"]

                if filters.get("user_id"):
                    conditions.append("n.user_id = :user_id")
                    params["user_id"] = filters["user_id"]

                where_clause = " AND ".join(conditions)

                # For tag filtering, we handle separately
                tags = filters.get("tags")
                if tags and isinstance(tags, list) and len(tags) > 0:
                    tag_conditions = []
                    for i, tag in enumerate(tags):
                        param_name = f"tag_{i}"
                        tag_conditions.append(f":{param_name} = ANY(n.tags)")
                        params[param_name] = tag
                    where_clause += " AND (" + " OR ".join(tag_conditions) + ")"

                stmt = text(f"""
                    SELECT n.id, n.title, n.content, n.tags, n.difficulty_level,
                           n.subject_id, n.created_at
                    FROM notes n
                    WHERE {where_clause}
                    ORDER BY
                        CASE
                            WHEN n.title ILIKE :exact_q THEN 1
                            WHEN n.title ILIKE :q THEN 2
                            ELSE 3
                        END,
                        n.updated_at DESC
                    LIMIT :limit
                """)
                params["exact_q"] = f"%{query}%"  # same as q but used for ordering
                params["limit"] = self.MAX_KEYWORD_RESULTS

                result = await db.execute(stmt, params)
                rows = result.fetchall()

                for row in rows:
                    content_val = row.content or {}
                    if isinstance(content_val, dict):
                        snippet = content_val.get("summary", content_val.get("text", str(content_val)))
                    else:
                        snippet = str(content_val)

                    # Compute simple relevance score based on query term frequency
                    score = self._compute_keyword_score(snippet, row.title or "", query)

                    results.append({
                        "note_id": row.id,
                        "title": row.title or "",
                        "content_snippet": (
                            snippet[:300] if isinstance(snippet, str) else str(snippet)[:300]
                        ),
                        "score": score,
                        "relevance_reason": self._describe_match(snippet, row.title, query),
                        "tags": row.tags or [],
                        "difficulty": row.difficulty_level or "",
                        "subject_id": row.subject_id,
                    })
                await db.commit()
                break
        except Exception:
            pass

        return results

    async def _vector_search(
        self, query: str, filters: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Attempt vector similarity search. Returns empty list if unavailable."""
        try:
            from app.retrieval.vector_search import VectorSearch

            vs = VectorSearch()
            vec_results = await vs.search_by_text(
                query, k=self.MAX_VECTOR_RESULTS, filter=filters
            )
            # Transform to common format
            transformed: list[dict[str, Any]] = []
            for r in vec_results:
                transformed.append({
                    "note_id": r.get("doc_id", r.get("note_id", 0)),
                    "title": r.get("metadata", {}).get("title", ""),
                    "content_snippet": (r.get("content", "") or "")[:300],
                    "score": float(r.get("score", 0.5)),
                    "relevance_reason": "语义相似匹配",
                    "tags": r.get("metadata", {}).get("tags", []),
                    "difficulty": r.get("metadata", {}).get("difficulty", ""),
                    "subject_id": r.get("metadata", {}).get("subject_id"),
                })
            return transformed
        except (ImportError, Exception):
            return []

    def _merge_search_results(
        self,
        keyword_results: list[dict[str, Any]],
        vector_results: list[dict[str, Any]],
        query: str,
    ) -> list[dict[str, Any]]:
        """Merge keyword and vector results, deduplicating by note_id, using
        weighted score combination.

        Uses Reciprocal Rank Fusion (RRF) style blending.
        """
        merged: dict[int, dict[str, Any]] = {}

        # Add keyword results with rank boost
        for rank, item in enumerate(keyword_results):
            note_id = item.get("note_id")
            if note_id is None:
                continue
            # RRF-style score: 1 / (k + rank)
            rrf_score = 1.0 / (60.0 + rank + 1)
            item["score"] = round(
                item.get("score", self.DEFAULT_SEARCH_SCORE) * 0.6 + rrf_score * 0.4, 6
            )
            item["match_type"] = "keyword"
            merged[int(note_id)] = item

        # Add/update with vector results
        for rank, item in enumerate(vector_results):
            note_id = item.get("note_id")
            if note_id is None:
                continue
            rrf_score = 1.0 / (60.0 + rank + 1)
            if int(note_id) in merged:
                existing = merged[int(note_id)]
                existing["score"] = round(
                    existing["score"] + item.get("score", 0.5) * 0.4 + rrf_score * 0.2, 6
                )
                existing["match_type"] = "hybrid"
                existing["relevance_reason"] = (
                    str(existing.get("relevance_reason", "")) + " + 语义相似匹配"
                )
            else:
                item["score"] = round(
                    item.get("score", self.DEFAULT_SEARCH_SCORE) * 0.6 + rrf_score * 0.4, 6
                )
                item["match_type"] = "vector"
                merged[int(note_id)] = item

        # Sort by score descending
        sorted_results = sorted(
            merged.values(), key=lambda x: x.get("score", 0), reverse=True
        )
        return sorted_results

    def _compute_keyword_score(self, content: str, title: str, query: str) -> float:
        """Compute a simple keyword match score."""
        score = 0.0
        query_lower = query.lower()
        content_lower = content.lower() if content else ""
        title_lower = title.lower() if title else ""

        # Title exact match
        if query_lower in title_lower:
            score += 0.5

        # Content word frequency
        query_terms = query_lower.split()
        for term in query_terms:
            if len(term) < 2:
                continue
            count = content_lower.count(term)
            if count > 0:
                score += min(0.3, count * 0.1)

        # Chinese character matching
        cn_chars = re.findall(r"[一-鿿]+", query)
        if cn_chars:
            content_cn = "".join(re.findall(r"[一-鿿]+", content_lower))
            for char_seq in cn_chars:
                if char_seq in content_cn:
                    score += 0.2
            # Bigram overlap
            for i in range(len(cn_chars[0]) - 1):
                bigram = cn_chars[0][i : i + 2]
                if bigram in content_cn:
                    score += 0.05

        return round(min(1.0, score), 6)

    def _describe_match(self, content: str, title: str, query: str) -> str:
        """Produce a human-readable description of why this result matches."""
        reasons: list[str] = []
        query_lower = query.lower()
        if title and query_lower in title.lower():
            reasons.append("标题匹配")
        if content and query_lower in content.lower():
            reasons.append("内容关键词匹配")
        if not reasons:
            reasons.append("相关匹配")
        return " + ".join(reasons)

    # ------------------------------------------------------------------
    # GraphRAG Search
    # ------------------------------------------------------------------

    async def graph_rag_search(
        self, query: str, entities: list[str]
    ) -> list[dict[str, Any]]:
        """GraphRAG search using Neo4j knowledge graph.

        Finds entity nodes, traverses relationships, retrieves connected
        knowledge.

        Args:
            query: The original search query (for context).
            entities: List of entity names to search in the graph.

        Returns list of dicts with keys:
            entity, relationship, connected_knowledge, relevance_score.
        """
        if not entities:
            return []

        # If no entities provided, try to extract from query
        if not entities:
            entities = self._extract_entities_from_query(query)
            if not entities:
                return []

        loop = asyncio.get_running_loop()

        def _run_query() -> list[dict[str, Any]]:
            records_list: list[dict[str, Any]] = []

            try:
                with neo4j_manager.driver.session() as session:
                    cypher = """
                    UNWIND $entities AS e
                    MATCH (kp:KnowledgePoint {name: e})
                    OPTIONAL MATCH (kp)-[r]->(neighbor)
                    RETURN DISTINCT
                        kp.name AS entity,
                        type(r) AS relationship,
                        COALESCE(neighbor.name, neighbor.title, '') AS connected_knowledge,
                        properties(r) AS rel_props
                    LIMIT 100
                    """
                    result = session.run(cypher, {"entities": entities})
                    for record in result:
                        if record["entity"]:
                            records_list.append({
                                "entity": str(record["entity"]),
                                "relationship": str(record["relationship"] or "RELATED"),
                                "connected_knowledge": str(record["connected_knowledge"] or ""),
                                "rel_props": dict(record["rel_props"] or {}),
                                "relevance_score": 0.8,
                            })

                    # Also try matching by partial name (CONTAINS)
                    if len(records_list) < 5:
                        cypher2 = """
                        UNWIND $entities AS e
                        MATCH (kp:KnowledgePoint)
                        WHERE kp.name CONTAINS e
                        OPTIONAL MATCH (kp)-[r]->(neighbor)
                        RETURN DISTINCT
                            kp.name AS entity,
                            type(r) AS relationship,
                            COALESCE(neighbor.name, neighbor.title, '') AS connected_knowledge,
                            properties(r) AS rel_props
                        LIMIT 50
                        """
                        result2 = session.run(cypher2, {"entities": entities})
                        seen_entities = {r["entity"] for r in records_list}
                        for record in result2:
                            if record["entity"] and record["entity"] not in seen_entities:
                                records_list.append({
                                    "entity": str(record["entity"]),
                                    "relationship": str(record["relationship"] or "RELATED"),
                                    "connected_knowledge": str(record["connected_knowledge"] or ""),
                                    "rel_props": dict(record["rel_props"] or {}),
                                    "relevance_score": 0.6,
                                })
                                seen_entities.add(record["entity"])
            except Exception:
                pass

            return records_list

        records = await loop.run_in_executor(None, _run_query)

        # Boost score for direct entity matches with the query
        query_lower = query.lower()
        for rec in records:
            entity_str = str(rec.get("entity", "")).lower()
            if query_lower in entity_str or entity_str in query_lower:
                rec["relevance_score"] = min(1.0, rec.get("relevance_score", 0.7) + 0.2)

        # Sort by relevance score
        records.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
        return records[:30]

    def _extract_entities_from_query(self, query: str) -> list[str]:
        """Extract potential entity names from a query string."""
        if not query:
            return []

        entities: list[str] = []

        # Extract Chinese phrases (2-8 chars) as potential entity names
        cn_phrases = re.findall(r"[一-鿿]{2,8}", query)
        # Filter out common stop phrases
        cn_stops = {
            "什么", "怎么", "为什么", "如何", "请问", "帮我", "搜索",
            "查找", "查询", "关于", "一下", "这个", "那个", "哪些",
        }
        for phrase in cn_phrases:
            if phrase not in cn_stops:
                entities.append(phrase)

        # Extract English capitalized terms
        en_terms = re.findall(r"[A-Z][a-zA-Z]{2,}", query)
        entities.extend(en_terms)

        return list(set(entities))[:15]

    # ------------------------------------------------------------------
    # Cross-Note Linking
    # ------------------------------------------------------------------

    async def cross_note_link(
        self, note_id: int, threshold: float = 0.7
    ) -> list[dict[str, Any]]:
        """Find other notes related to the given note.

        Uses tag overlap (Jaccard similarity) and content keyword similarity.

        Args:
            note_id: The ID of the source note.
            threshold: Minimum similarity score (0.0-1.0) to include a result.

        Returns list of dicts with keys:
            note_id, title, similarity_score, shared_concepts.
        """
        if not note_id:
            return []

        try:
            db: AsyncSession
            async for db in get_db():
                # Fetch source note
                stmt = text("""
                    SELECT id, title, content, tags, difficulty_level, subject_id
                    FROM notes WHERE id = :nid
                """)
                result = await db.execute(stmt, {"nid": note_id})
                source_row = result.fetchone()
                if not source_row:
                    await db.commit()
                    break

                source_tags: list[str] = list(source_row.tags or [])
                source_content = source_row.content or {}
                if isinstance(source_content, dict):
                    source_text = source_content.get("summary", source_content.get("text", ""))
                    if not source_text:
                        source_text = str(source_content)
                else:
                    source_text = str(source_content)

                # Find candidate notes (same subject or overlapping tags)
                candidates: list[dict[str, Any]] = []

                if source_tags:
                    # Find notes with overlapping tags
                    stmt2 = text("""
                        SELECT id, title, content, tags, difficulty_level, subject_id
                        FROM notes
                        WHERE id != :nid
                          AND tags && :tags
                        LIMIT 100
                    """)
                    res2 = await db.execute(stmt2, {"nid": note_id, "tags": source_tags})
                    for row in res2.fetchall():
                        candidates.append({
                            "note_id": row.id,
                            "title": row.title or "",
                            "content": row.content or {},
                            "tags": list(row.tags or []),
                            "difficulty": row.difficulty_level or "",
                            "subject_id": row.subject_id,
                        })

                # Also fetch notes from same subject
                source_subject = source_row.subject_id
                if source_subject:
                    stmt3 = text("""
                        SELECT id, title, content, tags, difficulty_level, subject_id
                        FROM notes
                        WHERE id != :nid
                          AND subject_id = :sid
                          AND id NOT IN :exclude
                        LIMIT 50
                    """)
                    exclude_ids = [c["note_id"] for c in candidates] + [note_id]
                    res3 = await db.execute(stmt3, {
                        "nid": note_id,
                        "sid": source_subject,
                        "exclude": tuple(exclude_ids) if exclude_ids else (0,),
                    })
                    for row in res3.fetchall():
                        candidates.append({
                            "note_id": row.id,
                            "title": row.title or "",
                            "content": row.content or {},
                            "tags": list(row.tags or []),
                            "difficulty": row.difficulty_level or "",
                            "subject_id": row.subject_id,
                        })

                await db.commit()
                break

            # Compute similarity scores
            linked: list[dict[str, Any]] = []
            source_tag_set = set(source_tags) if source_tags else set()

            for candidate in candidates:
                cand_tags = candidate.get("tags", [])
                cand_tag_set = set(cand_tags) if cand_tags else set()
                cand_content = candidate.get("content", {})
                if isinstance(cand_content, dict):
                    cand_text = cand_content.get("summary", cand_content.get("text", str(cand_content)))
                else:
                    cand_text = str(cand_content)

                # Jaccard similarity on tags
                tag_similarity = self._jaccard_similarity(source_tag_set, cand_tag_set)

                # Keyword overlap similarity on content
                content_similarity = self._content_overlap_similarity(
                    str(source_text), str(cand_text)
                )

                # Combined score (weighted)
                if source_tag_set and cand_tag_set:
                    combined = tag_similarity * 0.6 + content_similarity * 0.4
                else:
                    combined = content_similarity

                if combined >= threshold:
                    # Find shared concepts
                    shared = list(source_tag_set & cand_tag_set)

                    # Add content-based shared concepts
                    content_shared = self._find_shared_keywords(
                        str(source_text), str(cand_text)
                    )
                    for kw in content_shared:
                        if kw not in shared:
                            shared.append(kw)

                    linked.append({
                        "note_id": candidate["note_id"],
                        "title": candidate["title"],
                        "similarity_score": round(combined, 4),
                        "shared_concepts": shared[:10],
                        "difficulty": candidate.get("difficulty", ""),
                        "subject_id": candidate.get("subject_id"),
                    })

            # Sort by similarity descending
            linked.sort(key=lambda x: x["similarity_score"], reverse=True)
            return linked[:20]

        except Exception:
            return []

    @staticmethod
    def _jaccard_similarity(set_a: set[str], set_b: set[str]) -> float:
        """Compute Jaccard similarity between two sets."""
        if not set_a or not set_b:
            return 0.0
        intersection = set_a & set_b
        union = set_a | set_b
        if not union:
            return 0.0
        return len(intersection) / len(union)

    @staticmethod
    def _content_overlap_similarity(text_a: str, text_b: str) -> float:
        """Compute simple content similarity based on shared keywords."""
        if not text_a or not text_b:
            return 0.0

        # Extract meaningful Chinese bigrams and English words
        def extract_keywords(t: str) -> set[str]:
            keywords: set[str] = set()
            # Chinese bigrams
            cn_chars = re.findall(r"[一-鿿]+", t)
            cn_text = "".join(cn_chars)
            for i in range(len(cn_text) - 1):
                keywords.add(cn_text[i : i + 2])
            # English words
            en_words = re.findall(r"[a-zA-Z]{2,}", t.lower())
            keywords.update(en_words)
            return keywords

        kws_a = extract_keywords(text_a)
        kws_b = extract_keywords(text_b)

        if not kws_a or not kws_b:
            return 0.0

        shared = kws_a & kws_b
        return len(shared) / min(len(kws_a), len(kws_b))

    @staticmethod
    def _find_shared_keywords(text_a: str, text_b: str) -> list[str]:
        """Find shared meaningful keywords between two texts."""
        if not text_a or not text_b:
            return []

        # Extract Chinese phrases
        cn_pattern = re.compile(r"[一-鿿]{2,6}")
        cn_a = set(cn_pattern.findall(text_a))
        cn_b = set(cn_pattern.findall(text_b))
        shared = cn_a & cn_b

        # Extract English terms
        en_pattern = re.compile(r"[A-Z][a-zA-Z]{2,}")
        en_a = set(en_pattern.findall(text_a))
        en_b = set(en_pattern.findall(text_b))
        shared.update(en_a & en_b)

        # Rank by combined frequency
        freq: Counter[str] = Counter()
        for term in shared:
            freq[term] = text_a.count(term) + text_b.count(term)

        return [term for term, _ in freq.most_common(10)]
