"""Vector Semantic Search — dense retrieval using embedding vectors.

Uses DeepSeek embedding model to encode queries and supports filtering on
metadata fields for hybrid retrieval scenarios.
"""

import time
from typing import Any

import httpx

from app.core.config import settings
from app.core.redis_client import get_redis


class VectorSearch:
    """Semantic search powered by vector embeddings with pgvector backend.

    Caches embeddings in Redis to avoid re-computing for repeated queries.
    """

    EMBEDDING_CACHE_TTL: int = 86400  # 24 hours

    def __init__(self) -> None:
        self._api_key = settings.deepseek_api_key
        self._base_url = settings.deepseek_base_url.rstrip("/")
        self._embedding_model = settings.deepseek_embedding_model

    # ------------------------------------------------------------------
    # Embedding
    # ------------------------------------------------------------------
    async def get_embedding(self, text: str) -> list[float]:
        """Compute the embedding vector for a text string using DeepSeek.

        Results are cached in Redis by hash of the text.
        """
        import hashlib

        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        cache_key = f"embedding_cache:{text_hash}"

        # Try cache
        r = await get_redis()
        import json

        cached = await r.get(cache_key)
        if cached:
            return json.loads(cached)

        # Compute via API
        url = f"{self._base_url}/v1/embeddings"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._embedding_model,
            "input": text,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            embedding = data["data"][0]["embedding"]

        # Cache result
        await r.setex(
            cache_key,
            self.EMBEDDING_CACHE_TTL,
            json.dumps(embedding),
        )

        return embedding

    async def get_embeddings_batch(
        self, texts: list[str]
    ) -> list[list[float]]:
        """Compute embeddings for multiple texts in one API call."""
        if not texts:
            return []

        # Deduplicate and check cache
        import hashlib
        import json

        r = await get_redis()
        results: list[list[float] | None] = [None] * len(texts)
        uncached_indices: list[int] = []
        uncached_texts: list[str] = []

        for i, text in enumerate(texts):
            text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
            cache_key = f"embedding_cache:{text_hash}"
            cached = await r.get(cache_key)
            if cached:
                results[i] = json.loads(cached)
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)

        if uncached_texts:
            url = f"{self._base_url}/v1/embeddings"
            headers = {
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": self._embedding_model,
                "input": uncached_texts,
            }

            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
                embeddings = [item["embedding"] for item in data["data"]]

            for idx, embedding in zip(uncached_indices, embeddings):
                results[idx] = embedding
                text_hash = hashlib.sha256(
                    texts[idx].encode("utf-8")
                ).hexdigest()
                cache_key = f"embedding_cache:{text_hash}"
                await r.setex(
                    cache_key,
                    self.EMBEDDING_CACHE_TTL,
                    json.dumps(embedding),
                )

        return [emb for emb in results]  # type: ignore[misc]

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    async def search(
        self,
        query_embedding: list[float],
        k: int = 20,
        filter: dict | None = None,
    ) -> list[dict]:
        """Search for documents by vector similarity using pgvector.

        Args:
            query_embedding: the embedding vector to compare against
            k: number of top results to return
            filter: optional metadata filter dict (e.g. {"subject": "math"})

        Returns:
            [{doc_id, score, content, metadata, ...}, ...]
        """
        from sqlalchemy import text
        from app.core.database import get_db
        from sqlalchemy.ext.asyncio import AsyncSession

        db: AsyncSession
        async for db in get_db():
            conditions = ["embedding IS NOT NULL"]
            params: dict[str, Any] = {"emb": query_embedding, "k": k}

            if filter:
                for field, value in filter.items():
                    param_name = f"f_{field}"
                    conditions.append(f"metadata->>'{field}' = :{param_name}")
                    params[param_name] = value

            where_clause = " AND ".join(conditions)
            stmt = text(f"""
                SELECT doc_id, content, metadata,
                       1 - (embedding <=> :emb) AS score
                  FROM vector_documents
                 WHERE {where_clause}
                 ORDER BY embedding <=> :emb
                 LIMIT :k
            """)
            result = await db.execute(stmt, params)
            rows = result.fetchall()

            import json

            results: list[dict] = []
            for row in rows:
                results.append({
                    "doc_id": row.doc_id,
                    "content": row.content,
                    "metadata": (
                        json.loads(row.metadata)
                        if isinstance(row.metadata, str)
                        else row.metadata
                    ),
                    "score": round(float(row.score), 6),
                })
            return results
        return []

    async def search_by_text(
        self,
        query_text: str,
        k: int = 20,
        filter: dict | None = None,
    ) -> list[dict]:
        """Convenience method: encode query text and search."""
        embedding = await self.get_embedding(query_text)
        return await self.search(embedding, k, filter)

    # ------------------------------------------------------------------
    # Index management
    # ------------------------------------------------------------------
    async def index_document(
        self, doc_id: str, content: str, metadata: dict | None = None
    ) -> None:
        """Index a single document with its embedding."""
        embedding = await self.get_embedding(content)

        from sqlalchemy import text
        from app.core.database import get_db
        from sqlalchemy.ext.asyncio import AsyncSession
        import json

        db: AsyncSession
        async for db in get_db():
            stmt = text("""
                INSERT INTO vector_documents (doc_id, content, embedding, metadata)
                VALUES (:did, :content, :emb, :meta)
                ON CONFLICT (doc_id) DO UPDATE SET
                    content   = EXCLUDED.content,
                    embedding = EXCLUDED.embedding,
                    metadata  = EXCLUDED.metadata
            """)
            await db.execute(
                stmt,
                {
                    "did": doc_id,
                    "content": content,
                    "emb": embedding,
                    "meta": json.dumps(metadata or {}, ensure_ascii=False),
                },
            )
            await db.commit()
            break

    async def delete_document(self, doc_id: str) -> None:
        """Remove a document from the vector index."""
        from sqlalchemy import text
        from app.core.database import get_db
        from sqlalchemy.ext.asyncio import AsyncSession

        db: AsyncSession
        async for db in get_db():
            stmt = text("DELETE FROM vector_documents WHERE doc_id = :did")
            await db.execute(stmt, {"did": doc_id})
            await db.commit()
            break
