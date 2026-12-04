# SPDX-License-Identifier: Apache-2.0

from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import pytest

from auto_ontology.vdb import get_data_vdb, get_semantic_vdb


@pytest.mark.parametrize("factory", [get_data_vdb, get_semantic_vdb])
def test_embedding_dimension_reaches_both_collections(
    monkeypatch: pytest.MonkeyPatch, factory: Callable[..., Any]
) -> None:
    # 数据目录与语义层必须使用相同的模型维度。
    monkeypatch.setenv("EMBED_DIMENSIONS", "1024")
    with (
        patch(
            "auto_ontology.vdb.get_postgres_connection_string",
            return_value="postgresql://test",
        ),
        patch("auto_ontology.vdb.PostgresVDB") as store,
    ):
        factory()
    assert store.call_args.kwargs["vector_size"] == 1024


def test_default_embedding_dimension_is_preserved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("EMBED_DIMENSIONS", raising=False)
    with (
        patch(
            "auto_ontology.vdb.get_postgres_connection_string",
            return_value="postgresql://test",
        ),
        patch("auto_ontology.vdb.PostgresVDB") as store,
    ):
        get_data_vdb()
    assert store.call_args.kwargs["vector_size"] == 2048


@pytest.mark.parametrize("value", ["0", "-1", "invalid"])
def test_invalid_embedding_dimension_fails_before_store(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("EMBED_DIMENSIONS", value)
    with (
        patch(
            "auto_ontology.vdb.get_postgres_connection_string",
            return_value="postgresql://test",
        ),
        patch("auto_ontology.vdb.PostgresVDB") as store,
    ):
        with pytest.raises(ValueError):
            get_data_vdb()
    store.assert_not_called()
