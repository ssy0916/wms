class AuthError(Exception):
    """认证失败异常。"""

    def __init__(self, msg: str = "认证失败") -> None:
        self.msg = msg
        super().__init__(msg)


class ForbiddenError(Exception):
    """已登录但无权限（角色不足），由全局处理器转为 HTTP 403。"""

    def __init__(self, msg: str = "无权限执行该操作") -> None:
        self.msg = msg
        super().__init__(msg)


class ApiError(Exception):
    """业务异常（如越权访问、资源不存在），由全局处理器转为统一错误响应。"""

    def __init__(self, msg: str = "操作失败", code: int = 400) -> None:
        self.msg = msg
        self.code = code
        super().__init__(msg)
