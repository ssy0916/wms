"""
LLM 客户端（仓储多 Agent 的共用大模型入口）。

设计要点：
- OpenAI 兼容协议：通过 base_url/model/api_key 默认接入 DeepSeek，切换兼容服务无需改 Agent；
- 延迟单例：首次 get_llm 才创建客户端，主管与专家复用配置和连接资源；
- 不共享记忆：复用的是无会话状态客户端，不是不同用户的聊天历史；
- temperature=0：降低库存、单据等严谨业务回答的随机性；
- max_tokens=4096：为 Markdown 表格与跨专家汇总保留输出空间；
- 密钥边界：API Key 只从服务端 .env 读取，不能进入 Vue 或浏览器代码。

配置项来自 core.config.settings（即 fastapi/.env 的 LLM_* 三项）。
当前模型重试/fallback 未在本层实现，整轮超时由 routers/agent.py 控制。
"""
from langchain_openai import ChatOpenAI  # OpenAI 兼容客户端，DeepSeek 等兼容服务也可复用

from core.config import settings

# 只缓存模型客户端，不缓存任何用户消息；首次调用时才创建，避免模块导入阶段建立客户端。
_llm: ChatOpenAI | None = None


def get_llm() -> ChatOpenAI:
    """获取进程内共享的模型客户端；不同 Agent 仍需各自传入 messages。"""
    global _llm
    if _llm is None:
        _llm = ChatOpenAI(
            model=settings.llm_name,         # 模型名称，例如 deepseek-chat
            api_key=settings.llm_api_key,    # 仅从服务端环境配置读取，禁止下发浏览器
            base_url=settings.llm_api_base,  # OpenAI 兼容服务地址
            temperature=0,                   # 降低库存与单据回答的随机性
            max_tokens=4096,                 # 给 Markdown 表格和跨专家汇总保留空间
        )
    return _llm
