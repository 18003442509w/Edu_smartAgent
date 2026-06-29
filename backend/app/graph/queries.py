"""Cypher query templates for Neo4j knowledge graph operations.

All templates use Python string formatting conventions:
    - {param} for substitution (NEVER use f-strings with raw user input).
    - Callers are responsible for sanitizing parameters.
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional


class CypherQueries:
    """Collection of parameterised Cypher query templates.

    Every method returns a (query_string, params_dict) tuple so callers can
    use ``neo4j_manager.query(cypher, params)`` directly.
    """

    # ── Node CRUD ───────────────────────────────────────────────────────────

    @staticmethod
    def create_node(
        label: str, properties: Dict[str, Any], merge_key: str = "id"
    ) -> tuple:
        """MERGE a node by *merge_key* to avoid duplicates."""
        params = properties.copy()
        cypher = (
            f"MERGE (n:{label} {{{merge_key}: ${merge_key}}}) "
            f"SET n += $props "
            f"RETURN n"
        )
        params["props"] = properties
        return cypher, params

    @staticmethod
    def get_node(label: str, node_id: Any) -> tuple:
        """Look up a single node by internal id property."""
        return f"MATCH (n:{label} {{id: $id}}) RETURN n", {"id": node_id}

    @staticmethod
    def delete_node(label: str, node_id: Any) -> tuple:
        """DETACH DELETE a node and all its relationships."""
        return (
            f"MATCH (n:{label} {{id: $id}}) DETACH DELETE n",
            {"id": node_id},
        )

    @staticmethod
    def update_node_properties(
        label: str, node_id: Any, properties: Dict[str, Any]
    ) -> tuple:
        """Set properties on an existing node."""
        params = {"id": node_id, "props": properties}
        return (
            f"MATCH (n:{label} {{id: $id}}) SET n += $props RETURN n",
            params,
        )

    # ── Relationship CRUD ───────────────────────────────────────────────────

    @staticmethod
    def create_relationship(
        source_label: str,
        source_id: Any,
        target_label: str,
        target_id: Any,
        rel_type: str,
        rel_props: Optional[Dict[str, Any]] = None,
    ) -> tuple:
        """MERGE a directed relationship between two nodes."""
        params = {
            "source_id": source_id,
            "target_id": target_id,
        }
        if rel_props:
            params["rel_props"] = rel_props
            props_clause = "SET r += $rel_props"
        else:
            props_clause = ""
        cypher = (
            f"MATCH (a:{source_label} {{id: $source_id}}) "
            f"MATCH (b:{target_label} {{id: $target_id}}) "
            f"MERGE (a)-[r:{rel_type}]->(b) "
            f"{props_clause} "
            f"RETURN r"
        )
        return cypher, params

    @staticmethod
    def delete_relationship(
        source_label: str,
        source_id: Any,
        target_label: str,
        target_id: Any,
        rel_type: str,
    ) -> tuple:
        """Delete a specific relationship."""
        params = {
            "source_id": source_id,
            "target_id": target_id,
        }
        return (
            f"MATCH (a:{source_label} {{id: $source_id}})"
            f"-[r:{rel_type}]->"
            f"(b:{target_label} {{id: $target_id}}) "
            f"DELETE r",
            params,
        )

    # ── Knowledge structure queries ─────────────────────────────────────────

    @staticmethod
    def get_subject_chapters(subject_id: int) -> tuple:
        """Return all chapters belonging to a subject, ordered."""
        return (
            "MATCH (s:Subject {id: $subject_id})-[:CONTAINS]->(c:Chapter) "
            "RETURN c ORDER BY c.order",
            {"subject_id": subject_id},
        )

    @staticmethod
    def get_chapter_knowledge_points(chapter_id: int) -> tuple:
        """Return all knowledge points within a chapter."""
        return (
            "MATCH (ch:Chapter {id: $chapter_id})-[:CONTAINS]->(kp:KnowledgePoint) "
            "RETURN kp ORDER BY kp.order",
            {"chapter_id": chapter_id},
        )

    @staticmethod
    def get_prerequisites(kp_id: int) -> tuple:
        """Return all prerequisite knowledge points for a given KP."""
        return (
            "MATCH (kp:KnowledgePoint {id: $kp_id})-[:PREREQUISITE]->(pre:KnowledgePoint) "
            "RETURN pre, r.strength, r.required_mastery",
            {"kp_id": kp_id},
        )

    @staticmethod
    def get_dependents(kp_id: int) -> tuple:
        """Return all knowledge points that depend on the given KP."""
        return (
            "MATCH (pre:KnowledgePoint)-[:PREREQUISITE]->(kp:KnowledgePoint {id: $kp_id}) "
            "RETURN pre",
            {"kp_id": kp_id},
        )

    @staticmethod
    def get_full_prerequisite_chain(kp_id: int, max_depth: int = 5) -> tuple:
        """Trace the full prerequisite chain upwards (transitive closure)."""
        return (
            "MATCH path = (start:KnowledgePoint {id: $kp_id})"
            "-[:PREREQUISITE*1.." + str(max_depth) + "]->(root:KnowledgePoint) "
            "WHERE NOT (root)-[:PREREQUISITE]->() "
            "RETURN path, [n IN nodes(path) | n.id] AS chain ORDER BY length(path) DESC",
            {"kp_id": kp_id},
        )

    @staticmethod
    def get_misconceptions(kp_id: int) -> tuple:
        """Return misconceptions linked to a knowledge point."""
        return (
            "MATCH (kp:KnowledgePoint {id: $kp_id})-[:MISCONCEIVED_AS]->(m:Misconception) "
            "RETURN m, r.confidence ORDER BY r.confidence DESC",
            {"kp_id": kp_id},
        )

    # ── Student mastery queries ─────────────────────────────────────────────

    @staticmethod
    def get_student_mastery(student_id: int, subject_id: Optional[int] = None) -> tuple:
        """Return all mastery/struggling relationships for a student, optionally filtered."""
        params: Dict[str, Any] = {"student_id": student_id}
        subject_filter = ""
        if subject_id is not None:
            params["subject_id"] = subject_id
            subject_filter = "WHERE kp.subject_id = $subject_id"
        return (
            "MATCH (s:Student {id: $student_id})-[r:MASTERED|STRUGGLING]->"
            f"(kp:KnowledgePoint) {subject_filter} "
            "RETURN kp, type(r) AS status, r.score AS score",
            params,
        )

    @staticmethod
    def get_student_mastery_vector(student_id: int) -> tuple:
        """Return a flat mastery-score vector covering all KPs the student has touched."""
        return (
            "MATCH (s:Student {id: $student_id})"
            "-[r:MASTERED|STRUGGLING]->(kp:KnowledgePoint) "
            "RETURN kp.id AS kp_id, r.score AS score ORDER BY kp_id",
            {"student_id": student_id},
        )

    @staticmethod
    def set_mastery(
        student_id: int,
        kp_id: int,
        score: float,
        threshold: float = 0.7,
    ) -> tuple:
        """Create or update a MASTERED / STRUGGLING relationship based on score."""
        rel_type = "MASTERED" if score >= threshold else "STRUGGLING"
        other_type = "STRUGGLING" if score >= threshold else "MASTERED"
        return (
            "MATCH (s:Student {id: $student_id}) "
            "MATCH (kp:KnowledgePoint {id: $kp_id}) "
            f"OPTIONAL MATCH (s)-[old:{other_type}]->(kp) DELETE old "
            f"MERGE (s)-[r:{rel_type}]->(kp) "
            "SET r.score = $score, r.last_assessed = $now, "
            "r.evidence_count = COALESCE(r.evidence_count, 0) + 1 "
            "RETURN r",
            {
                "student_id": student_id,
                "kp_id": kp_id,
                "score": score,
                "now": "timestamp()",
            },
        )

    # ── Learning path queries ───────────────────────────────────────────────

    @staticmethod
    def get_learning_path(student_id: int) -> tuple:
        """Return the ordered learning path for a student."""
        return (
            "MATCH (s:Student {id: $student_id})-[:LEARNING_PATH]->(ln:LearningNode) "
            "RETURN ln ORDER BY ln.order",
            {"student_id": student_id},
        )

    @staticmethod
    def get_next_learning_nodes(student_id: int, limit: int = 5) -> tuple:
        """Return the next pending nodes in the learning path."""
        return (
            "MATCH (s:Student {id: $student_id})-[:LEARNING_PATH]->(ln:LearningNode) "
            "WHERE ln.status = 'pending' "
            "RETURN ln ORDER BY ln.order LIMIT $limit",
            {"student_id": student_id, "limit": limit},
        )

    # ── Error pattern queries ───────────────────────────────────────────────

    @staticmethod
    def get_student_error_patterns(student_id: int) -> tuple:
        """Return error patterns linked to a student."""
        return (
            "MATCH (s:Student {id: $student_id})-[:HAS_ERROR_PATTERN]->(ep:ErrorPattern) "
            "RETURN ep, r.occurrence_count, r.last_seen ORDER BY r.occurrence_count DESC",
            {"student_id": student_id},
        )

    @staticmethod
    def correlate_error_patterns(min_co_occurrence: int = 3) -> tuple:
        """Find co-occurring error patterns above a threshold."""
        return (
            "MATCH (ep1:ErrorPattern)-[r:CO_OCCURS_WITH]->(ep2:ErrorPattern) "
            "WHERE r.co_occurrence_count >= $min_co_occurrence "
            "RETURN ep1, ep2, r.co_occurrence_count, r.correlation_strength "
            "ORDER BY r.co_occurrence_count DESC",
            {"min_co_occurrence": min_co_occurrence},
        )

    # ── Note linkage queries ────────────────────────────────────────────────

    @staticmethod
    def get_notes_linked_to_kp(kp_id: int) -> tuple:
        """Return notes that cover a specific knowledge point."""
        return (
            "MATCH (n:Note)-[:COVERS]->(kp:KnowledgePoint {id: $kp_id}) "
            "RETURN n, r.relevance",
            {"kp_id": kp_id},
        )

    @staticmethod
    def find_related_notes(note_id: int, limit: int = 10) -> tuple:
        """Find notes linked to a given note."""
        return (
            "MATCH (n:Note {id: $note_id})-[:LINKED_TO]->(related:Note) "
            "RETURN related, r.similarity_score ORDER BY r.similarity_score DESC "
            "LIMIT $limit",
            {"note_id": note_id, "limit": limit},
        )

    @staticmethod
    def find_notes_by_semantic_similarity(
        embedding: List[float], top_k: int = 10
    ) -> tuple:
        """Find notes with the most similar embeddings (cosine via dot-product)."""
        return (
            "MATCH (n:Note) "
            "WHERE n.embedding IS NOT NULL "
            "WITH n, "
            "  reduce(dot = 0.0, i IN range(0, size(n.embedding) - 1) | "
            "         dot + n.embedding[i] * $embedding[i]) AS dot_product, "
            "  sqrt(reduce(s1 = 0.0, i IN range(0, size(n.embedding) - 1) | "
            "              s1 + n.embedding[i] * n.embedding[i])) AS norm_n, "
            "  sqrt(reduce(s2 = 0.0, i IN range(0, size($embedding) - 1) | "
            "              s2 + $embedding[i] * $embedding[i])) AS norm_q "
            "WITH n, dot_product / (norm_n * norm_q) AS similarity "
            "WHERE similarity > 0.5 "
            "RETURN n, similarity ORDER BY similarity DESC LIMIT $top_k",
            {"embedding": embedding, "top_k": top_k},
        )

    # ── Analytics queries ───────────────────────────────────────────────────

    @staticmethod
    def get_subject_knowledge_graph(subject_id: int) -> tuple:
        """Export the full knowledge graph for a subject."""
        return (
            "MATCH (s:Subject {id: $subject_id})-[:CONTAINS]->(ch:Chapter)"
            "-[:CONTAINS]->(kp:KnowledgePoint) "
            "OPTIONAL MATCH (kp)-[:PREREQUISITE]->(pre:KnowledgePoint) "
            "OPTIONAL MATCH (kp)-[:MISCONCEIVED_AS]->(m:Misconception) "
            "RETURN s, ch, kp, pre, m",
            {"subject_id": subject_id},
        )

    @staticmethod
    def get_class_mastery_summary(class_id: int, subject_id: int) -> tuple:
        """Aggregate mastery statistics for a class in a subject."""
        return (
            "MATCH (stu:Student)-[:STUDIES]->(sub:Subject {id: $subject_id}) "
            "WHERE stu.class_id = $class_id "
            "MATCH (stu)-[r:MASTERED|STRUGGLING]->(kp:KnowledgePoint) "
            "WHERE kp.subject_id = $subject_id "
            "RETURN kp.id AS kp_id, kp.name AS kp_name, "
            "  type(r) AS status, count(r) AS student_count, "
            "  avg(r.score) AS avg_score",
            {"class_id": class_id, "subject_id": subject_id},
        )

    @staticmethod
    def find_similar_students(
        student_id: int, top_k: int = 5
    ) -> tuple:
        """Find students with similar mastery patterns via cosine similarity."""
        return (
            "MATCH (s1:Student {id: $student_id})-[r1:MASTERED|STRUGGLING]->(kp:KnowledgePoint) "
            "MATCH (s2:Student)-[r2:MASTERED|STRUGGLING]->(kp) "
            "WHERE s2.id <> $student_id "
            "WITH s1, s2, "
            "  collect(DISTINCT {kp: kp.id, s1_score: r1.score, s2_score: r2.score}) AS pairs "
            "WITH s2, pairs, "
            "  reduce(dot = 0.0, p IN pairs | dot + p.s1_score * p.s2_score) AS dot, "
            "  sqrt(reduce(s1s = 0.0, p IN pairs | s1s + p.s1_score * p.s1_score)) AS norm1, "
            "  sqrt(reduce(s2s = 0.0, p IN pairs | s2s + p.s2_score * p.s2_score)) AS norm2 "
            "WITH s2, dot / (norm1 * norm2) AS similarity "
            "WHERE similarity > 0.0 "
            "RETURN s2, similarity ORDER BY similarity DESC LIMIT $top_k",
            {"student_id": student_id, "top_k": top_k},
        )

    # ── Maintenance queries ─────────────────────────────────────────────────

    @staticmethod
    def clear_graph() -> tuple:
        """Delete every node and relationship (use with caution)."""
        return "MATCH (n) DETACH DELETE n", {}

    @staticmethod
    def create_indexes() -> list:
        """Return a list of (cypher, params) to create all required indexes."""
        indexes = []
        for label in [
            "Subject", "Chapter", "KnowledgePoint", "QuestionType",
            "Misconception", "Student", "LearningNode", "Note", "ErrorPattern",
        ]:
            indexes.append(
                (f"CREATE INDEX IF NOT EXISTS FOR (n:{label}) ON (n.id)", {})
            )
        # Full-text indexes for search
        indexes.append(
            (
                "CREATE FULLTEXT INDEX IF NOT EXISTS FOR (n:KnowledgePoint) "
                "ON EACH [n.name, n.description]",
                {},
            )
        )
        indexes.append(
            (
                "CREATE FULLTEXT INDEX IF NOT EXISTS FOR (n:Note) "
                "ON EACH [n.title]",
                {},
            )
        )
        return indexes

    @staticmethod
    def create_constraints() -> list:
        """Return a list of (cypher, params) to create uniqueness constraints."""
        constraints = []
        for label in [
            "Subject", "Chapter", "KnowledgePoint", "QuestionType",
            "Misconception", "Student", "LearningNode", "Note", "ErrorPattern",
        ]:
            constraints.append(
                (
                    f"CREATE CONSTRAINT IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE n.id IS UNIQUE",
                    {},
                )
            )
        return constraints
