# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

import pytest
import sqlglot

from auto_ontology.retrieval.text_to_sql.react.output_contract import (
    missing_data_contract_rejection,
    output_contract_rejection,
    requested_output_names,
)


@pytest.mark.parametrize(
    ("question", "response", "rejected"),
    [
        (
            "If campaign costs are absent, explain that they cannot be computed.",
            "Campaign costs are not present in the available data.",
            True,
        ),
        (
            "If staffing data is missing, explain why the value cannot be calculated.",
            "No tables contain staffing data. The catalog only covers sales.",
            True,
        ),
        (
            "如果缺少成本数据，请说明无法计算。",
            "当前数据没有成本数据。",
            True,
        ),
        (
            "If costs are unavailable, explain why they cannot be determined.",
            "Costs are unavailable, so the requested value cannot be determined.",
            False,
        ),
        (
            "如果缺失成本数据，请说明无法计算。",
            "缺失成本字段，因此无法计算该指标。",
            False,
        ),
        (
            "List missing catalog descriptions.",
            "Three descriptions are missing.",
            False,
        ),
        ("Explain the order status field.", "The field is not present.", False),
        (
            "If cost data is absent, explain why it cannot be computed.",
            "The cost field records whole-line cost in CNY.",
            False,
        ),
    ],
)
def test_missing_data_consequence_contract(
    question: str, response: str, rejected: bool
) -> None:
    assert bool(missing_data_contract_rejection(question, response)) is rejected


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (
            "Return region and revenue, ordered by revenue descending.",
            ["region", "revenue"],
        ),
        (
            "Return columns total_revenue and completed_orders.",
            ["total_revenue", "completed_orders"],
        ),
        ("按金额降序，返回 product_name 和 revenue。", ["product_name", "revenue"]),
        (
            'Return fields "Region", `Revenue`, and orders.',
            ["Region", "Revenue", "orders"],
        ),
        ("Return column revenue.", ["revenue"]),
        ("返回列 revenue。", ["revenue"]),
        ("Return customer names and total revenue.", None),
        ("Return revenue for each region.", None),
        ("Return all columns.", None),
        ("Return region and revenue if available.", None),
        ("Return a and a.", None),
        ("Return a and b. Return c and d.", None),
        ("What is advertising spend?", None),
        ("Do not return region and revenue.", None),
        ("不要返回 region 和 revenue。", None),
    ],
)
def test_explicit_output_names(question: str, expected: list[str] | None) -> None:
    assert requested_output_names(question) == expected


@pytest.mark.parametrize(
    ("sql", "accepted"),
    [
        ("SELECT region, SUM(amount) AS revenue FROM orders GROUP BY region", True),
        (
            "SELECT region, SUM(amount) AS net_revenue FROM orders GROUP BY region",
            False,
        ),
        ("SELECT SUM(amount) AS revenue, region FROM orders GROUP BY region", False),
        ("SELECT region, amount AS revenue, id FROM orders", False),
        ("SELECT * FROM orders", False),
        (
            "WITH t AS (SELECT region, amount AS net_revenue FROM orders) SELECT region, net_revenue AS revenue FROM t",
            True,
        ),
        (
            "SELECT region, amount AS revenue FROM orders UNION ALL SELECT region, amount AS other FROM orders",
            True,
        ),
    ],
)
def test_outer_projection(sql: str, accepted: bool) -> None:
    statement = sqlglot.parse_one(sql, dialect="postgres")
    result = output_contract_rejection(
        "Return region and revenue.", statement, "postgres"
    )
    assert (result is None) is accepted


def test_case_folding_does_not_mutate_query() -> None:
    statement = sqlglot.parse_one(
        'SELECT region AS Region, amount AS "Revenue" FROM orders'
    )
    before = statement.sql()
    assert output_contract_rejection(
        'Return "Region" and "Revenue".', statement, "postgres"
    )
    assert (
        output_contract_rejection('Return region and "Revenue".', statement, "postgres")
        is None
    )
    assert statement.sql() == before


def test_case_insensitive_lookup_does_not_fold_sqlite_result_aliases() -> None:
    statement = sqlglot.parse_one(
        "SELECT region AS Region, amount AS Revenue FROM orders"
    )
    assert (
        output_contract_rejection("Return Region and Revenue.", statement, "sqlite")
        is None
    )
