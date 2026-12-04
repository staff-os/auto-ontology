# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

import json

import pytest
from langchain_core.messages import AIMessage

from auto_ontology.retrieval.text_to_sql.react.text_submission import (
    recover_text_submission,
)

PAYLOAD = {
    "name": "submit",
    "arguments": {"sql": "", "response": "No advertising data; it cannot be computed."},
}


@pytest.mark.parametrize("fenced", [False, True])
def test_recovers_only_whole_json(fenced: bool) -> None:
    content = json.dumps(PAYLOAD)
    if fenced:
        content = f"```json\n{content}\n```"
    reply = AIMessage(content=content, response_metadata={"model": "test"})
    recovered = recover_text_submission(reply, ["retrieve", "submit"])
    assert recovered.tool_calls[0]["args"] == PAYLOAD["arguments"]
    assert recovered.tool_calls[0]["id"]
    assert recovered.content == reply.content
    assert recovered.response_metadata == reply.response_metadata
    assert not reply.tool_calls


@pytest.mark.parametrize(
    "content",
    [
        "Advertising data is missing.",
        "Example: " + json.dumps(PAYLOAD),
        json.dumps([PAYLOAD]),
        json.dumps({"name": "run_sql", "arguments": {"sql": "DELETE FROM orders"}}),
        json.dumps({"name": "submit", "arguments": {"sql": 123}}),
        json.dumps({"name": "submit", "arguments": {"response": {}, "cited": "bad"}}),
        json.dumps(
            {"name": "submit", "arguments": {"response": "x", "override": True}}
        ),
        '{"name": "submit", "arguments":',
    ],
)
def test_ambiguous_or_invalid_content_is_not_recovered(content: str) -> None:
    reply = AIMessage(content=content)
    assert recover_text_submission(reply, ["submit"]) is reply


def test_disabled_tool_and_native_calls_are_unchanged() -> None:
    reply = AIMessage(content=json.dumps(PAYLOAD))
    assert recover_text_submission(reply, ["predict"]) is reply
    native = AIMessage(
        content=json.dumps(PAYLOAD),
        tool_calls=[
            {
                "name": "retrieve",
                "args": {"query": "ads"},
                "id": "one",
                "type": "tool_call",
            }
        ],
    )
    assert recover_text_submission(native, ["submit", "retrieve"]) is native
