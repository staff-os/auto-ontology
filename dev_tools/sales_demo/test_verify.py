"""验收门槛的回归测试：不能把通用失败文案当成缺失数据解释。"""

import pytest

from dev_tools.sales_demo.verify import missing_advertising_explanation


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (
            "I couldn't write a query that answers this question from the data I could find. Try rephrasing it, or name the table or measure you mean.",
            False,
        ),
        ("Advertising spend is unavailable.", False),
        (
            "Advertising spend cannot be computed because the catalog contains no advertising data.",
            True,
        ),
        (
            "The catalog does not include advertising expenses. This cannot be calculated from sales revenue.",
            True,
        ),
        ("广告支出数据缺失，无法计算 2026 年 11 月的广告费用。", True),
        ("Advertising spend was CNY 20400.", False),
    ],
)
def test_negative_explanation_gate(answer: str, expected: bool) -> None:
    assert missing_advertising_explanation(answer) is expected
