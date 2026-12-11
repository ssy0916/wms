"""通用小工具：时间格式化等跨模块复用的纯函数。"""

from datetime import datetime


def fmt_dt(dt: datetime | None) -> str:
    """datetime -> 'yyyy-MM-dd HH:mm:ss' 字符串，None 兜底空串。"""
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else ""
