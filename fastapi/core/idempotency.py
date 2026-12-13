"""request_id 幂等执行器。

保证：
1. request_id 由数据库唯一索引约束，事务内插入，重试不会重复建单；
2. 已处理请求直接返回首次结果（成功或业务失败），不再执行业务操作；
3. 同 request_id 不同用户/不同请求体明确拒绝，避免串号或误用；
4. 业务失败记录为终态，成功/失败都只写一次，异常整体回滚不留脏数据。
"""

import hashlib
import json
import re
from datetime import datetime, timedelta
from typing import Any, Callable

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from core.database import engine
from core.response import fail

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,63}$")


def validate_request_id(value: Any) -> tuple[str | None, str | None]:
    """校验 request_id：8-64 位，字母数字开头，允许 . _ : -。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, None  # 未传表示旧协议，不启用幂等
    request_id = str(value).strip()
    if not _REQUEST_ID_RE.fullmatch(request_id):
        return None, "request_id 格式不合法（需 8-64 位字母/数字/._:-）"
    return request_id, None


def pick_request_id(request: Any, data: dict | None = None) -> str | None:
    """优先使用请求头 X-Request-ID，兼容 body.requestId / request_id。"""
    data = data or {}
    header = getattr(request, "headers", {}) or {}
    return header.get("X-Request-ID") or data.get("requestId") or data.get("request_id")


def pick_version(request: Any, data: dict | None = None) -> int | None:
    """从 body 或查询参数读取乐观锁版本；未传返回 None（旧协议）。"""
    data = data or {}
    raw = data.get("version")
    if raw is None:
        query = getattr(request, "query_params", {}) or {}
        raw = query.get("version")
    if raw in (None, ""):
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return -1  # 显式非法值，交给路由返回冲突提示
    return value


def request_hash(payload: Any) -> str:
    """规范化请求体后取 SHA256，避免字段顺序导致误判为不同请求。"""
    body = json.dumps(
        payload or {}, sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), default=str,
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _stale_processing(row) -> bool:
    """处理中记录超过 2 分钟视为悬挂，允许同 request_id 重试。"""
    created = row[4]
    if isinstance(created, str):
        # SQLite 原生 SQL 查询返回字符串，解析为 datetime 再判断
        created = datetime.fromisoformat(created)
    if not isinstance(created, datetime):
        return True
    return datetime.now() - created > timedelta(minutes=2)


def run_idempotent(
    scope: str,
    request_id: str | None,
    actor_id: int | None,
    payload: Any,
    operation: Callable[[Any], dict],
) -> dict:
    """在事务中执行业务操作并绑定 request_id。

    operation 接收同一个数据库连接，返回统一响应 dict（code=200 视为成功）。
    """
    if not request_id:
        # 旧客户端兼容：仍由调用方自己的 engine.begin() 保证事务；这里补一层事务
        with engine.begin() as conn:
            return operation(conn)

    request_id, error = validate_request_id(request_id)
    if error:
        return fail(400, error)
    if actor_id is None:
        return fail(401, "未登录或身份缺失，无法执行幂等请求")

    digest = request_hash(payload)
    response_json = None

    with engine.connect() as conn:
        with conn.begin():
            # 先占 request_id：唯一索引 + savepoint 让并发重试落到同一个记录
            try:
                with conn.begin_nested():
                    conn.execute(
                        text("""
                            INSERT INTO idempotency_record
                                (request_id, scope, actor_id, request_hash, status)
                            VALUES (:rid, :scope, :actor, :hash, 0)
                        """),
                        {"rid": request_id, "scope": scope, "actor": actor_id, "hash": digest},
                    )
            except IntegrityError:
                row = conn.execute(
                    text("""
                        SELECT actor_id, request_hash, status, response_json, create_time
                        FROM idempotency_record WHERE request_id = :rid
                    """),
                    {"rid": request_id},
                ).fetchone()
                if not row:
                    return fail(409, "幂等请求冲突，请重试")
                if row[0] != actor_id:
                    return fail(403, "request_id 属于其他用户，禁止复用")
                if row[1] != digest:
                    return fail(409, "request_id 已用于不同请求内容，请使用新的 request_id")
                if row[2] in (1, 2) and row[3]:
                    return json.loads(row[3])  # 首次结果原样返回
                if row[2] == 0 and not _stale_processing(row):
                    return fail(409, "该请求正在处理中，请勿重复提交")
                # 悬挂处理中：复用记录重新执行
                conn.execute(
                    text("UPDATE idempotency_record SET request_hash = :hash, status = 0 WHERE request_id = :rid"),
                    {"hash": digest, "rid": request_id},
                )

            response = operation(conn)
            response_json = json.dumps(response, ensure_ascii=False, default=str)
            status = 1 if response.get("code") == 200 else 2
            conn.execute(
                text("""
                    UPDATE idempotency_record
                    SET status = :status, response_json = :resp,
                        resource_type = :rtype, resource_id = :rid2,
                        version = version + 1, update_time = datetime('now', 'localtime')
                    WHERE request_id = :rid
                """),
                {
                    "status": status, "resp": response_json,
                    "rtype": (response.get("data") or {}).get("documentType") if isinstance(response.get("data"), dict) else None,
                    "rid2": (response.get("data") or {}).get("documentId") if isinstance(response.get("data"), dict) else None,
                    "rid": request_id,
                },
            )
            return response
