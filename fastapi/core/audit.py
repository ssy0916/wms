"""单据操作记录：与业务事务同提交，append-only。"""

from sqlalchemy import text


def log_document_operation(
    conn,
    *,
    document_type: str,
    document_id: int,
    document_no: str,
    action: str,
    from_status: int | None,
    to_status: int | None,
    version_before: int,
    version_after: int,
    actor_id: int | None = None,
    actor_name: str | None = None,
    request_id: str | None = None,
    detail: str | None = None,
) -> None:
    conn.execute(
        text("""
            INSERT INTO document_operation_log
                (document_type, document_id, document_no, action,
                 from_status, to_status, version_before, version_after,
                 actor_id, actor_name, request_id, detail)
            VALUES
                (:dtype, :did, :dno, :action,
                 :from_status, :to_status, :vbefore, :vafter,
                 :actor_id, :actor_name, :request_id, :detail)
        """),
        {
            "dtype": document_type, "did": document_id, "dno": document_no,
            "action": action, "from_status": from_status, "to_status": to_status,
            "vbefore": version_before, "vafter": version_after,
            "actor_id": actor_id, "actor_name": actor_name,
            "request_id": request_id, "detail": detail,
        },
    )
