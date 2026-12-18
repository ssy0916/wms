"""
AI 识单与人工确认接口：识别只返回候选，确认后才创建 status=0 草稿。

==================== 两阶段 Human-in-the-loop 流程 ====================
/recognize：接收 OCR 文本（或演示用文件名），执行物料归一化、别名匹配和候选评分；
           返回候选、置信度、是否需要消歧以及确认令牌，不创建单据、不修改库存。
/confirm：人工核对并提交最终明细；服务端核销确认令牌、校验仓库/商品/库位归属，
         再通过 request_id 幂等创建入库或出库草稿。

==================== 当前能力边界 ====================
当前版本不内置 OCR 或多模态视觉模型。imageBase64 只用于计算 SHA-256 哈希，不保存图片，
真正参与物料匹配的是 ocrText；因此不能把本模块描述成已经实现完整图片自动识别。

==================== 为什么低置信度仍返回令牌 ====================
置信度和 requiresConfirmation 用于提示人工核对，不把评分当作可靠的业务写入授权。
最终确认仍要求管理员身份、有效一次性令牌、明确的商品 ID 和合法库位；所有明细都由
服务端重新校验，而不是直接信任识别候选。

==================== 可靠性设计 ====================
- 确认令牌绑定用户、能力、识别载荷哈希、有效期和一次性状态；
- request_id 唯一约束与事务防止网络重试重复建单；
- 同一 request_id 重放返回首次结果，不同用户或不同请求体复用会被拒绝；
- 主单和明细在同一事务中创建；
- ai_draft 审计记录关联单号、操作者和 request_id；
- 查询走只读连接，写入由 engine.begin 管理事务。
"""

import base64
import hashlib
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Body, Request
from pydantic import BaseModel, Field

from agent.context import AgentActor, reset_agent_context, set_agent_context
from agent.material import match_materials, needs_human_confirmation
from agent.permissions import authorize_tool
from core.ai_confirm import issue_confirm_token
from core.audit import log_document_operation
from core.database import ReadSessionLocal, SessionLocal, engine, read_engine
from core.deps import LoginUserDep
from core.exceptions import ForbiddenError
from core.idempotency import pick_request_id, run_idempotent
from core.response import fail, ok
from core.stock import exists, next_no
from sqlalchemy import text

router = APIRouter(prefix="/agent/document", tags=["AI 识单"])

CONFIDENCE_THRESHOLD = 0.85
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class RecognizeRequest(BaseModel):
    ocrText: str = Field(default="", max_length=2000, description="图片 OCR 文本；无 OCR 服务时可由前端传入")
    fileName: str = Field(default="", max_length=200)
    imageBase64: str | None = Field(default=None, description="图片 base64，仅计算哈希不留图")
    warehouseId: int | None = None
    sessionId: str | None = Field(default=None, max_length=64)


class DraftItem(BaseModel):
    goodsId: int
    qty: int = Field(gt=0)
    locationId: int
    batchNo: str = Field(default="", max_length=50)
    price: float | None = None


class ConfirmRequest(BaseModel):
    confirmToken: str = Field(min_length=16, max_length=128)
    recognitionPayload: dict[str, Any]
    documentKind: str = Field(pattern="^(in|out)$")
    warehouseId: int
    bizType: int
    bizId: int | None = None
    itemList: list[DraftItem] = Field(min_length=1, max_length=50)
    requestId: str | None = None
    sessionId: str | None = Field(default=None, max_length=64)
    remark: str = Field(default="AI识单草稿", max_length=500)


def _actor(login_user, session_id=None, request_id=None) -> AgentActor:
    return AgentActor(
        user_id=int(login_user.userId),
        username=(
            (getattr(login_user.user, "userName", None) if login_user.user else None)
            or getattr(login_user, "userName", None)
            or str(login_user.userId)
        ),
        role=login_user.role or "user",
        session_id=session_id,
        request_id=request_id,
    )


def _authorize(tool_name: str, login_user, session_id=None, require_confirmation: bool = False):
    if login_user.role != "admin":
        raise ForbiddenError("识单与AI建草稿仅管理员可用")
    token = set_agent_context(_actor(login_user, session_id))
    try:
        return authorize_tool(tool_name, require_confirmation=require_confirmation)
    finally:
        reset_agent_context(token)


def _image_hash(image_base64: str | None) -> str | None:
    if not image_base64:
        return None
    try:
        raw = base64.b64decode(image_base64, validate=True)
    except (ValueError, TypeError):
        return None
    if len(raw) > MAX_IMAGE_BYTES:
        return None
    return hashlib.sha256(raw).hexdigest()


@router.post("/recognize")
def recognize(body: RecognizeRequest, login_user: LoginUserDep):
    """识别单据图片中的物料行，返回候选与置信度；不建单、不改库存。"""
    actor = _authorize("recognize_document", login_user, body.sessionId, require_confirmation=False)
    image_hash = _image_hash(body.imageBase64)
    lines = [line.strip() for line in body.ocrText.replace("；", ";").split(";") if line.strip()]
    if not lines and body.fileName:
        lines = [body.fileName]
    if not lines:
        return fail(400, "请提供 OCR 文本或文件名，当前版本不内含 OCR 引擎")

    items = []
    with ReadSessionLocal() as db:  # 纯查询：物料候选匹配不占写锁
        for line in lines:
            candidates = match_materials(db, line)
            items.append({
                "rawText": line,
                "candidates": candidates,
                "confidence": candidates[0]["confidence"] if candidates else 0.0,
                "requiresConfirmation": needs_human_confirmation(candidates),
            })

    payload = body.model_dump(exclude={"imageBase64"})
    payload["imageHash"] = image_hash
    with SessionLocal() as db:
        confirm_token = issue_confirm_token(
            db, actor.user_id, body.sessionId,
            "document_recognition", payload,
            min((item["confidence"] for item in items), default=0.0),
        )
    return ok({
        "items": items,
        "recognitionPayload": payload,
        "confirmToken": confirm_token,
        "threshold": CONFIDENCE_THRESHOLD,
        "imageHash": image_hash,
        "hint": "候选仅供人工核对；必须调用 /agent/document/confirm 并携带确认令牌才会建草稿",
    })


@router.get("/aliases")
def list_aliases(login_user: LoginUserDep, goodsId: int | None = None):
    """查询物料别名（管理员），用于核对识单归一化规则。"""
    _authorize("recognize_document", login_user, require_confirmation=False)
    sql = """
        SELECT a.alias_id AS aliasId, a.goods_id AS goodsId, g.goods_name AS goodsName,
               a.alias_name AS aliasName, a.normalized_name AS normalizedName,
               a.source, a.create_by AS createBy
        FROM material_alias a JOIN goods g ON a.goods_id = g.goods_id
    """
    params = {}
    if goodsId:
        sql += " WHERE a.goods_id = :goodsId"
        params["goodsId"] = goodsId
    sql += " ORDER BY a.goods_id, a.alias_id"
    with read_engine.connect() as conn:
        rows = conn.execute(text(sql), params).fetchall()
    return ok([dict(row._mapping) for row in rows])


class AliasRequest(BaseModel):
    goodsId: int
    aliasName: str = Field(min_length=1, max_length=100)
    source: str = Field(default="manual", max_length=32)


@router.post("/alias")
def add_alias(body: AliasRequest, login_user: LoginUserDep):
    """维护物料别名；归一化后写库，重复别名由数据库唯一约束拒绝。"""
    from agent.material_rules import normalize_material_name
    from sqlalchemy.exc import IntegrityError

    actor = _authorize("recognize_document", login_user, require_confirmation=False)
    normalized = normalize_material_name(body.aliasName)
    if not normalized:
        return fail(400, "别名归一化后为空")
    with engine.begin() as conn:
        if not exists(conn, "goods", "goods_id", body.goodsId):
            return fail(400, "物料不存在")
        try:
            conn.execute(
                text("""
                    INSERT INTO material_alias
                        (goods_id, alias_name, normalized_name, source, create_by)
                    VALUES (:goods, :alias, :norm, :source, :actor)
                """),
                {
                    "goods": body.goodsId, "alias": body.aliasName,
                    "norm": normalized, "source": body.source, "actor": actor.username,
                },
            )
        except IntegrityError:
            return fail(409, "该物料已存在相同归一化别名")
    return ok(msg="别名已保存")


@router.post("/confirm")
def confirm_draft(request: Request, login_user: LoginUserDep, body: ConfirmRequest = Body(...)):
    """人工确认后生成草稿；确认令牌按用户隔离且一次性核销。"""
    actor = _authorize("confirm_document_draft", login_user, body.sessionId, require_confirmation=False)
    request_id = body.requestId or pick_request_id(request, body.model_dump())

    def _create(conn):
        from core.ai_confirm import consume_confirm_token

        if not consume_confirm_token(
            conn, body.confirmToken, actor.user_id,
            "document_recognition", body.recognitionPayload,
        ):
            return fail(403, "确认令牌无效、已使用或不属于当前用户")

        warehouse = conn.execute(
            text("SELECT warehouse_id, warehouse_name FROM warehouse WHERE warehouse_id = :id"),
            {"id": body.warehouseId},
        ).fetchone()
        if not warehouse:
            return fail(400, "仓库不存在")

        for index, item in enumerate(body.itemList, start=1):
            if not exists(conn, "goods", "goods_id", item.goodsId):
                return fail(400, f"第{index}行物料不存在")
            location = conn.execute(
                text("""SELECT a.warehouse_id FROM location l
                        JOIN area a ON l.area_id = a.area_id WHERE l.location_id = :id"""),
                {"id": item.locationId},
            ).fetchone()
            if not location or location[0] != body.warehouseId:
                return fail(400, f"第{index}行库位不属于所选仓库")

        prefix = "RK" if body.documentKind == "in" else "CK"
        table = "stock_in" if body.documentKind == "in" else "stock_out"
        no_column = "stock_in_no" if body.documentKind == "in" else "stock_out_no"
        id_column = "stock_in_id" if body.documentKind == "in" else "stock_out_id"
        no = next_no(conn, table, no_column, prefix)
        total_qty = sum(item.qty for item in body.itemList)

        if body.documentKind == "in":
            result = conn.execute(
                text("""
                    INSERT INTO stock_in
                        (stock_in_no, in_type, biz_id, warehouse_id, total_qty,
                         status, create_by, remark, request_id, version)
                    VALUES (:no, :type, :biz, :w, :qty, 0, :actor, :remark, :rid, 0)
                """),
                {
                    "no": no, "type": body.bizType, "biz": body.bizId,
                    "w": body.warehouseId, "qty": total_qty, "actor": actor.username,
                    "remark": body.remark, "rid": request_id,
                },
            )
            doc_id = int(result.lastrowid)
            for item in body.itemList:
                conn.execute(
                    text("""
                        INSERT INTO stock_in_item
                            (stock_in_id, goods_id, qty, price, batch_no, location_id)
                        VALUES (:sid, :goods, :qty, :price, :batch, :loc)
                    """),
                    {
                        "sid": doc_id, "goods": item.goodsId, "qty": item.qty,
                        "price": item.price, "batch": item.batchNo, "loc": item.locationId,
                    },
                )
        else:
            result = conn.execute(
                text("""
                    INSERT INTO stock_out
                        (stock_out_no, out_type, customer_id, warehouse_id, total_qty,
                         status, create_by, remark, request_id, version)
                    VALUES (:no, :type, :biz, :w, :qty, 0, :actor, :remark, :rid, 0)
                """),
                {
                    "no": no, "type": body.bizType, "biz": body.bizId,
                    "w": body.warehouseId, "qty": total_qty, "actor": actor.username,
                    "remark": body.remark, "rid": request_id,
                },
            )
            doc_id = int(result.lastrowid)
            for item in body.itemList:
                conn.execute(
                    text("""
                        INSERT INTO stock_out_item
                            (stock_out_id, goods_id, qty, batch_no, location_id)
                        VALUES (:sid, :goods, :qty, :batch, :loc)
                    """),
                    {
                        "sid": doc_id, "goods": item.goodsId, "qty": item.qty,
                        "batch": item.batchNo, "loc": item.locationId,
                    },
                )

        log_document_operation(
            conn, document_type=table, document_id=doc_id, document_no=no,
            action="ai_draft", from_status=None, to_status=0,
            version_before=0, version_after=0,
            actor_id=actor.user_id, actor_name=actor.username,
            request_id=request_id, detail="AI识单人工确认后生成草稿",
        )
        return ok({
            "documentType": table, "documentId": doc_id,
            "documentNo": no, "version": 0,
        }, "草稿已生成，请人工审核")

    return run_idempotent("document_recognition.confirm", request_id, actor.user_id, body.model_dump(), _create)
