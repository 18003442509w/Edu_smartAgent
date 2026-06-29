"""BM25 Sparse Retrieval — Okapi BM25 lexical search.

Provides fast, vocabulary-based document retrieval without requiring
embeddings.  Suitable as the lexical (sparse) leg of hybrid retrieval.
"""

import math
import re
from collections import defaultdict
from typing import Any


class BM25Search:
    """Okapi BM25 implementation for ranking documents by term frequency
    against a query.

    Parameters:
        k1: term-frequency saturation parameter (default 1.5)
        b: length-normalization parameter (default 0.75)
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b

        # Internal state
        self._docs: list[dict] = []                     # original docs
        self._doc_tokens: list[list[str]] = []          # tokenized docs
        self._doc_lengths: list[int] = []               # token count per doc
        self._avgdl: float = 0.0                        # average doc length
        self._idf: dict[str, float] = {}                # term -> IDF
        self._term_doc_freq: dict[str, int] = defaultdict(int)  # term -> doc freq
        self._indexed: bool = False

        # Chinese tokenization: simple bigram + word segmentation
        self._tokenizer = self._simple_cn_tokenize

    # ------------------------------------------------------------------
    # Tokenization
    # ------------------------------------------------------------------
    @staticmethod
    def _simple_cn_tokenize(text: str) -> list[str]:
        """Simple tokenizer for mixed Chinese/English text.

        - Splits English words on whitespace/punctuation
        - Creates character bigrams for Chinese sequences
        - Keeps numeric tokens intact
        """
        tokens: list[str] = []

        # Separate Chinese and non-Chinese runs
        segments = re.findall(r"[一-鿿]+|[a-zA-Z0-9]+|[^\s]", str(text))

        for seg in segments:
            if re.match(r"[一-鿿]", seg):
                # Chinese — bigram
                for i in range(len(seg)):
                    tokens.append(seg[i])
                    if i + 1 < len(seg):
                        tokens.append(seg[i : i + 2])
            elif re.match(r"[a-zA-Z0-9]+", seg):
                # English / numeric — lowercase
                tokens.append(seg.lower())
            # else: punctuation — skip

        return tokens

    # ------------------------------------------------------------------
    # Indexing
    # ------------------------------------------------------------------
    def index_documents(self, docs: list[dict]) -> None:
        """Index a collection of documents for BM25 retrieval.

        Each doc dict must contain at least:
            - doc_id: str (or "id": str)
            - content: str

        Additional fields (e.g. title, subject) are preserved and returned
        in search results.
        """
        self._docs = docs
        self._doc_tokens = []
        self._doc_lengths = []
        self._term_doc_freq.clear()
        self._idf.clear()

        # Tokenize each document
        for doc in docs:
            content = doc.get("content", "")
            tokens = self._tokenizer(content)
            self._doc_tokens.append(tokens)
            self._doc_lengths.append(len(tokens))

        # Compute document frequencies
        for tokens in self._doc_tokens:
            seen: set[str] = set()
            for token in tokens:
                if token not in seen:
                    self._term_doc_freq[token] += 1
                    seen.add(token)

        # Compute average document length
        if self._doc_lengths:
            self._avgdl = sum(self._doc_lengths) / len(self._doc_lengths)

        # Compute IDF for each term
        N = len(self._doc_tokens)
        for term, df in self._term_doc_freq.items():
            self._idf[term] = math.log(1 + (N - df + 0.5) / (df + 0.5))

        self._indexed = True

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def search(self, query: str, k: int = 20) -> list[dict]:
        """Search indexed documents using BM25 scoring.

        Returns top-k results as:
            [{"doc_id": str, "score": float, "content": str, ...}, ...]
        """
        if not self._indexed or not self._docs:
            return []

        query_tokens = self._tokenizer(query)
        if not query_tokens:
            return []

        scores: list[float] = []

        for i, doc_tokens in enumerate(self._doc_tokens):
            dl = self._doc_lengths[i]

            # Term frequency map for this doc
            tf_map: dict[str, int] = defaultdict(int)
            for token in doc_tokens:
                tf_map[token] += 1

            score = 0.0
            for qt in query_tokens:
                tf = tf_map.get(qt, 0)
                if tf == 0:
                    continue
                idf = self._idf.get(qt, 0.0)
                numerator = tf * (self.k1 + 1)
                denominator = tf + self.k1 * (1 - self.b + self.b * dl / max(self._avgdl, 1))
                score += idf * (numerator / denominator)

            scores.append(score)

        # Rank by score descending
        ranked = sorted(
            enumerate(scores),
            key=lambda x: x[1],
            reverse=True,
        )[:k]

        results: list[dict] = []
        for idx, score in ranked:
            if score <= 0:
                continue
            doc = dict(self._docs[idx])
            doc["score"] = round(score, 6)
            doc["doc_id"] = doc.get("doc_id", doc.get("id", str(idx)))
            results.append(doc)

        return results

    # ------------------------------------------------------------------
    # Management
    # ------------------------------------------------------------------
    def add_document(self, doc: dict) -> None:
        """Incrementally add a single document to the index."""
        # Re-index is simplest for correctness with BM25 statistics
        self._docs.append(doc)
        self.index_documents(self._docs)

    def remove_document(self, doc_id: str) -> None:
        """Remove a document by ID and re-index."""
        self._docs = [
            d for d in self._docs
            if d.get("doc_id", d.get("id")) != doc_id
        ]
        if self._docs:
            self.index_documents(self._docs)
        else:
            self._indexed = False
            self._doc_tokens = []
            self._doc_lengths = []
            self._term_doc_freq.clear()
            self._idf.clear()

    def get_stats(self) -> dict:
        """Return index statistics."""
        return {
            "doc_count": len(self._docs),
            "avg_doc_length": round(self._avgdl, 2),
            "vocab_size": len(self._idf),
            "indexed": self._indexed,
        }

    def clear(self) -> None:
        """Reset the index completely."""
        self._docs = []
        self._doc_tokens = []
        self._doc_lengths = []
        self._avgdl = 0.0
        self._idf.clear()
        self._term_doc_freq.clear()
        self._indexed = False
