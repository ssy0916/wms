"""物料候选匹配：把 OCR/用户文本映射到数据库中的商品，并输出可解释的置信度。

==================== 为什么不能把候选直接当成最终商品 ====================
OCR 文本可能包含别名、口语、规格、数量和错别字，同一个名称还可能对应多个商品。
本模块只生成候选和评分，不直接建单。低分或前两名分数接近时 needs_human_confirmation
要求人工消歧，最终由 /agent/document/confirm 接收用户确认后的 goodsId。

==================== 匹配流程 ====================
1. normalize_material_name 做全半角、大小写、分隔符、同义词和数量后缀归一化；
2. extract_spec 提取并统一尺寸规格；
3. SQL 查出名称、精确归一化别名或规格可能相关的有限候选；
4. _score 综合别名、名称包含关系、字符覆盖率和规格一致性打分；
5. 按 goods_id 去重，按置信度降序返回最多 limit 条。

分数是工程启发式评分，不是经过校准的机器学习概率。0.85 与 0.08 是人工规则阈值，
应通过真实识单评测集持续验证，而不能解释为“85% 必然正确”。
"""

from sqlalchemy import or_, select

from agent.material_rules import extract_spec, normalize_material_name
from models.wms import Goods, MaterialAlias


def _score(goods_name: str, goods_spec: str, query: str, alias_hit: bool) -> float:
    qn = normalize_material_name(query)
    gn = normalize_material_name(goods_name)
    score = 0.0
    if alias_hit:
        score = 0.9
    elif qn == gn:
        score = 0.95
    elif qn and qn in gn:
        score = 0.8
    elif gn and gn in qn:
        score = 0.75
    else:
        # 字符集合覆盖率，作为弱匹配兜底
        qset, gset = set(qn), set(gn)
        score = 0.45 * (len(qset & gset) / max(len(qset), 1))
    qspec, gspec = extract_spec(query), extract_spec(goods_spec or "")
    if qspec:
        score = min(1.0, score + (0.2 if qspec == gspec else -0.15))
    return round(max(0.0, score), 4)


def match_materials(db, text: str, limit: int = 5) -> list[dict]:
    """按归一化名称 + 别名 + 规格给出候选，返回按置信度降序。"""
    cleaned = str(text or "").strip()
    if not cleaned:
        return []
    normalized = normalize_material_name(cleaned)
    spec = extract_spec(cleaned)

    rows = db.execute(
        select(Goods, MaterialAlias)
        .outerjoin(
            MaterialAlias,
            (MaterialAlias.goods_id == Goods.goods_id)
            & (MaterialAlias.normalized_name == normalized),
        )
        .where(
            or_(
                Goods.goods_name.like(f"%{cleaned}%"),
                MaterialAlias.normalized_name == normalized,
                Goods.spec.like(f"%{spec}%") if spec else Goods.goods_id > 0,
            )
        )
        .order_by(Goods.goods_id)
        .limit(100)
    ).all()

    candidates = []
    seen = set()
    for goods, alias in rows:
        if goods.goods_id in seen:
            continue
        seen.add(goods.goods_id)
        score = _score(goods.goods_name, goods.spec or "", cleaned, alias is not None)
        candidates.append({
            "goodsId": goods.goods_id,
            "goodsName": goods.goods_name,
            "goodsCode": goods.goods_code,
            "spec": goods.spec or "",
            "confidence": score,
            "matchedBy": "alias" if alias is not None else ("spec" if spec else "name"),
        })
    candidates.sort(key=lambda item: item["confidence"], reverse=True)
    return candidates[:limit]


def needs_human_confirmation(candidates: list[dict]) -> bool:
    """低置信度或相似物料接近时强制人工消歧。"""
    if not candidates:
        return True
    top = candidates[0]["confidence"]
    second = candidates[1]["confidence"] if len(candidates) > 1 else 0.0
    return top < 0.85 or (top - second) < 0.08
