"""Teaching Agent Function-Calling Tool Definitions."""

TEACHING_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "assess_student_level",
            "description": "评估学生对特定知识点的掌握水平，查询成绩记录并计算加权评分",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {
                        "type": "integer",
                        "description": "学生ID",
                    },
                    "subject_id": {
                        "type": "integer",
                        "description": "学科ID",
                    },
                    "topic": {
                        "type": "string",
                        "description": "知识点主题（可选，为空则评估整个学科）",
                    },
                },
                "required": ["student_id", "subject_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_knowledge_graph",
            "description": "查询知识图谱中的概念节点及其先修/后继关系",
            "parameters": {
                "type": "object",
                "properties": {
                    "subject_id": {
                        "type": "integer",
                        "description": "学科ID",
                    },
                    "concepts": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "要查询的概念名称列表",
                    },
                    "max_depth": {
                        "type": "integer",
                        "description": "最大关系深度",
                        "default": 3,
                    },
                },
                "required": ["concepts"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_exercise",
            "description": "生成练习题，支持选择题、简答题、论述题三种题型及 1-5 级难度",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "知识点主题",
                    },
                    "difficulty": {
                        "type": "integer",
                        "description": "难度级别 1-5",
                        "minimum": 1,
                        "maximum": 5,
                    },
                    "count": {
                        "type": "integer",
                        "description": "生成题目数量",
                        "default": 3,
                    },
                    "types": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": ["multiple_choice", "short_answer", "essay"],
                        },
                        "description": "题型列表，默认混合",
                    },
                },
                "required": ["topic", "difficulty"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "auto_grade_answer",
            "description": "自动批改学生答案，返回评分、反馈和错误分析",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "题目内容",
                    },
                    "student_answer": {
                        "type": "string",
                        "description": "学生答案",
                    },
                    "rubric": {
                        "type": "string",
                        "description": "评分标准",
                    },
                },
                "required": ["question", "student_answer", "rubric"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_hint",
            "description": "为题目生成渐进式提示（1=方向引导，2=部分思路，3=近乎答案）",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "题目内容",
                    },
                    "student_answer": {
                        "type": "string",
                        "description": "学生当前答案（可选，用于针对性提示）",
                    },
                    "level": {
                        "type": "integer",
                        "description": "提示级别 1-3",
                        "minimum": 1,
                        "maximum": 3,
                    },
                },
                "required": ["question", "level"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_learning_path",
            "description": "更新学生学习路径中的节点完成状态",
            "parameters": {
                "type": "object",
                "properties": {
                    "path_id": {
                        "type": "integer",
                        "description": "学习路径ID",
                    },
                    "node_id": {
                        "type": "string",
                        "description": "节点ID",
                    },
                    "status": {
                        "type": "string",
                        "enum": ["active", "completed", "paused"],
                        "description": "节点状态",
                    },
                },
                "required": ["path_id", "node_id", "status"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_edu_resources",
            "description": "搜索教育资源（课件、视频、习题集、文章等）",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索关键词",
                    },
                    "resource_type": {
                        "type": "string",
                        "enum": ["video", "article", "exercise", "courseware", "all"],
                        "description": "资源类型过滤",
                    },
                    "subject_id": {
                        "type": "integer",
                        "description": "学科ID（可选）",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "最大结果数",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
]
