"""通过产品公共接口添加检索用途说明，不写入测试答案或跳过 SQL 校验。"""

from verify import Client, ROOT, config, save

CONTENT = """For a question that needs stored data values, counts, totals, or grouped results,
first call retrieve with purpose="sql" to obtain the SQL table and column context.
The purpose="information" view describes catalog concepts and does not register
tables as retrieved for SQL execution. If a query is refused because a table was
not retrieved, retrieve that table with purpose="sql" before retrying the query.
For a question about data that may be absent, inspect the catalog with
purpose="information"; if the requested data is absent, explain the limitation
without substituting another metric or inventing a number. Never compute totals
from catalog sample values."""


def main() -> None:
    client = Client(config())
    existing = client.request("GET", "/api/custom-prompts")
    match = next((p for p in existing if p.get("content") == CONTENT), None)
    if match is None:
        match = client.request("POST", "/api/custom-prompts", {"content": CONTENT})
    saved = client.request("GET", "/api/custom-prompts/" + match["id"])
    assert saved["content"] == CONTENT
    save(ROOT / ".deploy" / "evidence", "retrieval-guidance.json", saved)
    print("检索用途说明已保存并回读；未包含测试答案。")


if __name__ == "__main__":
    main()
