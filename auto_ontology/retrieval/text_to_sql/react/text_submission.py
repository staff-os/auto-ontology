# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""兼容模型将 submit 工具调用输出为完整 JSON 文本的情况。"""

from __future__ import annotations

import json
import re
from uuid import uuid4

from langchain_core.messages import AIMessage


def recover_text_submission(reply: AIMessage, offered: list[str]) -> AIMessage:
    """仅规范化明确的单个 submit；后续仍经过工具预算、权限和提交校验。"""
    if (
        "submit" not in offered
        or reply.tool_calls
        or reply.invalid_tool_calls
        or not isinstance(reply.content, str)
    ):
        return reply
    content = reply.content.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", content, re.DOTALL)
    if fenced:
        content = fenced[1]
    try:
        payload = json.loads(content)
    except (ValueError, RecursionError):
        return reply
    if (
        not isinstance(payload, dict)
        or set(payload) != {"name", "arguments"}
        or payload["name"] != "submit"
        or not isinstance(payload["arguments"], dict)
    ):
        return reply
    args = payload["arguments"]
    if set(args) - {"sql", "response", "assumptions", "cited"}:
        return reply
    if any(
        not isinstance(args[k], str)
        for k in ("sql", "response", "assumptions")
        if k in args
    ):
        return reply
    if "cited" in args and (
        not isinstance(args["cited"], list)
        or any(not isinstance(c, str) for c in args["cited"])
    ):
        return reply
    # 保留原文与模型元数据，同时补齐成对的 AI 工具调用 / ToolMessage 协议。
    return reply.model_copy(
        update={
            "tool_calls": [
                {
                    "name": "submit",
                    "args": args,
                    "id": f"text-submit-{uuid4().hex}",
                    "type": "tool_call",
                }
            ]
        }
    )
