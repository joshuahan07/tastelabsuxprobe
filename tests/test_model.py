"""The model interface: what Claude is sent, and how its answers are read. No network."""

import base64
import json
from types import SimpleNamespace

import pytest

from agent.model import (
    ACT_TOOL, ClaudeModel, Decision, ModelError, ScriptedModel, StepContext,
    build_user_content, decision_from_tool_input,
)

PNG = b"\x89PNG\r\n\x1a\nfake"


def ctx(**kw):
    base = dict(task_instruction="Buy a hat.", done_when="Order confirmed.", step=3, max_steps=20,
                history=["1. clicked Shop link at (10, 20) (open the shop)"], screenshot_png=PNG,
                viewport=(1280, 800))
    base.update(kw)
    return StepContext(**base)


# --- what the model sees --------------------------------------------------------

def test_user_content_is_one_text_block_and_one_screenshot():
    content = build_user_content(ctx())
    assert [b["type"] for b in content] == ["text", "image"]
    assert content[1]["source"]["media_type"] == "image/png"
    assert base64.standard_b64decode(content[1]["source"]["data"]) == PNG
    text = content[0]["text"]
    assert "Buy a hat." in text and "Order confirmed." in text
    assert "action 3 of at most 20" in text
    assert "1280x800" in text


def test_user_content_carries_feedback_on_rejected_answer():
    text = build_user_content(ctx(feedback="(2000, 5) is outside the screenshot"))[0]["text"]
    assert "could not be used" in text and "(2000, 5)" in text


def test_context_has_no_page_internals():
    """CLAUDE.md: screenshots only. StepContext has no field that could carry DOM or URLs."""
    fields = set(StepContext.__dataclass_fields__)
    assert fields == {"task_instruction", "done_when", "step", "max_steps", "history",
                      "screenshot_png", "viewport", "feedback"}


# --- parsing answers ------------------------------------------------------------

def test_decision_from_tool_input():
    d = decision_from_tool_input({"screen_error": "", "target_visible": True, "reasoning": " go ",
                                  "action": "click", "target": "Buy button", "x": 10, "y": 20})
    assert d == Decision(action="click", reasoning="go", target="Buy button", x=10, y=20,
                         screen_error=None, target_visible=True)


def test_decision_keeps_spaces_in_typed_text():
    d = decision_from_tool_input({"screen_error": "Card declined", "target_visible": False,
                                  "reasoning": "r", "action": "type", "text": " 4242 "})
    assert d.text == " 4242 " and d.screen_error == "Card declined"


@pytest.mark.parametrize("decision, problem", [
    (Decision("click"), "needs both x and y"),
    (Decision("click", x=1280, y=10), "outside"),
    (Decision("type"), "needs text"),
    (Decision("key"), "key name"),
    (Decision("scroll"), "direction"),
    (Decision("scroll", direction="down", x=5), "needs both x and y"),
    (Decision("teleport"), "unknown action"),
])
def test_decision_problems(decision, problem):
    assert any(problem in p for p in decision.problems((1280, 800)))


@pytest.mark.parametrize("decision", [
    Decision("click", x=0, y=799), Decision("type", text="hi"), Decision("key", text="Enter"),
    Decision("scroll", direction="up"), Decision("back"), Decision("done"), Decision("give_up"),
])
def test_valid_decisions_have_no_problems(decision):
    assert decision.problems((1280, 800)) == []


def test_tool_schema_is_strict_and_closed():
    schema = ACT_TOOL["input_schema"]
    assert ACT_TOOL["strict"] is True
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) <= set(schema["properties"])
    json.dumps(ACT_TOOL)  # serializable


# --- ClaudeModel against a fake client -----------------------------------------------

class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def fake_client(*responses):
    messages = FakeMessages(responses)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def response(stop_reason="tool_use", tool_input=None, text=None):
    content = []
    if text:
        content.append(SimpleNamespace(type="text", text=text))
    if tool_input is not None:
        content.append(SimpleNamespace(type="tool_use", name="act", input=tool_input, id="t1"))
    return SimpleNamespace(stop_reason=stop_reason, content=content, stop_details=None,
                           usage=SimpleNamespace(input_tokens=100, output_tokens=20))


ACT = {"screen_error": "", "target_visible": True, "reasoning": "r", "action": "back"}


def test_claude_model_request_shape():
    client, messages = fake_client(response(tool_input=ACT))
    model = ClaudeModel(client=client)
    assert model.decide(ctx()).action == "back"

    call = messages.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["tool_choice"] == {"type": "auto"}  # forced tool choice 400s on this model
    assert call["tools"] == [ACT_TOOL]
    assert call["output_config"] == {"effort": "medium"}
    assert len(call["messages"]) == 1 and call["messages"][0]["role"] == "user"
    types = [b["type"] for b in call["messages"][0]["content"]]
    assert types == ["text", "image"]
    assert model.usage == {"input_tokens": 100, "output_tokens": 20, "requests": 1}


def test_claude_model_reprompts_when_no_tool_call():
    client, messages = fake_client(response("end_turn", text="I think I should click."),
                                   response(tool_input=ACT))
    assert ClaudeModel(client=client).decide(ctx()).action == "back"
    assert len(messages.calls) == 2
    assert messages.calls[1]["messages"][0]["content"][-1]["text"].startswith("Respond by calling")


def test_claude_model_gives_up_after_repeated_misses():
    client, _ = fake_client(response("end_turn", text="hmm"), response("end_turn", text="hmm"))
    with pytest.raises(ModelError, match="no act tool call"):
        ClaudeModel(client=client).decide(ctx())


def test_claude_model_refusal_is_an_error():
    client, _ = fake_client(response("refusal"))
    with pytest.raises(ModelError, match="refused"):
        ClaudeModel(client=client).decide(ctx())


def test_scripted_model_replays_then_gives_up():
    m = ScriptedModel([Decision("back")])
    assert m.decide(ctx()).action == "back"
    assert m.decide(ctx()).action == "give_up"
    assert len(m.seen) == 2


def test_check_access_reports_missing_credentials():
    from agent.model import check_access

    class NoAuth:
        class models:
            @staticmethod
            def retrieve(name):
                raise TypeError("Could not resolve authentication method.")
    assert "ANTHROPIC_API_KEY" in check_access(client=NoAuth())


def test_check_access_ok():
    from agent.model import check_access
    client = SimpleNamespace(models=SimpleNamespace(retrieve=lambda name: None))
    assert check_access(client=client) is None


def test_missing_credentials_at_request_time_is_a_model_error():
    class Raises:
        def create(self, **kw):
            raise TypeError("Could not resolve authentication method.")
    client = SimpleNamespace(beta=SimpleNamespace(messages=Raises()))
    with pytest.raises(ModelError, match="credentials"):
        ClaudeModel(client=client).decide(ctx())
