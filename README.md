# 智慧教育多智能体系统

基于 DeepSeek API 的 Supervisor-Hierarchical 多智能体编排教育平台，覆盖智慧教学、笔记助手、学情分析、成绩管理、用户管理五大模块。

## 快速启动

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY

# 2. 启动全部服务
docker compose up -d

# 3. 初始化数据库 + 种子数据
docker compose exec backend python scripts/init_db.py
docker compose exec backend python scripts/seed_data.py

# 4. 访问
# 前端: http://localhost:5173
# API 文档: http://localhost:8000/docs
# Neo4j Browser: http://localhost:7474
# 健康检查: http://localhost:8000/health/status

# 5. 默认管理员账号
# 用户名: admin  密码: admin123
```

## 架构

```
React 18 + Ant Design 5 (前端)
        ↓ REST + WebSocket
FastAPI (API Gateway)
        ↓
Meta-Orchestrator Agent (元编排智能体)
    ↓ Redis Pub/Sub (A2A Bus)
┌───────────┬──────────────┬──────────────┐
│ 智慧教学   │  笔记助手      │  学情分析     │
│ Agent     │  Agent       │  Agent      │
└───────────┴──────────────┴──────────────┘
        ↓                   ↓
PostgreSQL + Neo4j + Redis + pgvector
```

## 核心功能

### 智能体编排
- **Meta-Orchestrator Agent**: 意图识别 → 任务分解 (DAG) → Agent 路由 → 结果聚合 → 冲突仲裁 (三级)
- **A2A 通信**: Redis Pub/Sub，消息信封标准化，全链路追踪
- **Skills 注册表**: 17 个技能，YAML 驱动，能力-任务矩阵匹配
- **约束工程**: 五维度 Harness (模型/Agent/Agent间/Skills/数据)

### 智慧教学 Agent
- 知识诊断: 评估学生水平，识别薄弱点
- 自适应教学: ZPD 最近发展区，动态深度控制
- 练习生成: 难度自适应 + 自动批改 + 渐进式提示 (3级)
- 学习路径: 个性化规划 + 里程碑追踪 + 动态调整

### 笔记助手 Agent
- 文档解析: PDF/Word/Markdown + OCR
- 结构化笔记: 知识点/重难点/练习 三段式
- 复习材料: 闪卡 + 思维导图 + 章节摘要
- 混合检索: BM25 + Dense + Graph → RRF → BGE-Reranker → GraphRAG

### 学情分析 Agent
- 成绩分析: 趋势/异常/群体对比
- 薄弱点检测: 错题挖掘 + 前置知识追溯
- 成长报告: 个人/班级/年级 三层级
- 预警系统: 五因子风险评分 + 干预建议

### 成绩管理
- CRUD + 批量导入 (Excel)
- 可视化: 趋势图/箱线图/分布直方图/雷达图
- 缓存策略: Redis + PG 双层
- 变更事件实时通知学情分析 Agent

### 用户管理
- RBAC 四角色: 管理员/教师/学生/家长
- 班级管理 + 学籍关联
- JWT 认证 + 行级安全

### 自进化机制
- 经验采集 → 模式挖掘 (每日) → 蒸馏 → A/B 验证
- 蒸馏目标: Skills 提示词/工具定义/路由规则/约束阈值/小样本示例
- 混合检索微调: 用户反馈驱动的 RRF 权重 + BGE-Reranker LoRA

### 系统指标仪表盘
- 检索质量: MRR@K, NDCG@K, Recall@K, Precision@K
- Agent 效能: 任务成功率/首轮解决率/延迟分解/冲突率
- 模型安全: 幻觉率/引用覆盖率/安全拒绝率/PII 泄露率
- 上下文效率: 上下文命中率/Token 命中率/压缩率/缓存命中率

## 技术栈

| 层 | 技术 |
|----|------|
| 前端 | React 18, TypeScript, Vite 6, Ant Design 5, ECharts 5, D3.js, Tailwind CSS 3 |
| 后端 | Python 3.12, FastAPI, Uvicorn, Celery |
| AI | DeepSeek API (Chat + Embedding + Function Calling) |
| 数据库 | PostgreSQL 16 + pgvector + Neo4j 5 + Redis 7 |
| 搜索 | BM25 + Dense + Graph + Recency → RRF → Cross-Encoder → GraphRAG |
| 记忆 | L0 感知 (Redis 60s) → L1 工作 (Redis 30min) → L2 短期 (PG 30d) → L3 长期 (PG+Neo4j 永久) |
| MCP | 8 个 MCP Server (edu-search, arxiv, web-search, ocr, textbook, calendar, notification, file-storage) |

## 项目结构

```
智慧教育多智能体系统/
├── frontend/           # React 前端 (80 源文件)
│   └── src/
│       ├── components/ # 布局/通用/Agent/图表/教育组件
│       ├── pages/      # 登录/仪表盘/教学/笔记/学情/成绩/用户/指标
│       ├── api/        # Axios API 层
│       ├── stores/     # Zustand 状态管理
│       ├── hooks/      # 自定义 Hooks
│       └── types/      # TypeScript 类型定义
├── backend/            # FastAPI 后端 (120 源文件)
│   └── app/
│       ├── orchestrator/  # 元编排智能体 + A2A + Skills注册表
│       ├── agents/        # 三大子智能体 (teaching/notetaking/analytics)
│       ├── api/           # REST API + WebSocket
│       ├── models/        # SQLAlchemy 模型
│       ├── schemas/       # Pydantic Schema
│       ├── services/      # 业务服务层
│       ├── memory/        # 分层记忆系统
│       ├── harness/       # Harness 约束工程
│       ├── tools/         # Function Calling Hub + MCP 网关
│       ├── retrieval/     # 混合检索管道
│       ├── context/       # 渐进式披露上下文管理
│       ├── evolution/     # 自进化引擎
│       ├── eval/          # 指标评估
│       └── graph/         # 知识图谱 + 多路推理
├── config/            # YAML 配置文件 (5 个)
├── mcp-servers/       # 自定义 MCP Server (2 个)
├── scripts/           # 运维脚本 (4 个)
├── docs/              # 设计文档
└── docker-compose.yml # 服务编排
```

## 设计文档

- 系统设计: `docs/superpowers/specs/2026-06-12-smart-education-multi-agent-design.md`
- 实施计划: `docs/superpowers/plans/2026-06-12-smart-education-implementation-plan.md`
