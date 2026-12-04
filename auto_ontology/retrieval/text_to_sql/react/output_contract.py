# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""校验明确的输出列名和数据缺失说明约定，不推断业务答案。"""

from __future__ import annotations

import re

from sqlglot import exp
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers

_CLAUSE = re.compile(
    r"(?:\breturn\s+(?P<english>columns?\s+|fields?\s+)?|返回\s*(?P<chinese>列名|列|字段)?\s*)"
    r"(?P<names>[^。.!?！？;；\n]+)",
    re.IGNORECASE,
)
_IDENTIFIER = (
    r'(?:[A-Za-z_][A-Za-z0-9_]*|`[A-Za-z_][A-Za-z0-9_]*`|"[A-Za-z_][A-Za-z0-9_]*")'
)
_SEPARATOR = r"(?:\s*,\s*(?:(?i:and)\s+)?|\s+(?i:and)\s+|\s*[和、]\s*)"
_LIST = re.compile(rf"{_IDENTIFIER}(?:{_SEPARATOR}{_IDENTIFIER})*")

_MISSING_DATA = re.compile(
    r"\b(?:absent|missing|unavailable|not\s+(?:present|available|included)|"
    r"no\s+(?:\w+\s+){0,5}(?:data|tables|columns|fields)|"
    r"(?:does|do)\s+not\s+(?:contain|include))\b|缺少|缺失|未包含|没有.{0,30}数据",
    re.IGNORECASE,
)
_INABILITY = re.compile(
    r"\b(?:cannot|can't|unable\s+to|not\s+possible\s+to)\b.{0,100}"
    r"\b(?:comput\w*|calculat\w*|determin\w*|provid\w*)\b|无法.{0,20}(?:计算|确定|提供)",
    re.IGNORECASE | re.DOTALL,
)


def missing_data_contract_rejection(question: str, response: str) -> str | None:
    """仅约束明确要求说明无法计算的问题；要求模型补充后果，不代写答案。"""
    if not (_MISSING_DATA.search(question) and _INABILITY.search(question)):
        return None
    if not _MISSING_DATA.search(response) or _INABILITY.search(response):
        return None
    return (
        "Not accepted. The question explicitly asks you to explain when missing "
        "data prevents the requested calculation. Your response describes missing "
        "data but omits the consequence. If that missing data prevents the answer, "
        "explicitly state that the requested value cannot be computed or determined "
        "from the available data, and retain the specific missing-data explanation. "
        "Do not invent a value or substitute another measure. Submit the corrected "
        "explanation; if the data is actually available, use the evidence to answer."
    )


def requested_output_names(question: str) -> list[str] | None:
    """只接受完整的标识符列表；含表达式、解释或冲突要求时交回模型处理。"""
    contracts = []
    for match in _CLAUSE.finditer(question):
        if re.search(
            r"(?:\bnot|\bnever|don't|不要|请勿|不必)\s*$",
            question[: match.start()],
            re.I,
        ):
            continue
        names = re.split(
            r",\s*(?:ordered|sorted)\s+by\b",
            match["names"],
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0].strip()
        if not _LIST.fullmatch(names):
            continue
        columns = [s.strip('`"') for s in re.split(_SEPARATOR, names)]
        if len(columns) == 1 and not (match["english"] or match["chinese"]):
            continue
        if len(columns) != len(set(columns)):
            continue
        contracts.append(columns)
    if not contracts or any(c != contracts[0] for c in contracts[1:]):
        return None
    return contracts[0]


def output_contract_rejection(
    question: str, statement: exp.Expression, dialect: str
) -> str | None:
    """检查最外层结果名称及顺序，包括方言对未加引号标识符的大小写规则。"""
    expected = requested_output_names(question)
    if expected is None:
        return None
    # 大小写不敏感不等于输出列名会折叠；例如 SQLite 保留 AS Revenue。
    normalized = (
        normalize_identifiers(statement.copy(), dialect=dialect)
        if dialect in {"postgres", "redshift", "snowflake", "oracle"}
        else statement
    )
    actual = normalized.named_selects
    if actual == expected:
        return None
    return (
        "Not accepted. The question explicitly requests these output column names "
        f"in this order: {expected!r}. Your query returns {actual!r}. "
        "Use AS aliases and the requested SELECT order, without changing the "
        "calculation. Quote aliases if the database would change their case, "
        "then submit the corrected query."
    )
