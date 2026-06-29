"""Analytics Agent Function-Calling Tool Definitions."""
ANALYTICS_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "analyze_score_trend",
            "description": "分析学生成绩趋势，包括移动平均和预测",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "integer", "description": "学生ID"},
                    "subject_id": {"type": "integer", "description": "学科ID"},
                    "days": {"type": "integer", "description": "分析天数范围", "default": 90},
                },
                "required": ["student_id", "subject_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "detect_anomalies",
            "description": "检测成绩异常（突降、离群值等）",
            "parameters": {
                "type": "object",
                "properties": {
                    "scores": {"type": "array", "items": {"type": "object"}, "description": "成绩数据列表"},
                    "method": {
                        "type": "string",
                        "enum": ["iqr", "zscore", "percent_drop"],
                        "description": "检测方法",
                    },
                },
                "required": ["scores"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mine_error_patterns",
            "description": "挖掘学生的错误模式，识别薄弱知识点",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "integer", "description": "学生ID"},
                    "subject_id": {"type": "integer", "description": "学科ID"},
                    "min_frequency": {"type": "integer", "description": "最小错误频率", "default": 2},
                },
                "required": ["student_id", "subject_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cluster_weaknesses",
            "description": "对学生群体进行薄弱点聚类分析",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_ids": {"type": "array", "items": {"type": "integer"}, "description": "学生ID列表"},
                    "subject_id": {"type": "integer", "description": "学科ID"},
                },
                "required": ["student_ids", "subject_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_growth_report",
            "description": "生成学生或班级的成长报告",
            "parameters": {
                "type": "object",
                "properties": {
                    "target_type": {"type": "string", "enum": ["student", "class", "grade"], "description": "报告类型"},
                    "target_id": {"type": "integer", "description": "目标ID（学生ID/班级ID）"},
                    "subject_id": {"type": "integer", "description": "学科ID"},
                    "grade": {"type": "string", "description": "年级（当target_type=grade时需要）"},
                },
                "required": ["target_type", "target_id", "subject_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_risk_score",
            "description": "计算学生学业风险评分",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "integer", "description": "学生ID"},
                    "include_details": {"type": "boolean", "description": "是否包含详细因子分解", "default": False},
                },
                "required": ["student_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_cohorts",
            "description": "对比学生在班级/年级中的表现",
            "parameters": {
                "type": "object",
                "properties": {
                    "student_id": {"type": "integer", "description": "学生ID"},
                    "class_id": {"type": "integer", "description": "班级ID"},
                    "subject_id": {"type": "integer", "description": "学科ID"},
                },
                "required": ["student_id", "class_id", "subject_id"],
            },
        },
    },
]
