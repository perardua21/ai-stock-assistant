import json

from ai.harness import advisor as adv
from ai.harness.llm import FakeLLM


PREVIOUS = {
    **adv.EMPTY,
    "themes": ["반도체"],
    "risk": "안정형",
    "n_stocks": 3,
    "budget": 10_000_000,
}


def fake_response(data):
    return FakeLLM([{
        "content": json.dumps(data, ensure_ascii=False),
        "tool_calls": [],
    }])


def test_full_investment_preserves_previous_spec():
    llm = FakeLLM([])

    result = adv.parse_request(
        "돈 다 써서 추천해줘",
        PREVIOUS,
        llm,
    )

    assert result == PREVIOUS
    assert len(llm.calls) == 0


def test_stock_count_change_preserves_other_fields():
    result = adv.parse_request(
        "5개로 늘려줘",
        PREVIOUS,
        fake_response({"n_stocks": 5}),
    )

    assert result == {
        **PREVIOUS,
        "n_stocks": 5,
    }


def test_budget_change_preserves_other_fields():
    result = adv.parse_request(
        "2000만원으로 해줘",
        PREVIOUS,
        fake_response({"budget": 20_000_000}),
    )

    assert result == {
        **PREVIOUS,
        "budget": 20_000_000,
    }


def test_risk_change_preserves_other_fields():
    result = adv.parse_request(
        "공격형으로 바꿔줘",
        PREVIOUS,
        fake_response({"risk": "공격형"}),
    )

    assert result == {
        **PREVIOUS,
        "risk": "공격형",
    }


def test_empty_change_preserves_previous_spec():
    result = adv.parse_request(
        "다시 추천해줘",
        PREVIOUS,
        fake_response({}),
    )

    assert result == PREVIOUS


def test_grounded_reply():
    result = {
        "items": [{"name": "테스트기업"}],
        "review_summary": {"failed": 1},
        "cash_weight": 0.8,
    }

    reply = adv.reviewed_reply(PREVIOUS, result)

    assert "80.0%" in reply
    assert "위험 여부를 확인하지 못해" in reply
    assert "보장하지 않습니다" in reply
