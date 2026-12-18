"""物料文本归一化规则：减少同一物料不同写法对候选匹配的干扰。

归一化策略按确定性顺序执行：
- NFKC 统一全半角等 Unicode 兼容形式，lower 消除英文大小写差异；
- 用小型同义词表处理常见别名和错别字；
- 统一 x/X/× 等规格分隔符；
- 去掉末尾“x 2”“3条”等口语数量信息，避免把数量当作商品名；
- 删除空格、常见标点和量词，使名称比较更稳定。

extract_spec 会把尺寸中的分隔符统一为 *；三段尺寸按数值降序排列，减少 10*20*30 与
30*20*10 这类顺序差异。该规则是示例领域实现，复杂型号和单位仍需更完整的领域词典。
"""

import re
import unicodedata

_SEP_RE = re.compile(r"[\s\-_/,，。()（）\[\]【】]+")
_SPEC_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[*xX×]\s*(\d+(?:\.\d+)?)(?:\s*[*xX×]\s*(\d+(?:\.\d+)?))?")
_SYNONYMS = {
    "螺钉": "螺丝", "螺栓": "螺丝", "螺母": "螺帽",
    "不锈刚": "不锈钢", "元钢": "圆钢",
}


def normalize_material_name(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value or "")).strip().lower()
    for old, new in _SYNONYMS.items():
        text = text.replace(old, new)
    text = text.replace("×", "*").replace("x", "*")
    # 去掉口语数量后缀："PD快充头 x 2"、"数据线 3条"
    text = re.sub(r"\s*[x×*]\s*\d+(?:\.\d+)?$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\d+(?:\.\d+)?(个|只|件|套|条|米)?$", "", text)
    text = _SEP_RE.sub("", text)
    # 常见口语量词不参与匹配
    for unit in ("个", "只", "件", "套", "米"):
        text = text.replace(unit, "")
    return text


def extract_spec(value: str) -> str:
    """提取尺寸规格并统一分隔符；三段尺寸按数值降序排列消除正反序差异。"""
    match = _SPEC_RE.search(str(value or ""))
    if not match:
        return ""
    parts = [p for p in match.groups() if p]
    if len(parts) >= 3:
        parts = sorted(parts, key=lambda p: float(p), reverse=True)[:3]
    return "*".join(parts)
