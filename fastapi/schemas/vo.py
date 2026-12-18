"""
视图对象（登录用户身份与用户信息快照）

字段名直接使用 camelCase，与前端交互的 JSON 键保持一致。
createTime 为 'yyyy-MM-dd HH:mm:ss' 字符串。
可空写法: X | None 只表示值可为 null, 必须再配 = None 才能让字段整体省略。
"""
from pydantic import BaseModel, ConfigDict, Field  # 第三方: 模型基类 / 配置 / 字段校验


class UserSnapshot(BaseModel):
    """用户信息快照: 存放在 token 的 user_key 声明中"""
    model_config = ConfigDict(extra="ignore")  # 忽略多余字段(保证旧 token 兼容)

    userId: int | None = None  # 用户ID
    userName: str | None = None  # 用户名
    sex: int | None = None  # 性别
    avatar: str | None = None  # 头像 URL
    createTime: str | None = None  # 创建时间('yyyy-MM-dd HH:mm:ss' 字符串)
    roleId: int | None = None  # 角色 ID
    roleName: str | None = None  # 角色名称


class LoginUser(BaseModel):
    """登录用户身份, extra=ignore 忽略声明中的多余字段"""
    model_config = ConfigDict(extra="ignore")  # 忽略声明中多余字段(保证旧 token 兼容)

    userId: int | None = None  # 用户ID
    role: str | None = None  # 角色(admin/user，回查用户表后的实时值)
    loginTime: int | None = None  # 登录时间(毫秒时间戳, 签发 token 时写入)
    expireTime: int | None = None  # 过期时间(毫秒时间戳, 签发 token 时写入)
    user: UserSnapshot | None = None  # 用户信息快照


class LoginRequest(BaseModel):
    """登录请求体"""
    username: str = Field(..., min_length=1, max_length=50)  # 用户名
    password: str = Field(..., min_length=1, max_length=100)  # 明文密码(仅传输，不入库)


class ChatRequest(BaseModel):
    """POST /agent/chat 的请求体。

    sessionId 由前端生成，但会话归属由后端 user_id 校验；message 有长度上限，防止异常大输入。
    confirmations 是已经由识别/预览接口签发的人工确认令牌列表，不能由模型在回答中伪造。
    后端只把它们转换为 Actor.confirmed，具体识单建单还会在事务内再次校验并核销令牌。
    """
    sessionId: str = Field(..., min_length=1, max_length=64)  # 会话ID
    message: str = Field(..., min_length=1, max_length=2000)  # 用户发送的消息(限长防滥用)
    confirmations: list[str] = Field(default_factory=list)  # 已核验的人工确认令牌（草稿写工具需要）