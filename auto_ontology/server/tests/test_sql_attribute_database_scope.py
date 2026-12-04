"""同名 schema/表并存时，SQL 属性必须保存目标库的节点引用。"""

from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pandas as pd
import pytest

from auto_ontology.catalog.constants import Labels
from auto_ontology.catalog.model import CatalogNode, Schema
from auto_ontology.server.sql_attributes import service


@pytest.fixture
def connections(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        service,
        "get_connectors",
        lambda: [
            SimpleNamespace(database_name="old_db", dialect="postgres"),
            SimpleNamespace(database_name="new_db", dialect="postgres"),
        ],
    )


def schema(database: str) -> Schema:
    return Schema(
        CatalogNode(database, label=Labels.DB, props={"name": database}),
        pd.DataFrame(
            [
                {
                    "table_name": "orders",
                    "table_schema": "sales",
                    "id": database + "-table",
                }
            ]
        ),
        pd.DataFrame(
            [
                {
                    "table_name": "orders",
                    "table_schema": "sales",
                    "column_name": "amount",
                    "data_type": "numeric",
                    "id": database + "-column",
                }
            ]
        ),
        "sales",
        is_creation_mode=False,
    )


@pytest.mark.parametrize("operation", ["validate", "create", "update"])
def test_same_named_tables_bind_to_explicit_database(
    monkeypatch: pytest.MonkeyPatch, connections: None, operation: str
) -> None:
    sql = "SELECT amount FROM new_db.sales.orders"
    monkeypatch.setattr(
        service, "get_schemas", lambda name: {"sales": schema(name or "old_db")}
    )
    monkeypatch.setattr(service, "get_dialects", lambda name: ["postgres"])
    monkeypatch.setattr(service, "find_attr_by_expression", lambda **kwargs: None)
    monkeypatch.setattr(service, "find_attr_by_name", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        service,
        "get_slim_term_by_id",
        lambda term_id: {"id": term_id, "name": "Orders"},
    )
    parsed = []
    original_validate = service.validate_sql

    def validate(*args: Any) -> Any:
        result = original_validate(*args)
        parsed.append(result)
        return result

    monkeypatch.setattr(service, "validate_sql", validate)
    monkeypatch.setattr(
        service, "_persist_attr_with_sql", lambda *args: {"id": "attribute"}
    )
    monkeypatch.setattr(service, "link_to_term", Mock())
    monkeypatch.setattr(service, "get_semantic_vdb", Mock())
    monkeypatch.setattr(service, "get_embed_params", Mock())
    embed = Mock()
    monkeypatch.setattr(service, "_embed_sql_attribute", embed)
    reembed = Mock()
    monkeypatch.setattr(service, "_reembed_sql_attribute", reembed)
    monkeypatch.setattr(
        service,
        "get_full_sql_attribute_by_id",
        lambda attr_id: {"id": attr_id, "name": "Net", "expression": sql},
    )
    monkeypatch.setattr(service, "detach_existing_sql_edges", Mock())
    monkeypatch.setattr(service.sql_attr_dal, "update_sql_attribute", Mock())

    if operation == "validate":
        service.validate_sql_attribute(expression=sql, term_id="term")
    elif operation == "create":
        service.create_sql_attribute(
            name="Net", description="金额", expression=sql, term_id="term"
        )
        assert embed.call_args.kwargs["database_name"] == "new_db"
    else:
        service.update_sql_attribute(
            attr_id="attribute", name="Net", expression=sql, term_id="term"
        )
        reembed.assert_called_once_with("attribute", "new_db")
    assert set(parsed[0].get_tables_ids()) == {"new_db-table"}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT amount FROM sales.orders",
        "SELECT a.amount FROM old_db.sales.orders a JOIN new_db.sales.orders b ON a.amount=b.amount",
        "SELECT amount FROM unknown_db.sales.orders",
    ],
)
def test_ambiguous_or_foreign_scope_is_rejected_before_write(
    monkeypatch: pytest.MonkeyPatch, connections: None, sql: str
) -> None:
    persist = Mock()
    monkeypatch.setattr(service, "_persist_attr_with_sql", persist)
    with pytest.raises(service.SqlAttributeSqlError):
        service.create_sql_attribute(
            name="Net", description="金额", expression=sql, term_id="term"
        )
    persist.assert_not_called()


def test_literal_is_not_a_database_reference(connections: None) -> None:
    assert (
        service._resolve_database_name(
            None, "SELECT 'old_db.sales.orders', amount FROM new_db.sales.orders"
        )
        == "new_db"
    )


def test_explicit_internal_connector_still_scopes_unqualified_sql(
    connections: None,
) -> None:
    assert (
        service._resolve_database_name("new_db", "SELECT amount FROM sales.orders")
        == "new_db"
    )


def test_internal_connector_cannot_silently_override_sql_database(
    connections: None,
) -> None:
    with pytest.raises(service.SqlAttributeSqlError, match="does not match"):
        service._resolve_database_name(
            "old_db", "SELECT amount FROM new_db.sales.orders"
        )


def test_single_connector_preserves_unqualified_sql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        service,
        "get_connectors",
        lambda: [SimpleNamespace(database_name="only_db", dialect="postgres")],
    )
    assert (
        service._resolve_database_name(None, "SELECT amount FROM sales.orders")
        == "only_db"
    )


def test_disconnected_catalog_validation_remains_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "get_connectors", lambda: [])
    assert (
        service._resolve_database_name(None, "SELECT amount FROM sales.orders") is None
    )


def test_quoted_database_name(connections: None) -> None:
    assert (
        service._resolve_database_name(None, 'SELECT amount FROM "new_db".sales.orders')
        == "new_db"
    )
