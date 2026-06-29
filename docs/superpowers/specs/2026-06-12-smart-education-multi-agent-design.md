# 智慧教育多智能体系统 — 系统设计文档

> 设计日期: 2026-06-12 | 版本: 1.0.0 | 状态: 已确认

---

## 目录

1. [系统总览与架构](#一系统总览与架构)
2. [Meta-Orchestrator 元编排智能体](#二meta-orchestrator-元编排智能体)
3. [三大子智能体详细设计](#三三大子智能体详细设计)
4. [数据管理层](#四数据管理层)
5. [分层记忆 + 自进化机制](#五分层记忆--自进化机制)
6. [Function Calling + MCP 协议](#六function-calling--mcp-协议)
7. [上下文管理 + Harness 约束工程](#七上下文管理--harness-约束工程)
8. [GraphRAG + 知识图谱推理](#八graphrag--知识图谱推理)
9. [系统指标量化评估](#九系统指标量化评估)
10. [前端设计](#十前端设计)
11. [目录结构 + 部署配置](#十一目录结构--部署配置)

---

## 一、系统总览与架构

### 1.1 架构选型

**方案: 模块化单体 + 异步 Agent 工作池**

- 单一 FastAPI 应用，内部按模块清晰分层
- 各 Agent 为独立的 async worker，通过 Redis Pub/Sub 实现 A2A
- 共享数据库连接池，每个模块有独立的 Repository 层
- 可后续拆分为微服务

### 1.2 整体分层架构

```
前端 (React 18 + Ant Design 5) → API Gateway (FastAPI)
  → Meta-Orchestrator Agent (元编排)
    → Redis Pub/Sub (A2A)
      → [智慧教学 Agent | 笔记助手 Agent | 学情分析 Agent]
        → [Function Calling Hub | MCP Gateway | Memory Manager]
          → [PostgreSQL | Redis | Neo4j | pgvector]
```

### 1.3 模块边界

| 模块 | 类型 | 核心职责 |
|------|------|----------|
| Meta-Orchestrator | 编排层 | 意图识别 → 任务分解 → Agent路由 → 结果聚合 → 冲突仲裁 |
| 智慧教学 Agent | 子智能体 | 自适应教学、知识诊断、学习路径规划 |
| 笔记助手 Agent | 子智能体 | 文档解析、结构化笔记、复习材料生成 |
| 学情分析 Agent | 子智能体 | 成绩诊断、薄弱点检测、成长报告、预警 |
| 成绩管理 | 数据管理 | 成绩CRUD、可视化、报表导出 |
| 用户管理 | 数据管理 | 用户CRUD、角色权限、班级管理 |

### 1.4 技术栈

| 层 | 选型 |
|----|------|
| 前端 | React 18 + Vite + TypeScript + Ant Design 5 + ECharts + D3.js |
| 后端 | Python 3.12 + FastAPI + Celery |
| AI | DeepSeek API (Chat + Embedding + Function Calling) |
| 数据库 | PostgreSQL 16 + pgvector + Neo4j 5 + Redis 7 |
| 消息 | Redis Pub/Sub (A2A) |
| 检索 | BM25 + Dense + Graph → RRF → BGE-Reranker → GraphRAG |

---

## 二、Meta-Orchestrator 元编排智能体

### 2.1 五大核心能力

1. **意图识别**: 文本分类 + 语义匹配 → 多意图拆分 + 歧义消解
2. **任务分解**: DAG 生成 + 依赖排序 + 优先级 + 并行判定
3. **Agent 路由**: 能力匹配 + Skills 匹配 + 负载感知 + 回退策略
4. **结果聚合**: 格式统一 + 去重 + 置信度加权 + 补全判定
5. **冲突仲裁**: 矛盾检测 → 置信度比较 → 证据链追溯 → 人工升级

### 2.2 意图识别流程

```
用户输入 → 第一阶段: 快速分类 (映射到7个顶层意图)
         → 第二阶段: 复合意图拆分 (跨域场景)
         → 第三阶段: 意图嵌入 → 匹配历史成功模板 (复用经验)
```

7个顶层意图: `[智慧教学, 笔记助手, 学情分析, 成绩管理, 用户管理, 跨域复合, 闲聊]`

### 2.3 Skills 注册表

Skills Registry 是元编排器与子智能体的核心契约:

- **meta.orchestrator**: intent_classifier, task_planner, agent_router, result_aggregator, conflict_arbitrator
- **agent.teaching**: knowledge_diagnoser, adaptive_tutor, exercise_generator, learning_path_planner
- **agent.notetaking**: doc_parser, note_structurer, review_generator, knowledge_retriever
- **agent.analytics**: performance_analyzer, weakness_detector, growth_reporter, early_warning

### 2.4 A2A 通信协议

- **Transport**: Redis Pub/Sub
- **Channels**: `edu.orchestrator.<agent_id>`, `edu.<agent_id>.response`, `edu.broadcast.<event_type>`, `edu.skill.<skill_id>.invoke`
- **Envelope**: msg_id, correlation_id, from, to, type, task, skills, context, priority, deadline, trace_id

### 2.5 Harness 约束 (元编排器)

| 约束项 | 阈值 |
|--------|------|
| 最大任务分解深度 | 4 层 |
| 单次编排 Agent 上限 | 5 个 |
| 意图识别置信度下限 | 0.7 |
| 聚合超时 | 30s |
| 仲裁升级阈值 | 置信度差 < 0.15 |
| Skills 调用上限/任务 | 10 次 |

---

## 三、三大子智能体详细设计

### 3.1 智慧教学 Agent

- **知识诊断器**: 评估学生知识水平，识别薄弱点
- **自适应导师**: 基于 ZPD 最近发展区动态调整教学深度
- **练习生成器**: 难度自适应 + 自动批改 + 渐进式提示
- **学习路径规划器**: 个性化路径 + 里程碑追踪 + 动态调整

自适应深度控制:
- 正确率 > 90% → depth += 1 (深化拓展)
- 70-90% → depth 不变
- 40-70% → depth -= 1
- < 40% → 重回基础 + gap_analysis

### 3.2 笔记助手 Agent

- **文档解析器**: 支持 PDF/Word/Markdown/PPT + OCR
- **笔记结构化**: 三段式输出 (知识点/重难点/练习)
- **复习材料生成**: 闪卡 + 思维导图 + 章节摘要
- **知识检索增强**: GraphRAG + 混合检索 + 跨笔记关联

### 3.3 学情分析 Agent

- **成绩分析器**: 趋势分析 + 异常检测 + 群体对比
- **薄弱点检测**: 错题模式挖掘 + 薄弱点聚类 + 前置知识追溯
- **成长报告生成**: 个人/班级/年级三层级
- **预警系统**: 风险评分 + 干预建议 + 进度监控

分析维度: 成绩趋势、知识薄弱点、错误模式、能力对比、进步追踪、风险预警

---

## 四、数据管理层

### 4.1 核心数据表

- **users**: 用户 (含角色枚举: admin/teacher/student/parent)
- **classes**: 班级 (含年级、学年、班主任)
- **class_enrollments**: 班级-学生关联
- **subjects**: 学科
- **scores**: 成绩 (含考试类型、分数、排名)
- **score_details**: 成绩明细 (逐题得分/对错/错因)
- **knowledge_graph**: 知识图谱节点 (含 pgvector 嵌入)
- **learning_paths**: 学习路径
- **notes**: 笔记 (JSONB 内容 + pgvector 嵌入)
- **evaluations**: 学情评估
- **risk_alerts**: 风险预警
- **orchestration_logs**: 编排日志 (含 DAG/延迟/Token 用量)

### 4.2 缓存策略

```
成绩查询 → Redis (学生ID哈希槽, TTL 5min)
         → 未命中 → PostgreSQL → 写回 Redis
         → 成绩变更 → 删除对应键 + 通知学情分析 Agent
```

### 4.3 RBAC 角色权限

| 权限 | Admin | Teacher | Student | Parent |
|------|-------|---------|---------|--------|
| 用户管理 CRUD | ✅ | ❌ | ❌ | ❌ |
| 成绩录入/修改 | ✅ | ✅ | ❌ | ❌ |
| 成绩查看 | ✅ | ✅ | ✅(自己) | ✅(子女) |
| 教学功能 | ✅ | ✅ | ✅ | ❌ |
| 学情分析 | ✅ | ✅(班级) | ✅(自己) | ✅(子女) |

### 4.4 数据同步

写操作 → PostgreSQL (主库) → Redis Streams (变更事件) → 学情分析 Agent (实时订阅) → Neo4j (关系更新)

---

## 五、分层记忆 + 自进化机制

### 5.1 四层记忆架构

| 层级 | 存储 | TTL | 内容 |
|------|------|-----|------|
| L0 感知记忆 | Redis | 60s | 当前会话上下文窗口、推理中间状态 |
| L1 工作记忆 | Redis | 30min | 跨轮次任务状态、Skills调用历史 |
| L2 短期记忆 | PostgreSQL | 30天 | 会话摘要、用户行为序列、任务模板 |
| L3 长期记忆 | PG+Neo4j+Vector | 永久 | 知识模型、关系网络、精炼提示词、教学模式库 |

### 5.2 自进化管道

经验采集 (每次编排完成) → 模式挖掘 (每日定时) → 经验蒸馏 (生成改进建议 + A/B验证) → 知识沉淀 (更新 Skills/Harness/Routing)

### 5.3 混合检索微调

用户反馈 (点击/收藏/引用/忽略) → 正负样本构建 → BGE-Reranker LoRA 微调 + RRF 权重贝叶斯优化

默认权重: BM25=0.4, Vector=0.35, Graph=0.25

---

## 六、Function Calling + MCP 协议

### 6.1 Function Calling Hub

三层工具架构:
1. **原生 Functions**: DeepSeek FC 原生定义的内部工具
2. **MCP Tools**: 通过 MCP 协议接入的外部工具
3. **Custom Tools**: 自定义 Python 实现

核心流程: Tool Registry → Tool Resolver (参数校验/权限检查) → Tool Executor (沙箱/超时/缓存)

### 6.2 MCP 集成

MCP Servers: edu-search, arxiv, web-search, ocr, textbook, calendar, notification, file-storage

协议适配: JSON-RPC 2.0, tools/list + tools/call, stdio/HTTP SSE/WebSocket

---

## 七、上下文管理 + Harness 约束工程

### 7.1 渐进式披露

五层注入 (DeepSeek 128K 窗口, 教育场景上限 32K):

| 层级 | Token 预算 |
|------|-----------|
| L0 系统级 Prompt | ≤ 500 |
| L1 任务级 Prompt | ≤ 800 |
| L2 上下文快照 | ≤ 1,500 |
| L3 工具返回 | ≤ 2,000 |
| L4 用户交互 | ≤ 1,000 |
| 预留弹性 | ≤ 26,200 |

### 7.2 Harness 五维度约束

1. **模型层**: 幻觉防护 (引用溯源/知识库比对) + 输出质量 + 安全围栏
2. **Agent 层**: 行为边界 + 工具权限白名单 + 质量控制
3. **Agent 间**: 通信契约 + 数据隔离 + DAG 顺序保证
4. **Skills 层**: 10次/任务上限 + 嵌套 ≤3层 + 循环检测
5. **数据层**: RBAC + 行级安全 + 审计追踪

---

## 八、GraphRAG + 知识图谱推理

### 8.1 知识图谱三个子图

1. **学科知识图谱**: 学科 → 章节 → 知识点 (含前置关系、难度、常见错误概念)
2. **学生认知图谱**: 学生 → 掌握/挣扎的知识点 (含置信度、错误率)
3. **笔记-知识关联**: 笔记 → 覆盖的知识点 (含相关度)

### 8.2 GraphRAG 检索流程

查询 → BM25 + Dense(pgvector) + Graph(Neo4j) → RRF Fusion → BGE-Reranker 精排 → Leiden 社区检测 → LLM 社区摘要 → 最终结果

### 8.3 多路推理引擎

1. **前置知识追溯**: 错误 → 追溯前置依赖 → 定位根因
2. **错误模式匹配**: 错题 → 聚类 → 匹配已知模式
3. **类比推理**: 相似学生画像 → 借鉴成功干预方案
4. **教学法推理**: 知识点类型 → 推荐教学策略
5. **反事实推理**: 预测干预效果

---

## 九、系统指标量化评估

### 9.1 评估维度

| 维度 | 核心指标 |
|------|----------|
| 检索质量 | MRR@K, NDCG@K, Recall@K, Precision@K |
| Agent 效能 | 任务成功率、首轮解决率、平均延迟、冲突率 |
| 模型安全 | 幻觉率、引用覆盖率、安全拒绝率、PII泄露率 |
| 上下文效率 | 上下文命中率、Token命中率、压缩率、缓存命中率 |
| 用户满意度 | 显式反馈 👍/👎、任务完成率、回退率、NPS |

### 9.2 指标采集

各模块 → Redis Streams → Celery Beat Worker → PostgreSQL metrics_history → 前端仪表盘 (WebSocket 实时推送)

---

## 十、前端设计

### 10.1 技术栈

React 18 + TypeScript + Vite 6 + Ant Design 5 + ECharts 5 + D3.js + Zustand + React Router 6 + Tailwind CSS 3 + KaTeX

### 10.2 页面路由

- `/login` — 登录
- `/dashboard` — 主仪表盘
- `/teaching/*` — 智慧教学 (会话/练习/学习路径/历史)
- `/notes/*` — 笔记助手 (上传/浏览/详情/闪卡/思维导图/搜索)
- `/analytics/*` — 学情分析 (学生/班级/年级/预警)
- `/scores/*` — 成绩管理 (列表/录入/可视化/导出)
- `/users/*` — 用户管理 (列表/详情/角色/班级)
- `/metrics/*` — 系统指标仪表盘

### 10.3 设计语言

- 主色调: #4F46E5 (靛蓝)
- 辅助: #06B6D4 (青)
- 状态色: 绿(成功) / 琥珀(预警) / 红(错误)
- 间距: 4px 栅格
- 字体: Inter + 思源黑体, 14px base
- 支持亮色/暗色双主题

---

## 十一、目录结构 + 部署配置

### 11.1 后端核心目录

```
backend/app/
├── core/          # 配置/安全/数据库
├── orchestrator/  # 元编排智能体 + A2A + Skills注册表
├── agents/        # 子智能体 (teaching/notetaking/analytics)
├── api/           # REST API 路由
├── models/        # SQLAlchemy 模型
├── services/      # 业务服务
├── retrieval/     # 混合检索管道
├── memory/        # 分层记忆
├── evolution/     # 自进化引擎
├── tools/         # Function Calling Hub + MCP
├── context/       # 渐进式披露管理
├── harness/       # 约束工程
├── eval/          # 指标采集与评估
└── graph/         # 知识图谱
```

### 11.2 服务编排

Docker Compose 服务: frontend, backend, postgres (pgvector), neo4j, redis, reranker, celery_worker, celery_beat

### 11.3 核心依赖

FastAPI 0.115, SQLAlchemy 2.0, asyncpg, pgvector, redis 5.2, neo4j 5.27, openai 1.55 (DeepSeek 兼容), celery 5.4, sentence-transformers 3.3, rank-bm25, pydantic 2.10

---

## 附录: 设计决策记录

| 决策 | 选择 | 理由 |
|------|------|------|
| 架构模式 | 模块化单体 | 开发效率高，模块边界清晰，可后续拆分 |
| LLM | DeepSeek | 成本低，中文能力强，FC可用 |
| A2A 通信 | Redis Pub/Sub | 轻量、低延迟、与现有Redis复用 |
| 前端框架 | React + Ant Design | 组件库丰富，适合数据密集型应用 |
| 检索精排 | BGE-Reranker | 中文语义理解优秀，支持LoRA微调 |
| 图谱数据库 | Neo4j | 教育知识天然图结构，Cypher表达力强 |
| 实时推送 | WebSocket | 对话场景 + 指标实时更新需要 |
