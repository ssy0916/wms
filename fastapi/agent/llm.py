"""
LLM 客户端（仓储多 Agent 的共用大模型入口）

模块级单例缓存：首次调用 get_llm() 才构建 ChatOpenAI 实例，之后全体 Agent 复用同一实例。
配置项来自 core.config.settings（即 fastapi/.env 中的 LLM_* 三项）。
"""
from langchain_openai import ChatOpenAI  # OpenAI 兼容的对话客户端(DeepSeek 等兼容服务同样走这里)

from core.config import settings

_llm: ChatOpenAI | None = None  # 模块级单例缓存(None=尚未构建)


def get_llm() -> ChatOpenAI:
    """获取大模型客户端单例（首次调用才构建，之后直接复用同一个实例）。"""
    global _llm
    if _llm is None:
        _llm = ChatOpenAI(
            model=settings.llm_name,        # 模型名称(对应 .env 的 LLM_NAME)
            api_key=settings.llm_api_key,   # 模型 API 密钥(对应 .env 的 LLM_API_KEY)
            base_url=settings.llm_api_base, # 模型 API 基础 URL(对应 .env 的 LLM_API_BASE)
            temperature=0,     # 温度参数：为 0 保持严谨，避免仓储数据回答发散
            max_tokens=4096,   # 最大生成 token 数(1024 易截断 Markdown 表格答复)
        )
    return _llm
