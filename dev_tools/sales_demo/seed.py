"""在独立测试容器中创建销售样例和只读账号，并验证手写基准 SQL。"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CONTAINER = os.environ.get("DEMO_POSTGRES_CONTAINER", "ontology-demo-postgres")


def settings() -> dict[str, str]:
    return dict(
        line.split("=", 1)
        for line in (ROOT / ".env").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )


def sql(statement: str, database: str = "sales_demo") -> str:
    result = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            CONTAINER,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            database,
            "-At",
        ],
        input=statement,
        text=True,
        capture_output=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout.strip()


def main() -> None:
    cfg = settings()
    if sql("SELECT 1 FROM pg_database WHERE datname='sales_demo';", "postgres") != "1":
        sql("CREATE DATABASE sales_demo;", "postgres")
    if (
        sql("SELECT 1 FROM pg_roles WHERE rolname='ontology_demo_reader';", "postgres")
        != "1"
    ):
        # 密码只从受限文件读入并通过 stdin 发送，不进入进程参数或输出。
        password = cfg["DEMO_READER_PASSWORD"].replace("'", "''")
        sql(
            "CREATE ROLE ontology_demo_reader LOGIN PASSWORD '" + password + "';",
            "postgres",
        )
    sql((HERE / "seed.sql").read_text(encoding="utf-8"))
    sql("""
        GRANT CONNECT ON DATABASE sales_demo TO ontology_demo_reader;
        GRANT USAGE ON SCHEMA sales TO ontology_demo_reader;
        GRANT SELECT ON ALL TABLES IN SCHEMA sales TO ontology_demo_reader;
        ALTER ROLE ontology_demo_reader SET default_transaction_read_only=on;
    """)
    scope = """FROM sales.order_items i
        JOIN sales.orders o USING (order_id)
        JOIN sales.customers c USING (customer_id)
        JOIN sales.products p USING (product_id)
        WHERE o.status='completed'
        AND o.order_date >= DATE '2026-11-01'
        AND o.order_date < DATE '2026-12-01'"""
    metric = "SUM(i.quantity*i.unit_price-i.discount_amount)"

    def rows(statement: str) -> list[dict]:
        return json.loads(
            sql("SELECT coalesce(json_agg(t),'[]'::json) FROM (" + statement + ") t;")
        )

    evidence = {
        "total": rows(
            f"SELECT {metric} AS total_revenue, COUNT(DISTINCT o.order_id) AS completed_orders {scope}"
        ),
        "regions": rows(
            f"SELECT c.region, {metric} AS revenue {scope} GROUP BY c.region ORDER BY revenue DESC"
        ),
        "products": rows(
            f"SELECT p.product_name, {metric} AS revenue {scope} GROUP BY p.product_name ORDER BY revenue DESC"
        ),
        "source_rows": {
            table: int(sql(f"SELECT count(*) FROM sales.{table}"))
            for table in ["customers", "products", "orders", "order_items"]
        },
    }
    expected = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    assert evidence["total"][0]["total_revenue"] == float(expected["total_revenue"])
    assert evidence["total"][0]["completed_orders"] == expected["completed_orders"]
    for group, label in [("regions", "region"), ("products", "product_name")]:
        assert {r[label]: float(r["revenue"]) for r in evidence[group]} == {
            k: float(v) for k, v in expected[group].items()
        }
    assert evidence["source_rows"] == expected["source_rows"]
    output = ROOT / ".deploy" / "evidence"
    output.mkdir(parents=True, exist_ok=True)
    (output / "source-baseline.json").write_text(
        json.dumps(evidence, indent=2), encoding="utf-8"
    )
    print(json.dumps({"source_baseline": "passed", **evidence}, ensure_ascii=False))


if __name__ == "__main__":
    main()
