"""全局配置，使用 pydantic-settings 加载环境变量与 YAML 文件."""
from pathlib import Path
import yaml
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_chat_model: str = "deepseek-chat"
    deepseek_embedding_model: str = "deepseek-embed"

    db_host: str = "localhost"
    db_port: int = 5433
    db_user: str = "edu_agent"
    db_password: str = ""
    db_name: str = "smart_education"

    redis_host: str = "localhost"
    redis_port: int = 6380
    redis_db: int = 0

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = ""

    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    reranker_url: str = "http://localhost:9001"
    context_max_tokens: int = 32000
    harness_config_path: str = "/config/harness.yaml"
    skills_registry_path: str = "/config/skills_registry.yaml"
    mcp_config_path: str = "/config/mcp_servers.yaml"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def database_url_sync(self) -> str:
        return (
            f"postgresql+psycopg2://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    def load_yaml(self, path_str: str) -> dict:
        path = Path(path_str)
        if path.exists():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        return {}

    def load_harness_config(self) -> dict:
        return self.load_yaml(self.harness_config_path)

    def load_mcp_config(self) -> dict:
        return self.load_yaml(self.mcp_config_path)

    def load_skills_registry(self) -> dict:
        return self.load_yaml(self.skills_registry_path)


settings = Settings()
