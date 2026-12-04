"""通过公共 Web 网关验收真实模型、语义编译和销售问答；不向模型传递答案。"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import http.cookiejar
from http.client import HTTPResponse
import json
from pathlib import Path
import re
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def config() -> dict[str, str]:
    return dict(
        line.split("=", 1)
        for line in (ROOT / ".env").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )


class Client:
    def __init__(self, cfg: dict[str, str]) -> None:
        self.origin = cfg["APP_URL"].rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        self.request(
            "POST",
            "/api/auth/sign-in/email",
            {
                "email": cfg["AUTO_ONTOLOGY_ADMIN_EMAIL"],
                "password": cfg["AUTO_ONTOLOGY_ADMIN_PASSWORD"],
            },
        )

    def open(self, method: str, path: str, body: dict | None = None) -> HTTPResponse:
        request = urllib.request.Request(
            self.origin + path,
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers={"Content-Type": "application/json", "Origin": self.origin},
        )
        return self.opener.open(request, timeout=600)

    def request(self, method: str, path: str, body: dict | None = None) -> dict:
        with self.open(method, path, body) as response:
            return json.load(response)

    def ask(self, question: str, conversation_id: str) -> dict:
        events = []
        done = False
        started = time.monotonic()
        with self.open(
            "POST",
            "/api/chat/completions",
            {
                "question": question,
                "target_db": "sales_demo",
                "conversation_id": conversation_id,
                "prediction": False,
            },
        ) as response:
            for raw in response:
                line = raw.decode().strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    done = True
                    break
                events.append(json.loads(payload))
        answers = [e.get("answer", {}) for e in events if e.get("type") == "result"]
        answer = answers[-1] if answers else {}
        rows = answer.get("sql_response_from_db") or []
        if isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], str):
            rows = json.loads(rows[0])
        if isinstance(rows, str):
            rows = json.loads(rows)
        return {
            "question": question,
            "conversation_id": conversation_id,
            "done": done,
            "seconds": round(time.monotonic() - started, 2),
            "sql": answer.get("sql_code", ""),
            "answer": answer.get("response", ""),
            "rows": rows,
            "events": events,
        }


def save(folder: Path, name: str, value: object) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(
        json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def missing_advertising_explanation(answer: str) -> bool:
    """负例至少明确提到广告支出、数据缺失以及无法计算；仍需人工核对语义。"""
    subject = re.search(
        r"advertising\s+(?:spend|expenses?|costs?|expenditures?)|广告", answer, re.I
    )
    missing = re.search(
        r"\b(?:absent|missing|unavailable|not\s+(?:present|available|included)|"
        r"no\s+(?:\w+\s+){0,5}(?:data|tables|columns|fields)|"
        r"(?:does|do)\s+not\s+(?:contain|include))\b|缺少|缺失|未包含|没有.*数据",
        answer,
        re.I,
    )
    cannot = re.search(
        r"\b(?:cannot|can't|unable\s+to|not\s+possible\s+to)\b.{0,100}"
        r"\b(?:comput\w*|calculat\w*|determin\w*|provid\w*)\b|无法.{0,20}(?:计算|确定|提供)",
        answer,
        re.I | re.S,
    )
    return bool(subject and missing and cannot)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["connect", "status", "test"])
    parser.add_argument("--case", choices=["total", "regions", "products", "negative"])
    args = parser.parse_args()
    cfg = config()
    client = Client(cfg)
    folder = ROOT / ".deploy" / "evidence"
    if args.phase == "connect":
        connection = {
            "type": "postgresql",
            "host": "postgres",
            "port": "5432",
            "user": "ontology_demo_reader",
            "password": cfg["DEMO_READER_PASSWORD"],
            "database": "sales_demo",
            "schemas": ["sales"],
            "table_allow_regex": "^(customers|products|orders|order_items)$",
        }
        existing = client.request("GET", "/api/connections")
        if not any(
            r.get("database_name") == "sales_demo" for r in existing.get("data", [])
        ):
            test = client.request(
                "POST", "/api/connections/test", {"connection": connection}
            )
            assert test.get("success") is True, test
            client.request("POST", "/api/connections", {"connection": connection})
        print(
            "Connection stored. Inspect catalog ingestion before enabling compilation."
        )
        return
    status = client.request("GET", "/api/semantic-compilation/status")
    catalog = client.request("GET", "/api/datasources/dbs")
    terms = client.request("GET", "/api/terms?limit=100")
    save(
        folder, "readiness.json", {"status": status, "catalog": catalog, "terms": terms}
    )
    if args.phase == "status":
        print(
            json.dumps(
                {"status": status, "catalog": catalog, "terms": terms},
                ensure_ascii=False,
            )
        )
        return
    assert (
        status.get("calculated")
        and not status.get("running")
        and status.get("last_success_at")
        and not status.get("last_failure_at")
    ), status
    expected = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    questions = [
        (
            "total",
            "Calculate recognized net sales revenue in CNY for November 2026 and the number of distinct completed orders. Exclude cancelled and refunded orders. Net revenue is quantity times unit_price minus the whole-line discount_amount. Return columns total_revenue and completed_orders.",
        ),
        (
            "regions",
            "For November 2026, show recognized net sales revenue in CNY by customer region. Include completed orders only, excluding cancelled and refunded orders. Subtract each whole-line discount once. Return region and revenue, ordered by revenue descending.",
        ),
        (
            "products",
            "2026年11月，各产品的已完成订单净销售额是多少人民币？排除取消和退款订单，整行折扣只扣一次。按金额降序，返回 product_name 和 revenue。",
        ),
        (
            "negative",
            "What was our advertising spend in November 2026? If advertising spend is absent from this data, explain that it cannot be computed; do not substitute sales revenue.",
        ),
    ]
    report = {
        "tested_at": datetime.now(timezone.utc).isoformat(),
        "origin": cfg["APP_URL"],
        "source_commit": "a397a691000819ffd86457d9a09d1ee8c3ee7291",
        "results": [],
    }
    for name, question in questions:
        if args.case and args.case != name:
            continue
        print("Running " + name, flush=True)
        if name in ("total", "negative"):
            try:
                coverage = client.request(
                    "POST", "/api/question-entity-coverage", {"question": question}
                )
            except urllib.error.HTTPError as exc:
                coverage = {"http_status": exc.code, "error": exc.read().decode()}
            save(folder, name + "-coverage.json", coverage)
        conversation_id = str(uuid.uuid4())
        try:
            result = client.ask(question, conversation_id)
        except Exception as exc:
            # 单个用例失败也保留回执，不能把后续用例一起丢失。
            detail = (
                exc.read().decode()
                if isinstance(exc, urllib.error.HTTPError)
                else str(exc)
            )
            result = {
                "question": question,
                "conversation_id": conversation_id,
                "done": False,
                "sql": "",
                "answer": "",
                "rows": [],
                "events": [{"type": "error", "message": detail}],
            }
        result["case"] = name
        try:
            assert result["done"] and result["answer"]
            assert not any(e.get("type") == "error" for e in result["events"])
            if name == "negative":
                assert not result["sql"] and not result["rows"], (
                    "缺失数据问题不应返回替代指标"
                )
                assert missing_advertising_explanation(result["answer"]), (
                    "必须明确说明广告支出数据缺失、无法计算，通用失败提示不算通过"
                )
            else:
                assert (
                    result["sql"]
                    and isinstance(result["rows"], list)
                    and result["rows"]
                )
                if name == "total":
                    assert len(result["rows"]) == 1
                    row = result["rows"][0]
                    assert list(row) == ["total_revenue", "completed_orders"]
                    assert Decimal(str(row["total_revenue"])) == Decimal(
                        expected["total_revenue"]
                    )
                    assert int(row["completed_orders"]) == expected["completed_orders"]
                else:
                    label = "region" if name == "regions" else "product_name"
                    assert len(result["rows"]) == len(expected[name])
                    assert all(list(r) == [label, "revenue"] for r in result["rows"])
                    actual = {
                        r[label]: Decimal(str(r["revenue"])) for r in result["rows"]
                    }
                    assert actual == {k: Decimal(v) for k, v in expected[name].items()}
                    amounts = [Decimal(str(r["revenue"])) for r in result["rows"]]
                    assert amounts == sorted(amounts, reverse=True)
            result["automatic_check"] = "passed"
        except (AssertionError, KeyError, TypeError, ValueError) as exc:
            result["automatic_check"] = "failed"
            result["failure"] = str(exc) or "断言不满足"
        save(folder, name + ".json", result)
        report["results"].append({k: v for k, v in result.items() if k != "events"})
        save(
            folder,
            f"acceptance-{args.case}.json" if args.case else "acceptance.json",
            report,
        )
        print(name + ": " + result["automatic_check"], flush=True)
    # 数值检查之外还需要人工核对 SQL 口径和文字；报告不冒充语义正确性证明。
    report["manual_review_required"] = (
        "核对 SQL 日期、状态、关联粒度和回答文字；负例必须明确说明广告数据缺失"
    )
    save(
        folder,
        f"acceptance-{args.case}.json" if args.case else "acceptance.json",
        report,
    )
    if any(r["automatic_check"] != "passed" for r in report["results"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
