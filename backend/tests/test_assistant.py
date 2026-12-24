"""The chat assistant: right prices, spine tool, limits. The AI is a stand-in, so running this costs nothing."""
import json
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assistant  # noqa: E402
from book_pass import config  # noqa: E402

RealClient = assistant.httpx.AsyncClient


def make(monkeypatch, answers, prices=None, spine=None):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    sent, answers = [], list(answers)

    def reply(req):
        sent.append(json.loads(req.content))
        a = answers.pop(0) if len(answers) > 1 else answers[0]
        return a if isinstance(a, assistant.httpx.Response) else assistant.httpx.Response(200, json=a)

    monkeypatch.setattr(assistant.httpx, "AsyncClient",
                        lambda **k: RealClient(transport=assistant.httpx.MockTransport(reply)))

    async def _prices():
        return {**config.public_pricing(),
                "founding": {"total": 100, "left": 97, "price_cents": 799, "book_price_cents": 3999}}

    async def _spine(d):
        return {"spine_width": 0.5, "spine_is_estimate": False}

    app = FastAPI()
    app.include_router(assistant.build_router(client_ip=lambda r: "1.1.1.1", get_prices=prices or _prices,
                                              spine=spine or _spine))
    return TestClient(app), sent


def said(text):
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": text}]}


def wants_spine(**kw):
    return {"stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": "t1", "name": "calculateSpine", "input": kw}]}


def ask(c, text="How much is it?", before=()):
    return c.post("/assistant", json={"messages": [*before, {"role": "user", "text": text}]})


def test_answers_with_todays_prices(monkeypatch):
    monkeypatch.setenv("SPARKPREP_PRICING_MODEL", "book_pass")
    c, sent = make(monkeypatch, [said("It's $74.99.")])
    assert ask(c).json() == {"reply": "It's $74.99."}
    live = sent[0]["system"][1]["text"]
    for want in ("$74.99", "$49.99 for members", "14 days", "$9.99 a month. No book included", "$7.99 a month",
                 "97 of 100"):
        assert want in live


def test_never_guesses_a_price_it_cannot_read(monkeypatch):
    async def broken():
        raise RuntimeError
    c, sent = make(monkeypatch, [said("See /pricing.")], prices=broken)
    assert ask(c).status_code == 200
    assert "Don't quote any price" in sent[0]["system"][1]["text"]


def test_uses_the_real_spine_calculator(monkeypatch):
    c, sent = make(monkeypatch, [wants_spine(page_count=200), said("Half an inch.")])
    assert ask(c).json()["reply"] == "Half an inch."
    assert "0.5" in sent[1]["messages"][-1]["content"][0]["content"]


def test_a_spine_problem_does_not_break_the_chat(monkeypatch):
    async def bad(d):
        raise ValueError
    c, sent = make(monkeypatch, [wants_spine(), said("How many pages?")], spine=bad)
    assert ask(c).status_code == 200
    assert sent[1]["messages"][-1]["content"][0]["is_error"] is True


def test_plain_words_when_the_ai_is_down_or_not_set_up(monkeypatch):
    c, _ = make(monkeypatch, [assistant.httpx.Response(529, text="overloaded")])
    r = ask(c)
    assert r.status_code == 502 and "try again" in r.json()["detail"]
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert ask(c).status_code == 503


def test_limits(monkeypatch):
    c, sent = make(monkeypatch, [said("hi")])
    assert ask(c, "x" * 2001).status_code == 400
    assert c.post("/assistant", json={"messages": []}).status_code == 422
    ask(c, before=[{"role": "user" if i % 2 == 0 else "assistant", "text": "old"} for i in range(40)])
    assert len(sent[0]["messages"]) <= assistant.KEEP and sent[0]["messages"][0]["role"] == "user"
    codes = [ask(c).status_code for _ in range(assistant.PER_HOUR)]
    assert codes[-1] == 429 and codes.count(200) == assistant.PER_HOUR - 1


def test_the_real_server_answers_with_real_prices_and_the_real_calculator(monkeypatch):
    import server
    monkeypatch.setenv("SPARKPREP_PRICING_MODEL", "book_pass")
    _, sent = make(monkeypatch, [wants_spine(page_count=200, paper_type="white_50lb", trim_size="6x9",
                                             binding="paperback", platform="kdp"), said("0.45 inches.")])
    origin = "https://legenddary-sparkprep.netlify.app"
    r = TestClient(server.app).post("/api/assistant", headers={"Origin": origin},
                                    json={"messages": [{"role": "user", "text": "How wide is my spine?"}]})
    assert r.json() == {"reply": "0.45 inches."}
    assert r.headers["access-control-allow-origin"] == origin
    assert "$74.99" in sent[0]["system"][1]["text"] and "Prices can't be read" not in sent[0]["system"][1]["text"]
    assert sent[1]["messages"][-1]["content"][0]["is_error"] is False
