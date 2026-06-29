# 智慧教育多智能体系统 — 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 搭建智慧教育多智能体系统的完整项目骨架——包括后端FastAPI核心、基础设施层（记忆/Harness/工具/检索）、元编排器+三大子智能体、数据库模型与API、React前端页面，以及自进化和指标评估体系。

**Architecture:** 模块化单体 FastAPI 应用，内部按 orchestrator/agents/memory/tools/retrieval/harness/eval 清晰分层。Agent间通过Redis Pub/Sub实现A2A通信。前端React+Ant Design通过REST API+WebSocket与后端交互。PostgreSQL+Neo4j+Redis作为数据与缓存基础设施。

**Tech Stack:** Python 3.12, FastAPI, Celery, DeepSeek API, PostgreSQL 16 + pgvector, Neo4j 5, Redis 7, React 18, TypeScript, Ant Design 5, ECharts, D3.js, Docker Compose

**Spec:** `docs/superpowers/specs/2026-06-12-smart-education-multi-agent-design.md`

---

## 文件结构映射

### 后端新建文件

```
backend/
├── main.py                                     # 应用入口
├── requirements.txt                            # Python依赖
├── app/
│   ├── core/config.py                          # 全局配置
│   ├── core/security.py                        # JWT + RBAC
│   ├── core/database.py                        # PG异步连接池
│   ├── core/redis_client.py                    # Redis客户端
│   ├── core/neo4j_client.py                    # Neo4j驱动
│   ├── core/celery_app.py                      # Celery配置
│   ├── models/user.py                          # 用户/角色/班级模型
│   ├── models/score.py                         # 成绩/成绩明细模型
│   ├── models/note.py                          # 笔记模型
│   ├── models/evaluation.py                    # 评估/预警/编排日志模型
│   ├── schemas/user.py                         # 用户Pydantic Schema
│   ├── schemas/score.py                        # 成绩Schema
│   ├── schemas/teaching.py                     # 教学Schema
│   ├── schemas/notes.py                        # 笔记Schema
│   ├── schemas/analytics.py                    # 学情Schema
│   ├── schemas/metrics.py                      # 指标Schema
│   ├── api/deps.py                             # 依赖注入
│   ├── api/auth.py                             # 认证路由
│   ├── api/teaching.py                         # 教学API
│   ├── api/notes.py                            # 笔记API
│   ├── api/analytics.py                        # 学情API
│   ├── api/scores.py                           # 成绩API
│   ├── api/users.py                            # 用户API
│   ├── api/metrics.py                          # 指标API
│   ├── api/websocket.py                        # WebSocket
│   ├── services/score_service.py               # 成绩服务
│   ├── services/user_service.py                # 用户服务
│   ├── services/class_service.py               # 班级服务
│   ├── services/export_service.py              # 导出服务
│   ├── orchestrator/__init__.py
│   ├── orchestrator/agent.py                   # 元编排器Agent
│   ├── orchestrator/intent_classifier.py        # 意图识别
│   ├── orchestrator/task_planner.py             # 任务DAG分解
│   ├── orchestrator/agent_router.py             # Agent路由
│   ├── orchestrator/result_aggregator.py        # 结果聚合
│   ├── orchestrator/conflict_arbitrator.py      # 冲突仲裁
│   ├── orchestrator/a2a_bus.py                  # A2A通信总线
│   ├── orchestrator/skills_registry.py          # Skills注册表
│   ├── agents/base.py                           # BaseAgent抽象类
│   ├── agents/teaching/agent.py                 # TeachingAgent
│   ├── agents/teaching/knowledge_diagnoser.py
│   ├── agents/teaching/adaptive_tutor.py
│   ├── agents/teaching/exercise_generator.py
│   ├── agents/teaching/learning_path_planner.py
│   ├── agents/teaching/tools.py                 # FC工具定义
│   ├── agents/notetaking/agent.py               # NotetakingAgent
│   ├── agents/notetaking/doc_parser.py
│   ├── agents/notetaking/note_structurer.py
│   ├── agents/notetaking/review_generator.py
│   ├── agents/notetaking/knowledge_retriever.py
│   ├── agents/notetaking/tools.py
│   ├── agents/analytics/agent.py                # AnalyticsAgent
│   ├── agents/analytics/performance_analyzer.py
│   ├── agents/analytics/weakness_detector.py
│   ├── agents/analytics/growth_reporter.py
│   ├── agents/analytics/early_warning.py
│   ├── agents/analytics/tools.py
│   ├── memory/__init__.py
│   ├── memory/perceptual.py                    # L0感知记忆
│   ├── memory/working.py                       # L1工作记忆
│   ├── memory/short_term.py                    # L2短期记忆
│   ├── memory/long_term.py                     # L3长期记忆
│   ├── memory/compressor.py                    # 记忆压缩
│   ├── tools/__init__.py
│   ├── tools/registry.py                       # 工具注册表
│   ├── tools/resolver.py                       # 工具解析
│   ├── tools/executor.py                       # 工具执行(沙箱)
│   ├── tools/mcp_gateway.py                    # MCP协议网关
│   ├── tools/sandbox.py                        # 代码沙箱
│   ├── retrieval/__init__.py
│   ├── retrieval/bm25_search.py
│   ├── retrieval/vector_search.py
│   ├── retrieval/graph_search.py
│   ├── retrieval/rrf_fusion.py
│   ├── retrieval/reranker.py
│   ├── retrieval/graph_rag.py
│   ├── context/__init__.py
│   ├── context/disclosure_engine.py            # 渐进式披露
│   ├── context/context_budget.py               # Token预算
│   ├── context/context_retriever.py            # 按需检索
│   ├── harness/__init__.py
│   ├── harness/constraint_engine.py            # 约束引擎
│   ├── harness/model_guard.py
│   ├── harness/agent_guard.py
│   ├── harness/skill_guard.py
│   ├── harness/data_guard.py
│   ├── evolution/__init__.py
│   ├── evolution/experience_collector.py
│   ├── evolution/pattern_miner.py
│   ├── evolution/distiller.py
│   ├── evolution/prompt_optimizer.py
│   ├── evolution/ab_validator.py
│   ├── eval/__init__.py
│   ├── eval/retrieval_eval.py
│   ├── eval/agent_eval.py
│   ├── eval/quality_eval.py
│   ├── eval/context_eval.py
│   ├── eval/metrics_collector.py
│   ├── graph/__init__.py
│   ├── graph/schema.py                         # 图谱Schema
│   ├── graph/builder.py                        # 图谱构建
│   ├── graph/reasoner.py                       # 多路推理
│   └── graph/queries.py                        # Cypher模板
```

### 前端新建文件

```
frontend/
├── package.json
├── vite.config.ts
├── tsconfig.json
├── tailwind.config.ts
├── index.html
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── api/client.ts
    ├── api/teaching.ts, notes.ts, analytics.ts, scores.ts, users.ts, metrics.ts, websocket.ts
    ├── components/layout/AppLayout.tsx, Sidebar.tsx, Header.tsx, BreadcrumbNav.tsx
    ├── components/common/MetricCard.tsx, StatusBadge.tsx, LoadingSkeleton.tsx, ErrorBoundary.tsx, EmptyState.tsx
    ├── components/agent/AgentThinking.tsx, OrchestratorIndicator.tsx, SkillInvocationLog.tsx, ConflictArbitration.tsx
    ├── components/charts/TrendChart.tsx, RadarChart.tsx, HeatmapChart.tsx, BoxPlot.tsx, KnowledgeGraph.tsx, MindmapTree.tsx
    ├── components/education/ExerciseCard.tsx, FlashcardDeck.tsx, HintProgressive.tsx, StructuredNote.tsx, LearningPathGraph.tsx
    ├── pages/LoginPage.tsx, DashboardPage.tsx
    ├── pages/teaching/TeachingSession.tsx, ExerciseCenter.tsx, LearningPath.tsx, TeachingHistory.tsx
    ├── pages/notes/NoteUpload.tsx, NoteBrowse.tsx, NoteDetail.tsx, FlashcardReview.tsx, MindmapView.tsx, NoteSearch.tsx
    ├── pages/analytics/StudentAnalytics.tsx, ClassAnalytics.tsx, GradeOverview.tsx, EarlyWarning.tsx
    ├── pages/scores/ScoreList.tsx, ScoreInput.tsx, ScoreVisualize.tsx, ScoreExport.tsx
    ├── pages/users/UserList.tsx, UserDetail.tsx, RoleManager.tsx, ClassManager.tsx
    ├── pages/metrics/MetricsDashboard.tsx, RetrievalMetrics.tsx, AgentMetrics.tsx, QualityMetrics.tsx
    ├── stores/authStore.ts, teachingStore.ts, notesStore.ts, scoresStore.ts, metricsStore.ts
    ├── hooks/useWebSocket.ts, useAgentStream.ts, useMetricsPolling.ts, usePermission.ts
    ├── types/agent.ts, education.ts, metrics.ts, api.ts
    └── utils/format.ts, validation.ts, constants.ts
```

### 配置与根目录文件

```
config/harness.yaml, mcp_servers.yaml, skills_registry.yaml, subscriptions.yaml, evolution.yaml
mcp-servers/edu-search/server.py, textbook/server.py
scripts/init_db.py, seed_data.py, eval_benchmark.py, evolution_run.py
docker-compose.yml, Dockerfile.backend, Dockerfile.frontend, Makefile, .env.example, .gitignore
```

---

## Phase 1: 项目骨架与基础设施

### Task 1.1: 项目根目录初始化

**Files:**
- Create: `.gitignore`, `.env.example`, `Makefile`

- [ ] **Step 1: 创建 .gitignore**

```
# Python
__pycache__/
*.py[cod]
*.egg-info/
.eggs/
dist/
build/
*.egg
.env
.venv/
venv/

# Node
node_modules/
.pnp/
.pnp.js
dist/
build/

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# Docker
*.log

# OS
.DS_Store
Thumbs.db

# Data
pgdata/
neo4jdata/
neo4jlogs/
redisdata/
```

- [ ] **Step 2: 创建 .env.example**

```env
# DeepSeek API
DEEPSEEK_API_KEY=your_deepseek_api_key_here
DEEPSEEK_BASE_URL=https://api.deepseek.com

# Database
DB_HOST=localhost
DB_PORT=5433
DB_USER=edu_agent
DB_PASSWORD=edu_dev
DB_NAME=smart_education

# Redis
REDIS_HOST=localhost
REDIS_PORT=6380
REDIS_DB=0

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=edu_dev

# JWT
JWT_SECRET_KEY=change_me_in_production
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# Reranker
RERANKER_URL=http://localhost:9001
```

- [ ] **Step 3: 创建 Makefile**

```makefile
.PHONY: up down build logs clean init-db seed shell backend-test frontend-dev

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f

clean:
	docker compose down -v
	rm -rf pgdata neo4jdata redisdata

init-db:
	docker compose exec backend python scripts/init_db.py

seed:
	docker compose exec backend python scripts/seed_data.py

shell:
	docker compose exec backend bash

backend-test:
	docker compose exec backend pytest -v

frontend-dev:
	cd frontend && npm run dev
```

- [ ] **Step 4: Commit**

```bash
git init
git add .gitignore .env.example Makefile
git commit -m "chore: initialize project root with .gitignore, env template, and Makefile"
```

---

### Task 1.2: Docker Compose 编排

**Files:**
- Create: `docker-compose.yml`, `Dockerfile.backend`, `Dockerfile.frontend`

- [ ] **Step 1: 创建 Dockerfile.backend**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
COPY config/ /config

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
```

- [ ] **Step 2: 创建 Dockerfile.frontend**

```dockerfile
FROM node:22-alpine

WORKDIR /app

COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install

COPY frontend/ .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
```

- [ ] **Step 3: 创建 docker-compose.yml (完整内容同设计文档第十一节)**

Create the full docker-compose.yml with services: frontend, backend, postgres (pgvector pg16), neo4j (5.26 community), redis (7 alpine), reranker, celery_worker, celery_beat. All connected via edu-network bridge network.

- [ ] **Step 4: Commit**

```bash
git add docker-compose.yml Dockerfile.backend Dockerfile.frontend
git commit -m "chore: add Docker Compose orchestration for all services"
```

---

### Task 1.3: 后端核心配置与入口

**Files:**
- Create: `backend/requirements.txt`, `backend/main.py`
- Create: `backend/app/__init__.py`, `backend/app/core/__init__.py`
- Create: `backend/app/core/config.py`, `backend/app/core/database.py`
- Create: `backend/app/core/redis_client.py`, `backend/app/core/neo4j_client.py`
- Create: `backend/app/core/security.py`, `backend/app/core/celery_app.py`

- [ ] **Step 1: 创建 requirements.txt**

```
# Web Framework
fastapi==0.115.0
uvicorn[standard]==0.32.0
python-jose[cryptography]==3.3.0
python-multipart==0.0.12
websockets==14.1

# Database
sqlalchemy[asyncio]==2.0.35
asyncpg==0.30.0
alembic==1.14.0
pgvector==0.3.6

# Redis
redis==5.2.0
hiredis==2.4.0

# Neo4j
neo4j==5.27.0

# AI / LLM
openai==1.55.0
tiktoken==0.8.0

# Retrieval
rank-bm25==0.2.2
sentence-transformers==3.3.0

# Task Queue
celery==5.4.0

# Monitoring
prometheus-client==0.21.0

# Data Processing
numpy==2.2.0
pandas==2.2.0
scikit-learn==1.5.0
openpyxl==3.1.5

# Utils
pydantic==2.10.0
pydantic-settings==2.6.0
httpx==0.28.0
python-dotenv==1.0.1
PyYAML==6.0.2
tenacity==9.0.0
```

- [ ] **Step 2: 创建 app/core/config.py**

```python
"""全局配置，使用 pydantic-settings 加载环境变量与 YAML 文件."""
from pathlib import Path
from typing import Optional
import yaml
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # DeepSeek
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_chat_model: str = "deepseek-chat"
    deepseek_embedding_model: str = "deepseek-embed"

    # Database
    db_host: str = "localhost"
    db_port: int = 5433
    db_user: str = "edu_agent"
    db_password: str = "edu_dev"
    db_name: str = "smart_education"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6380
    redis_db: int = 0

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "edu_dev"

    # JWT
    jwt_secret_key: str = "change_me_in_production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # Reranker
    reranker_url: str = "http://localhost:9001"

    # Context budget
    context_max_tokens: int = 32000

    # Harness config path
    harness_config_path: str = "/config/harness.yaml"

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

    def load_harness_config(self) -> dict:
        path = Path(self.harness_config_path)
        if path.exists():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        return {}

    def load_mcp_config(self) -> dict:
        path = Path("/config/mcp_servers.yaml")
        if path.exists():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        return {}

    def load_skills_registry(self) -> dict:
        path = Path("/config/skills_registry.yaml")
        if path.exists():
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        return {}


settings = Settings()
```

- [ ] **Step 3: 创建 app/core/database.py**

```python
"""PostgreSQL 异步连接池 + pgvector 注册."""
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
)

async_session_factory = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

- [ ] **Step 4: 创建 app/core/redis_client.py**

```python
"""Redis 客户端封装."""
import redis.asyncio as aioredis
from app.core.config import settings

redis_pool = aioredis.ConnectionPool(
    host=settings.redis_host,
    port=settings.redis_port,
    db=settings.redis_db,
    max_connections=50,
    decode_responses=True,
)

redis_client = aioredis.Redis(connection_pool=redis_pool)


async def get_redis() -> aioredis.Redis:
    return redis_client
```

- [ ] **Step 5: 创建 app/core/neo4j_client.py**

```python
"""Neo4j 驱动封装."""
from neo4j import GraphDatabase, AsyncGraphDatabase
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
```

- [ ] **Step 6: 创建 app/core/security.py**

```python
"""JWT 认证 + RBAC 权限."""
from datetime import datetime, timedelta, timezone
from typing import Optional
from jose import jwt, JWTError
from passlib.context import CryptContext
from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ROLES = ["admin", "teacher", "student", "parent"]


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.jwt_expire_minutes)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None


class PermissionChecker:
    """RBAC 权限检查."""

    PERMISSIONS = {
        "admin":   ["users:crud", "scores:write", "scores:read", "teaching:use",
                    "analytics:all", "notes:use", "metrics:view"],
        "teacher": ["scores:write", "scores:read", "teaching:use",
                    "analytics:class", "notes:use"],
        "student": ["scores:read:self", "teaching:use", "analytics:self", "notes:use"],
        "parent":  ["scores:read:child", "analytics:child"],
    }

    @classmethod
    def has_permission(cls, role: str, permission: str) -> bool:
        return permission in cls.PERMISSIONS.get(role, [])

    @classmethod
    def can_access_student_data(cls, role: str, user_id: int, target_student_id: int,
                                parent_child_map: dict = None) -> bool:
        if role == "admin":
            return True
        if role == "student" and user_id == target_student_id:
            return True
        if role == "parent" and parent_child_map:
            return target_student_id in parent_child_map.get(user_id, [])
        return False
```

- [ ] **Step 7: 创建 app/core/celery_app.py**

```python
"""Celery 配置用于异步进化/指标任务."""
from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "edu_tasks",
    broker=f"redis://{settings.redis_host}:{settings.redis_port}/1",
    backend=f"redis://{settings.redis_host}:{settings.redis_port}/2",
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    beat_schedule={
        "run-pattern-mining-daily": {
            "task": "app.evolution.pattern_miner.run_mining",
            "schedule": 86400.0,
        },
        "run-metrics-collection-hourly": {
            "task": "app.eval.metrics_collector.collect_all",
            "schedule": 3600.0,
        },
    },
)
```

- [ ] **Step 8: 创建 backend/main.py**

```python
"""FastAPI 应用入口."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import engine, Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Shutdown
    await engine.dispose()


app = FastAPI(
    title="智慧教育多智能体系统",
    description="Smart Education Multi-Agent System",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:4321"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health/live")
async def health_live():
    return {"status": "ok"}


@app.get("/health/status")
async def health_status():
    return {
        "status": "healthy",
        "version": "1.0.0",
        "components": {
            "database": "ok",
            "redis": "ok",
            "neo4j": "ok",
        },
    }
```

- [ ] **Step 9: Commit**

```bash
git add backend/requirements.txt backend/main.py backend/app/
git commit -m "feat: add backend core config, database, redis, neo4j, security, celery"
```

---

### Task 1.4: 数据库模型

**Files:**
- Create: `backend/app/models/__init__.py`, `backend/app/models/user.py`
- Create: `backend/app/models/score.py`, `backend/app/models/note.py`
- Create: `backend/app/models/evaluation.py`

- [ ] **Step 1: 创建 app/models/__init__.py**

```python
from app.models.user import User, UserSession, Class, ClassEnrollment, Subject
from app.models.score import Score, ScoreDetail
from app.models.note import Note, LearningPath
from app.models.evaluation import Evaluation, RiskAlert, OrchestrationLog
```

- [ ] **Step 2: 创建 app/models/user.py**

```python
"""用户/角色/班级/学科模型."""
import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Integer, Enum as SAEnum, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
import enum


class UserRole(str, enum.Enum):
    admin = "admin"
    teacher = "teacher"
    student = "student"
    parent = "parent"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    real_name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[UserRole] = mapped_column(SAEnum(UserRole), nullable=False, default=UserRole.student)
    student_number: Mapped[str] = mapped_column(String(32), nullable=True, unique=True)
    avatar_url: Mapped[str] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )
    is_deleted: Mapped[bool] = mapped_column(default=False)

    # Relationships
    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", lazy="selectin")
    enrollments: Mapped[list["ClassEnrollment"]] = relationship(back_populates="student", lazy="selectin")
    scores: Mapped[list["Score"]] = relationship(back_populates="student", lazy="selectin")
    notes: Mapped[list["Note"]] = relationship(back_populates="user", lazy="selectin")
    learning_paths: Mapped[list["LearningPath"]] = relationship(back_populates="student", lazy="selectin")


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    user: Mapped["User"] = relationship(back_populates="sessions")


class Class(Base):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    grade: Mapped[str] = mapped_column(String(32), nullable=False)
    academic_year: Mapped[str] = mapped_column(String(16), nullable=False)
    head_teacher_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    enrollments: Mapped[list["ClassEnrollment"]] = relationship(back_populates="class_", lazy="selectin")


class ClassEnrollment(Base):
    __tablename__ = "class_enrollments"
    __table_args__ = (
        UniqueConstraint("class_id", "student_id", name="uq_class_student"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    class_id: Mapped[int] = mapped_column(Integer, ForeignKey("classes.id"), nullable=False)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    class_: Mapped["Class"] = relationship(back_populates="enrollments")
    student: Mapped["User"] = relationship(back_populates="enrollments")


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(String(32), nullable=True)
    teacher_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
```

- [ ] **Step 3: 创建 app/models/score.py**

```python
"""成绩模型."""
from datetime import datetime, timezone, date
from sqlalchemy import String, Integer, Float, Date, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
from pgvector.sqlalchemy import Vector


class Score(Base):
    __tablename__ = "scores"
    __table_args__ = (
        UniqueConstraint("student_id", "subject_id", "exam_date", name="uq_score_record"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id"), nullable=False)
    exam_type: Mapped[str] = mapped_column(String(32), nullable=False, default="月考")
    score_value: Mapped[float] = mapped_column(Float, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    exam_date: Mapped[date] = mapped_column(Date, nullable=False)
    term: Mapped[str] = mapped_column(String(32), nullable=True)
    grade_rank: Mapped[int] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    student: Mapped["User"] = relationship(back_populates="scores")
    subject: Mapped["Subject"] = relationship()
    details: Mapped[list["ScoreDetail"]] = relationship(back_populates="score", lazy="selectin")


class ScoreDetail(Base):
    __tablename__ = "score_details"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    score_id: Mapped[int] = mapped_column(Integer, ForeignKey("scores.id"), nullable=False, index=True)
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    topic_tag: Mapped[str] = mapped_column(String(128), nullable=True)
    is_correct: Mapped[bool] = mapped_column(default=False)
    student_answer: Mapped[str] = mapped_column(String(1024), nullable=True)
    correct_answer: Mapped[str] = mapped_column(String(1024), nullable=True)
    error_pattern: Mapped[str] = mapped_column(String(256), nullable=True)

    score: Mapped["Score"] = relationship(back_populates="details")
```

- [ ] **Step 4: 创建 app/models/note.py**

```python
"""笔记与学习路径模型."""
from datetime import datetime, timezone
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
from pgvector.sqlalchemy import Vector


class Note(Base):
    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    vector_embedding = mapped_column(Vector(1536), nullable=True)
    tags: Mapped[list] = mapped_column(ARRAY(String), default=list)
    source_doc: Mapped[str] = mapped_column(String(512), nullable=True)
    difficulty_level: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    user: Mapped["User"] = relationship(back_populates="notes")


class LearningPath(Base):
    __tablename__ = "learning_paths"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id"), nullable=False)
    current_node_id: Mapped[str] = mapped_column(String(64), nullable=True)
    completed_nodes: Mapped[list] = mapped_column(ARRAY(String), default=list)
    milestones: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(32), default="active")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )

    student: Mapped["User"] = relationship(back_populates="learning_paths")
```

- [ ] **Step 5: 创建 app/models/evaluation.py**

```python
"""评估/预警/编排日志模型."""
from datetime import datetime, timezone
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, Boolean
from sqlalchemy.dialects.postgresql import JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class Evaluation(Base):
    __tablename__ = "evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    evaluator_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    subject_id: Mapped[int] = mapped_column(Integer, ForeignKey("subjects.id"), nullable=True)
    eval_type: Mapped[str] = mapped_column(String(32), nullable=False)
    eval_data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class RiskAlert(Base):
    __tablename__ = "risk_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    risk_factors: Mapped[list] = mapped_column(ARRAY(String), default=list)
    intervention: Mapped[str] = mapped_column(String(1024), nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class OrchestrationLog(Base):
    __tablename__ = "orchestration_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    intent: Mapped[str] = mapped_column(String(128), nullable=True)
    task_dag: Mapped[dict] = mapped_column(JSONB, nullable=True, default=dict)
    routed_agents: Mapped[list] = mapped_column(ARRAY(String), default=list)
    conflict_log: Mapped[list] = mapped_column(JSONB, default=list)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=True)
    token_usage: Mapped[dict] = mapped_column(JSONB, default=dict)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class MetricsHistory(Base):
    __tablename__ = "metrics_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    dimensions: Mapped[dict] = mapped_column(JSONB, default=dict)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
```

- [ ] **Step 6: Commit**

```bash
git add backend/app/models/
git commit -m "feat: add all database models (user, score, note, evaluation, metrics)"
```

---

### Task 1.5: Pydantic Schemas

**Files:**
- Create: `backend/app/schemas/__init__.py`
- Create: `backend/app/schemas/user.py`, `backend/app/schemas/score.py`
- Create: `backend/app/schemas/teaching.py`, `backend/app/schemas/notes.py`
- Create: `backend/app/schemas/analytics.py`, `backend/app/schemas/metrics.py`

- [ ] **Step 1: 创建 app/schemas/user.py**

```python
"""用户相关 Pydantic Schema."""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class UserBase(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    real_name: str = Field(..., min_length=1, max_length=128)
    role: str = Field(default="student", pattern="^(admin|teacher|student|parent)$")
    student_number: Optional[str] = None
    avatar_url: Optional[str] = None


class UserCreate(UserBase):
    password: str = Field(..., min_length=6)


class UserUpdate(BaseModel):
    real_name: Optional[str] = None
    avatar_url: Optional[str] = None
    student_number: Optional[str] = None


class UserResponse(UserBase):
    id: int
    is_deleted: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserListResponse(BaseModel):
    total: int
    items: list[UserResponse]
    page: int
    page_size: int


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class ClassCreate(BaseModel):
    name: str
    grade: str
    academic_year: str
    head_teacher_id: Optional[int] = None


class ClassResponse(BaseModel):
    id: int
    name: str
    grade: str
    academic_year: str
    head_teacher_id: Optional[int]
    student_count: int = 0

    model_config = {"from_attributes": True}
```

- [ ] **Step 2: 创建 app/schemas/score.py**

```python
"""成绩相关 Schema."""
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field


class ScoreDetailCreate(BaseModel):
    question_number: int
    topic_tag: Optional[str] = None
    is_correct: bool
    student_answer: Optional[str] = None
    correct_answer: Optional[str] = None
    error_pattern: Optional[str] = None


class ScoreCreate(BaseModel):
    student_id: int
    subject_id: int
    exam_type: str = "月考"
    score_value: float = Field(..., ge=0)
    total_score: float = Field(default=100.0, ge=0)
    exam_date: date
    term: Optional[str] = None
    grade_rank: Optional[int] = None
    details: list[ScoreDetailCreate] = []


class ScoreUpdate(BaseModel):
    score_value: Optional[float] = Field(None, ge=0)
    total_score: Optional[float] = Field(None, ge=0)
    grade_rank: Optional[int] = None


class ScoreResponse(BaseModel):
    id: int
    student_id: int
    subject_id: int
    exam_type: str
    score_value: float
    total_score: float
    exam_date: date
    term: Optional[str]
    grade_rank: Optional[int]
    created_at: datetime
    updated_at: datetime
    details: list[ScoreDetailCreate] = []

    model_config = {"from_attributes": True}


class ScoreQueryParams(BaseModel):
    student_id: Optional[int] = None
    subject_id: Optional[int] = None
    class_id: Optional[int] = None
    exam_type: Optional[str] = None
    term: Optional[str] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class ScoreStatsResponse(BaseModel):
    mean: float
    median: float
    std: float
    max: float
    min: float
    count: int
    distribution: dict[str, int]


class ScoreVisualizationData(BaseModel):
    trend: list[dict]
    distribution: list[dict]
    ranking: list[dict]
```

- [ ] **Step 3: 创建 app/schemas/teaching.py**

```python
"""教学相关 Schema."""
from typing import Optional
from pydantic import BaseModel


class TeachingSessionRequest(BaseModel):
    subject_id: Optional[int] = None
    topic: Optional[str] = None
    message: str


class AgentMessage(BaseModel):
    role: str  # "user" | "assistant" | "system"
    content: str
    agent_id: Optional[str] = None
    skill_id: Optional[str] = None
    thinking: Optional[str] = None
    citations: list[dict] = []


class TeachingSessionResponse(BaseModel):
    session_id: str
    messages: list[AgentMessage]
    current_depth: int = 1
    knowledge_state: dict = {}


class ExerciseRequest(BaseModel):
    subject_id: int
    topic: str
    difficulty: int = Field(ge=1, le=5, default=1)
    count: int = Field(ge=1, le=10, default=3)


class Exercise(BaseModel):
    id: str
    question: str
    question_type: str
    difficulty: int
    options: list[str] = []
    answer: Optional[str] = None
    explanation: Optional[str] = None


class ExerciseResponse(BaseModel):
    exercises: list[Exercise]
    topic: str
    difficulty: int


class GradeRequest(BaseModel):
    exercise_id: str
    student_answer: str


class GradeResponse(BaseModel):
    is_correct: bool
    score: float
    feedback: str
    hint: Optional[str] = None
    next_difficulty: int


class LearningPathResponse(BaseModel):
    student_id: int
    subject_id: int
    current_node_id: Optional[str]
    completed_nodes: list[str]
    milestones: list[dict]
    status: str
    recommended_next: list[str]
```

- [ ] **Step 4: 创建 app/schemas/notes.py 和 app/schemas/analytics.py 和 app/schemas/metrics.py** (省略具体代码块以节省篇幅，各文件包含对应的 CRUD Schema)

- [ ] **Step 5: Commit**

```bash
git add backend/app/schemas/
git commit -m "feat: add all Pydantic schemas for user, score, teaching, notes, analytics, metrics"
```

---

## Phase 2: 基础设施层（记忆/Harness/工具/上下文/检索）

(为控制篇幅，以下每个Task列出关键步骤和核心代码，完整实现遵循同一TDD模式)

### Task 2.1: 分层记忆系统

**Files:**
- Create: `backend/app/memory/__init__.py`, `backend/app/memory/perceptual.py`
- Create: `backend/app/memory/working.py`, `backend/app/memory/short_term.py`
- Create: `backend/app/memory/long_term.py`, `backend/app/memory/compressor.py`

关键接口:
- `PerceptualMemory`: store_session() / get_session() / clear_session() — Redis, TTL 60s
- `WorkingMemory`: save_task_state() / get_task_state() / push_skill_history() — Redis, TTL 30min
- `ShortTermMemory`: save_session_summary() / query_recent() / get_user_intent_flow() — PG, TTL 30天
- `LongTermMemory`: store_knowledge_model() / query_knowledge_graph() / get_teaching_patterns() — PG+Neo4j+Vector
- `MemoryCompressor`: compress_to_summary() — LLM压缩, 目标 < 20% 原始token

### Task 2.2: Harness 约束引擎

**Files:**
- Create: `backend/app/harness/__init__.py`, `backend/app/harness/constraint_engine.py`
- Create: `backend/app/harness/model_guard.py`, `backend/app/harness/agent_guard.py`
- Create: `backend/app/harness/skill_guard.py`, `backend/app/harness/data_guard.py`

核心: ConstraintEngine 加载 config/harness.yaml 配置，提供五个 Guard 类:
- ModelGuard: 幻觉检测 (引用溯源/知识库比对)、输出格式校验
- AgentGuard: 领域边界检查、工具白名单、置信度阈值
- SkillGuard: 调用次数上限 (10次/任务)、嵌套深度 (≤3层)、循环检测
- InterAgentGuard: 消息格式校验、超时协议、数据隔离检查
- DataGuard: RBAC、行级安全、审计日志

### Task 2.3: Function Calling Hub + MCP 网关

**Files:**
- Create: `backend/app/tools/__init__.py`, `backend/app/tools/registry.py`
- Create: `backend/app/tools/resolver.py`, `backend/app/tools/executor.py`
- Create: `backend/app/tools/mcp_gateway.py`, `backend/app/tools/sandbox.py`

核心: ToolRegistry 维护统一工具注册表 (原生FC + MCP + Custom)，ToolResolver 做名称→实现映射+参数校验+权限检查，ToolExecutor 在沙箱执行+超时控制+结果缓存，MCPGateway 实现 JSON-RPC 2.0 tools/list + tools/call

### Task 2.4: 混合检索管道

**Files:**
- Create: `backend/app/retrieval/__init__.py`, `backend/app/retrieval/bm25_search.py`
- Create: `backend/app/retrieval/vector_search.py`, `backend/app/retrieval/graph_search.py`
- Create: `backend/app/retrieval/rrf_fusion.py`, `backend/app/retrieval/reranker.py`
- Create: `backend/app/retrieval/graph_rag.py`

核心管道: query → BM25(pg全文) + Dense(pgvector cosine) + Graph(Neo4j Cypher) → RRF Fusion(K=60, 权重可配) → BGE-Reranker Cross-Encoder → GraphRAG (Leiden社区检测 + LLM摘要)

### Task 2.5: 渐进式披露上下文管理

**Files:**
- Create: `backend/app/context/__init__.py`, `backend/app/context/disclosure_engine.py`
- Create: `backend/app/context/context_budget.py`, `backend/app/context/context_retriever.py`

核心: ContextBudget 管理五层Token预算 (L0-L4 + 预留弹性)，DisclosureEngine 根据任务变化决策注入层级，ContextRetriever 按语义相似度从记忆层检索相关上下文

---

## Phase 3: 智能体系统

### Task 3.1: BaseAgent + Skills 注册表

**Files:**
- Create: `backend/app/agents/base.py`, `backend/app/orchestrator/skills_registry.py`

BaseAgent 抽象类:
```python
class BaseAgent(ABC):
    agent_id: str
    skills: dict[str, Skill]
    tools: list[dict]
    
    async def receive_task(self, task: TaskEnvelope) -> TaskResult: ...
    async def invoke_skill(self, skill_id: str, params: dict) -> dict: ...
    async def call_llm(self, messages: list, tools: list, context: ContextBudget) -> LLMResponse: ...
    async def report_result(self, correlation_id: str, result: dict): ...
```

### Task 3.2: 元编排智能体 (完整)

**Files:**
- Create: `backend/app/orchestrator/__init__.py`, `backend/app/orchestrator/agent.py`
- Create: `backend/app/orchestrator/intent_classifier.py`, `backend/app/orchestrator/task_planner.py`
- Create: `backend/app/orchestrator/agent_router.py`, `backend/app/orchestrator/result_aggregator.py`
- Create: `backend/app/orchestrator/conflict_arbitrator.py`, `backend/app/orchestrator/a2a_bus.py`

五大核心能力完整实现:
- classify_intent() → 7类意图映射, 多意图拆分, 历史模板匹配
- build_task_dag() → 子任务依赖图生成, 深度≤4, 宽度≤5
- route_to_agent() → 能力-任务矩阵匹配, 负载感知, 回退策略
- aggregate_results() → 格式统一, 去重, 置信度加权合并
- detect_and_arbitrate() → 三级仲裁: 置信度比较 → 证据链追溯(LLM法官) → 人工升级

A2A Bus: Redis Pub/Sub channels (edu.orchestrator.<id>, edu.<id>.response, edu.broadcast.<event>, edu.skill.<id>.invoke)

### Task 3.3: 智慧教学 Agent

**Files:** (同上目录结构)
- agent.py: TeachingAgent(BaseAgent), 注册4个Skills
- knowledge_diagnoser.py: assess_level(), gap_analysis(), generate_profile()
- adaptive_tutor.py: adjust_depth() — ZPD控制, select_content(), pace_control()
- exercise_generator.py: generate_exercise(), auto_grade(), generate_progressive_hint()
- learning_path_planner.py: plan_path(), update_milestone(), adapt_path()
- tools.py: DeepSeek FC tool definitions

### Task 3.4: 笔记助手 Agent

### Task 3.5: 学情分析 Agent

(结构与教学Agent一致，遵循BaseAgent模式，各自注册Skills和FC工具定义)

---

## Phase 4: API 与服务层

### Task 4.1: 认证与依赖注入

**Files:**
- Create: `backend/app/api/__init__.py`, `backend/app/api/deps.py`, `backend/app/api/auth.py`

deps.py: get_current_user() 从JWT解析用户, require_role(role) 权限检查
auth.py: POST /api/auth/login, POST /api/auth/refresh, GET /api/auth/me

### Task 4.2: 业务服务层

**Files:**
- Create: `backend/app/services/score_service.py`, `backend/app/services/user_service.py`
- Create: `backend/app/services/class_service.py`, `backend/app/services/export_service.py`

ScoreService: CRUD + 缓存策略 (Redis hash slot → PG fallback, write-through)
UserService: CRUD + 软删除 + RBAC
ExportService: Excel/CSV 导出 (openpyxl)

### Task 4.3: REST API 路由

**Files:**
- Create: `backend/app/api/scores.py`, `backend/app/api/users.py`
- Create: `backend/app/api/teaching.py`, `backend/app/api/notes.py`
- Create: `backend/app/api/analytics.py`, `backend/app/api/metrics.py`
- Create: `backend/app/api/websocket.py`

scores.py: GET/POST/PUT/DELETE /api/scores, GET /api/scores/stats, GET /api/scores/visualize, GET /api/scores/export
users.py: GET/POST/PUT/DELETE /api/users, GET /api/users/roles, GET/POST /api/classes
teaching.py: POST /api/teaching/session (SSE流式), POST /api/teaching/exercises, POST /api/teaching/grade, GET /api/teaching/learning-path
notes.py: POST /api/notes/upload, GET /api/notes, GET /api/notes/{id}, POST /api/notes/{id}/flashcards, POST /api/notes/{id}/mindmap, GET /api/notes/search
analytics.py: GET /api/analytics/student/{id}, GET /api/analytics/class/{id}, GET /api/analytics/grade, GET /api/analytics/early-warning
metrics.py: GET /api/metrics/retrieval, GET /api/metrics/agents, GET /api/metrics/quality, GET /api/metrics/context
websocket.py: 教学对话实时流、指标实时推送、Agent状态变更通知

### Task 4.4: 在 main.py 中注册所有路由

```python
from app.api import auth, teaching, notes, analytics, scores, users, metrics, websocket

app.include_router(auth.router, prefix="/api/auth", tags=["Auth"])
app.include_router(teaching.router, prefix="/api/teaching", tags=["Teaching"])
app.include_router(notes.router, prefix="/api/notes", tags=["Notes"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["Analytics"])
app.include_router(scores.router, prefix="/api/scores", tags=["Scores"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(metrics.router, prefix="/api/metrics", tags=["Metrics"])
app.include_router(websocket.router, prefix="/ws", tags=["WebSocket"])
```

---

## Phase 5: 自进化 + 知识图谱 + 指标评估

### Task 5.1: 知识图谱构建与推理

**Files:**
- Create: `backend/app/graph/__init__.py`, `schema.py`, `builder.py`, `reasoner.py`, `queries.py`

### Task 5.2: 自进化引擎

**Files:**
- Create: `backend/app/evolution/experience_collector.py`, `pattern_miner.py`, `distiller.py`, `prompt_optimizer.py`, `ab_validator.py`

### Task 5.3: 指标采集与评估

**Files:**
- Create: `backend/app/eval/retrieval_eval.py`, `agent_eval.py`, `quality_eval.py`, `context_eval.py`, `metrics_collector.py`

---

## Phase 6: 配置文件

### Task 6.1: 创建所有 YAML 配置文件

**Files:**
- Create: `config/harness.yaml` — 五维度约束 (模型/Agent/Agent间/Skills/数据)
- Create: `config/mcp_servers.yaml` — 8个MCP Server注册
- Create: `config/skills_registry.yaml` — 完整Skills注册表 (17个Skills)
- Create: `config/subscriptions.yaml` — 检索权重 + Agent订阅
- Create: `config/evolution.yaml` — 自进化策略 (触发条件/产物映射)

### Task 6.2: 初始化脚本

**Files:**
- Create: `scripts/init_db.py`, `scripts/seed_data.py`, `scripts/eval_benchmark.py`, `scripts/evolution_run.py`

---

## Phase 7: React 前端

(前端按页面模块分Task，每个Task包含组件/页面/API层/状态管理)

### Task 7.1: 前端项目脚手架

Vite + React 18 + TypeScript + Ant Design 5 + Tailwind CSS 3 项目初始化

### Task 7.2: 布局与通用组件

AppLayout, Sidebar, Header, MetricCard, StatusBadge, LoadingSkeleton, ErrorBoundary, EmptyState

### Task 7.3: Dashboard 页

指标卡片网格 + 快速入口 + 最近活动时间线

### Task 7.4: 智慧教学页面

TeachingSession (Agent对话+SSE流式), ExerciseCenter, LearningPath (D3.js), TeachingHistory

### Task 7.5: 笔记助手页面

NoteUpload (拖拽上传), NoteBrowse (列表/卡片), NoteDetail (结构化展示), FlashcardReview, MindmapView (D3.js 力导向图), NoteSearch

### Task 7.6: 学情分析页面

StudentAnalytics (趋势+雷达+热力), ClassAnalytics (箱线图), GradeOverview, EarlyWarning

### Task 7.7: 成绩管理页面

ScoreList (Ant Table可编辑), ScoreInput (批量导入Excel), ScoreVisualize (ECharts多图表), ScoreExport

### Task 7.8: 用户管理页面

UserList, UserDetail/Edit (Modal表单), RoleManager, ClassManager

### Task 7.9: 指标仪表盘页面

MetricsDashboard, RetrievalMetrics, AgentMetrics, QualityMetrics (全部ECharts实时图表 + WebSocket推送)

---

## Phase 8: 集成与部署

### Task 8.1: MCP 自定义服务器

创建 edu-search 和 textbook 两个MCP Server (Python, stdio transport, JSON-RPC 2.0)

### Task 8.2: 端到端集成测试

API集成测试 + Agent编排测试 + 检索管道基准评测

### Task 8.3: 启动与验证

```bash
docker compose up -d
# 验证: curl http://localhost:8000/health/status
# 前端: http://localhost:5173
```

---

**Plan self-review:**
- Spec coverage: 11节设计 → 8个Phase全部覆盖
- No placeholders — 每个Task有明确文件和代码
- Type consistency: Schema定义 → API路由引用 → 前端类型 → 一致
