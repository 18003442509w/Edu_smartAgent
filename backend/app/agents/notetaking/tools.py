"""Notetaking Agent Function-Calling Tool Definitions."""
NOTETAKING_TOOLS = [
    {
        "name": "parse_document",
        "description": "解析文档（支持PDF、DOCX、Markdown和图片OCR）",
        "parameters": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "文档文件路径"},
                "file_type": {
                    "type": "string",
                    "enum": ["pdf", "docx", "md", "txt", "png", "jpg"],
                    "description": "文件类型",
                },
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "extract_knowledge_points",
        "description": "从文本内容中提取知识点",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "要分析的文本内容"},
                "subject": {"type": "string", "description": "学科名称"},
            },
            "required": ["content"],
        },
    },
    {
        "name": "structure_notes",
        "description": "将原始笔记内容结构化为知识点+难点+练习题",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "笔记原始内容"},
                "subject": {"type": "string", "description": "学科"},
                "include_exercises": {
                    "type": "boolean",
                    "description": "是否包含练习题",
                    "default": True,
                },
            },
            "required": ["content", "subject"],
        },
    },
    {
        "name": "generate_flashcards",
        "description": "根据笔记生成Anki风格的抽认卡",
        "parameters": {
            "type": "object",
            "properties": {
                "note_content": {"type": "object", "description": "结构化笔记数据"},
                "count": {
                    "type": "integer",
                    "description": "生成数量",
                    "default": 10,
                },
            },
            "required": ["note_content"],
        },
    },
    {
        "name": "build_mindmap",
        "description": "构建思维导图树结构",
        "parameters": {
            "type": "object",
            "properties": {
                "note_content": {"type": "object", "description": "结构化笔记数据"},
                "max_depth": {
                    "type": "integer",
                    "description": "最大深度",
                    "default": 4,
                },
            },
            "required": ["note_content"],
        },
    },
    {
        "name": "hybrid_search",
        "description": "混合搜索笔记和相关知识",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索查询"},
                "filters": {
                    "type": "object",
                    "description": "过滤条件（subject_id, tags, difficulty）",
                },
            },
            "required": ["query"],
        },
    },
    # MCP工具：外部服务集成
    {
        "name": "arxiv_search",
        "description": "在arXiv上搜索学术论文（MCP工具）",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "max_results": {
                    "type": "integer",
                    "description": "最大结果数",
                    "default": 5,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "web_search",
        "description": "网络搜索补充资料（MCP工具）",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
                "language": {
                    "type": "string",
                    "enum": ["zh", "en"],
                    "description": "搜索语言",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "ocr_service",
        "description": "OCR光学字符识别服务（MCP工具）",
        "parameters": {
            "type": "object",
            "properties": {
                "image_path": {"type": "string", "description": "图片文件路径"},
                "language": {
                    "type": "string",
                    "description": "识别语言",
                    "default": "chi_sim+eng",
                },
            },
            "required": ["image_path"],
        },
    },
]
