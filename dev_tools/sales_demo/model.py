"""按销售样例原始口径校正描述并保存净额定义，保留前后导出供复核。"""

from copy import deepcopy
import hashlib
from pathlib import Path
from typing import Any

import yaml

from verify import Client, ROOT, config, save

DISCOUNT = (
    "整行折扣金额，单位人民币 CNY；不是百分比，也不是单件折扣。"
    "Whole-line discount amount in CNY, not a rate or percentage. "
    "Subtract it exactly once per order_items row: quantity * unit_price - discount_amount."
)
NAME = "Net Sales Amount"
DESCRIPTION = (
    "净销售额，单位 CNY：quantity * unit_price - discount_amount；整行折扣只扣一次。"
    "Net sales revenue per order item, completed orders only. "
    "Grain: item_id; sum over items for product, region or total revenue. "
    "Filter periods by orders.order_date. Cancelled and refunded orders are excluded. "
    "Source columns are NOT NULL. Empty populations have no amount unless the caller specifies zero."
)
EXPRESSION = (
    "SELECT i.quantity * i.unit_price - i.discount_amount AS net_sales_amount "
    "FROM sales.order_items i JOIN sales.orders o ON i.order_id = o.order_id "
    "WHERE o.status = 'completed'"
)


def export(client: Client, database_id: str, path: Path) -> dict[str, Any]:
    with client.open(
        "POST",
        "/api/model/export",
        {"databases": [database_id], "format": "auto_ontology"},
    ) as response:
        raw = response.read()
    path.write_bytes(raw)
    path.chmod(0o600)
    return yaml.safe_load(raw)


def main() -> None:
    client = Client(config())
    folder = ROOT / ".deploy" / "evidence"
    folder.mkdir(parents=True, exist_ok=True)
    database = next(
        d
        for d in client.request("GET", "/api/datasources/dbs")["data"]
        if d["name"] == "sales_demo"
    )
    # 每次执行均保留当前快照，首份回滚材料不被重复运行覆盖。
    before_path = folder / "model-current-before.yaml"
    before = export(client, database["id"], before_path)
    original = folder / "model-before.yaml"
    if not original.exists():
        original.write_bytes(before_path.read_bytes())
        original.chmod(0o600)
    tables = [
        table
        for db in before["data_layer"]["databases"]
        for schema in db["schemas"]
        for table in schema["tables"]
        if schema["name"] == "sales"
    ]
    table = next(t for t in tables if t["name"] == "order_items")
    column = next(c for c in table["columns"] if c["name"] == "discount_amount")
    term = next(
        t for t in before["semantic_layer"]["terms"] if table["id"] in t["represents"]
    )
    attribute = next(
        a for a in term["columns_attributes"] if a["column_id"] == column["id"]
    )
    if column["description"] != DISCOUNT:
        client.request("PATCH", "/api/nodes/" + column["id"], {"description": DISCOUNT})
    if attribute["description"] != DISCOUNT:
        client.request(
            "PATCH",
            f"/api/terms/{term['id']}/column-attributes/{attribute['id']}",
            {"description": DISCOUNT},
        )
    current = client.request("GET", f"/api/terms/{term['id']}/sql-attributes")["data"]
    existing = next(
        (a for a in current if a["name"] == NAME and a["term_id"] == term["id"]), None
    )
    payload = {
        "name": NAME,
        "description": DESCRIPTION,
        "expression": EXPRESSION,
        "term_id": term["id"],
        "source": "manual",
    }
    validation = client.request(
        "POST",
        "/api/sql-attributes/validate",
        {
            "expression": EXPRESSION,
            "term_id": term["id"],
            **({"attribute_id": existing["id"]} if existing else {}),
        },
    )
    assert validation["data"]["valid"], validation
    if existing:
        current_definition = client.request(
            "GET", "/api/sql-attributes/" + existing["id"]
        )["data"]
        if all(current_definition.get(k) == payload[k] for k in payload):
            written = current_definition
        else:
            written = client.request(
                "PUT", "/api/sql-attributes/" + existing["id"], payload
            )["data"]
    else:
        written = client.request("POST", "/api/sql-attributes", payload)["data"]
    readback = client.request("GET", "/api/sql-attributes/" + written["id"])["data"]
    assert readback["name"] == NAME and readback["description"] == DESCRIPTION
    assert readback["term_id"] == term["id"]
    assert readback["expression"] == validation["data"]["expression"]
    after_path = folder / "model-after.yaml"
    after = export(client, database["id"], after_path)
    expected = yaml.safe_load(original.read_bytes())
    for db in expected["data_layer"]["databases"]:
        for schema in db["schemas"]:
            for item in schema["tables"]:
                for c in item["columns"]:
                    if c["id"] == column["id"]:
                        c["description"] = DISCOUNT
    for t in expected["semantic_layer"]["terms"]:
        for a in t["columns_attributes"]:
            if a["id"] == attribute["id"]:
                a["description"] = DISCOUNT
    # 新 SQL 定义单独核对，其余导出内容必须与预期元数据变更完全一致。
    expected["semantic_layer"]["sql_attributes"]["manual"] = [
        a
        for a in expected["semantic_layer"]["sql_attributes"]["manual"]
        if a["id"] != written["id"]
    ]
    actual = deepcopy(after)
    definition = next(
        a
        for a in actual["semantic_layer"]["sql_attributes"]["manual"]
        if a["id"] == written["id"]
    )
    assert definition["name"] == NAME and definition["description"] == DESCRIPTION
    assert definition["sql"] == readback["expression"]
    assert definition["term_id"] == term["id"]
    actual["semantic_layer"]["sql_attributes"]["manual"] = [
        a
        for a in actual["semantic_layer"]["sql_attributes"]["manual"]
        if a["id"] != written["id"]
    ]
    receipt = {
        "database_id": database["id"],
        "column_id": column["id"],
        "term_id": term["id"],
        "attribute_id": attribute["id"],
        "description": DISCOUNT,
        "validation": validation,
        "readback": readback,
        "exported_definition": definition,
        "unrelated_export_content_unchanged": actual == expected,
        "before_sha256": hashlib.sha256(before_path.read_bytes()).hexdigest(),
        "original_backup_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
        "after_sha256": hashlib.sha256(after_path.read_bytes()).hexdigest(),
        "certification": "No certification flags were set by this script",
        "rollback": "Restore saved column and attribute descriptions through PATCH; delete the created SQL attribute only after checking its id. No reset or replace import was used.",
    }
    save(folder, "semantic-model-change.json", receipt)
    assert actual == expected, "导出存在额外差异，请检查前后 YAML，不能宣称精确回读通过"
    print("净销售额定义已校验、保存、回读；其他导出内容保持一致。")


if __name__ == "__main__":
    main()
