# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""复现真实模型的别名偏差及文本工具调用，并验证原有校验仍生效。"""

import json

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from auto_ontology.retrieval.text_to_sql.react import loop
from auto_ontology.retrieval.text_to_sql.react import run_sql as run_sql_module
from auto_ontology.retrieval.text_to_sql.react.context import ToolContext
from auto_ontology.retrieval.text_to_sql.tests.react_fakes import (
    SHOP_CATALOG,
    SHOP_SCRIPT,
    FakeCatalog,
    ScriptedModel,
    SQLiteConnector,
    call,
    show_shop_tables,
)


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> ToolContext:
    monkeypatch.setattr(
        run_sql_module, "catalog_for", lambda *_: FakeCatalog(SHOP_CATALOG)
    )
    monkeypatch.setattr(
        loop,
        "information",
        lambda *_: "Only customers and orders are cataloged; no advertising data.",
    )
    return show_shop_tables(
        ToolContext(
            connectors=[SQLiteConnector(SHOP_SCRIPT)],
            information_answers=True,
        )
    )


def text_submit(**args: str) -> AIMessage:
    return AIMessage(content=json.dumps({"name": "submit", "arguments": args}))


@pytest.mark.parametrize("text_mode", [False, True])
def test_wrong_alias_is_repaired_before_query_runs(
    ctx: ToolContext, text_mode: bool
) -> None:
    wrong = "SELECT cust_ref, SUM(amount) AS net_revenue FROM orders GROUP BY cust_ref"
    corrected = wrong.replace("AS net_revenue", "AS revenue")
    replies = [
        text_submit(sql=sql)
        if text_mode
        else AIMessage(
            content="",
            tool_calls=[call("submit", str(i), sql=sql)],
        )
        for i, sql in enumerate([wrong, corrected])
    ]
    model = ScriptedModel(replies)
    result = loop.run_episode(model, ctx, "Return cust_ref and revenue.")
    assert result.reason == "submitted"
    assert result.submission.sql == corrected
    assert ctx.connectors[0].executed == [corrected]
    assert any(
        "explicitly requests" in m.content
        for m in model.seen[1]
        if isinstance(m, ToolMessage)
    )
    # 恢复出的调用与返回配对，后续纠错仍可继续调用模型。
    if text_mode:
        ai = next(m for m in model.seen[1] if isinstance(m, AIMessage))
        observation = next(m for m in model.seen[1] if isinstance(m, ToolMessage))
        assert ai.tool_calls[0]["id"] == observation.tool_call_id


def test_alias_check_cannot_be_bypassed_on_last_or_repeated_attempt(
    ctx: ToolContext,
) -> None:
    ctx.question = "Return cust_ref and revenue."
    ctx.last_answer_attempt = True
    for _ in range(2):
        message, submission = loop.submit(
            ctx, "SELECT cust_ref, amount AS wrong FROM orders"
        )
        assert submission is None and "explicitly requests" in message
    assert not ctx.connectors[0].executed


def test_missing_data_explanation_survives_text_submit(
    ctx: ToolContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEXT_TO_SQL_REACT_MAX_TOOL_CALLS", "1")
    explanation = "Advertising spend is absent from the catalog and cannot be computed."
    model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    call(
                        "retrieve",
                        "one",
                        query="advertising spend",
                        purpose="information",
                    )
                ],
            ),
            text_submit(sql="", response=explanation),
        ]
    )
    result = loop.run_episode(model, ctx, "What was advertising spend?")
    assert result.reason == "submitted"
    assert result.tool_calls == 2
    assert result.submission.response == explanation
    assert result.submission.sql == "" and result.submission.db_response is None
    assert not ctx.connectors[0].executed
    assert any(t.get("tool_call_source") == "text_json" for t in result.trajectory)


def test_text_submit_without_lookup_is_still_refused(ctx: ToolContext) -> None:
    result = loop.run_episode(
        ScriptedModel([text_submit(response="Advertising data is missing.")]), ctx, "q"
    )
    assert result.submission is None
    assert any(
        "retrieve what you will say first" in t.get("content", "")
        for t in result.trajectory
    )


@pytest.mark.parametrize("text_mode", [False, True])
def test_missing_data_consequence_is_repaired(
    ctx: ToolContext, text_mode: bool
) -> None:
    ctx.information_retrieved = True
    incomplete = "Advertising spend is not present in the available data."
    corrected = incomplete + " It therefore cannot be computed."
    replies = [
        text_submit(response=response)
        if text_mode
        else AIMessage(
            content="", tool_calls=[call("submit", str(i), response=response)]
        )
        for i, response in enumerate([incomplete, corrected])
    ]
    model = ScriptedModel(replies)
    result = loop.run_episode(
        model,
        ctx,
        "If advertising spend is absent, explain that it cannot be computed.",
    )
    assert result.reason == "submitted"
    assert result.submission.response == corrected
    assert result.submission.db_response is None
    assert not ctx.connectors[0].executed
    assert any(
        "omits the consequence" in m.content
        for m in model.seen[1]
        if isinstance(m, ToolMessage)
    )


def test_missing_data_contract_cannot_be_bypassed_at_budget_end(
    ctx: ToolContext,
) -> None:
    ctx.question = "If costs are missing, explain that they cannot be calculated."
    ctx.information_retrieved = True
    ctx.last_answer_attempt = True
    for _ in range(2):
        message, submission = loop.submit(ctx, response="Cost data is missing.")
        assert submission is None and "omits the consequence" in message
    assert not ctx.connectors[0].executed


def test_failed_information_lookup_does_not_allow_text_answer(
    ctx: ToolContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object) -> str:
        raise TimeoutError("catalog unavailable")

    monkeypatch.setattr(loop, "information", fail)
    model = ScriptedModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    call("retrieve", "one", query="advertising", purpose="information")
                ],
            ),
            text_submit(response="Advertising data is missing."),
        ]
    )
    result = loop.run_episode(model, ctx, "q")
    assert not ctx.information_retrieved
    assert result.submission is None


@pytest.mark.parametrize("sql", ["DELETE FROM orders", "SELECT * FROM secret_table"])
def test_recovered_sql_still_passes_readonly_and_catalog_checks(
    ctx: ToolContext, sql: str
) -> None:
    result = loop.run_episode(ScriptedModel([text_submit(sql=sql)]), ctx, "q")
    assert result.submission is None
    assert not ctx.connectors[0].executed
