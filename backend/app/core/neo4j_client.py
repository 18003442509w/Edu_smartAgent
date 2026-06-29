"""Neo4j 驱动封装."""
from neo4j import GraphDatabase
from app.core.config import settings


class Neo4jManager:
    def __init__(self):
        self._driver = None

    @property
    def driver(self):
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
                max_connection_lifetime=3600,
            )
        return self._driver

    def close(self):
        if self._driver:
            self._driver.close()
            self._driver = None

    def query(self, cypher: str, params: dict = None):
        with self.driver.session() as session:
            return list(session.run(cypher, params or {}))


neo4j_manager = Neo4jManager()
