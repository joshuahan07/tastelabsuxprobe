"""The model side of the loop: given a screenshot, decide the next action.

`ClaudeModel` calls the Claude API. `ScriptedModel` replays fixed decisions
and is used by the tests and for dry runs without an API key.

What the model receives on every step (and nothing else):
  - the task instruction and done condition (text),
  - its own earlier actions and notes, plus browser-chrome notices such as
    "a file was downloaded" (text),
  - one PNG screenshot of the viewport.
No DOM, HTML, URL, accessibility tree or selectors. See CLAUDE.md.

Each step is a fresh single-turn request rather than a growing conversation,
so the context stays one screenshot long and no earlier images are re-sent.
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, Sequence

DEFAULT_AGENT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "medium"

ACTIONS = ("click", "type", "key", "scroll", "back", "done", "give_up")
PAGE_ACTIONS = ("click", "type", "key", "scroll", "back")  # the ones that touch the page


class ModelError(RuntimeError):
    """The model could not produce a usable decision (refusal, no tool call, API failure)."""


@dataclass
class Decision:
    """One step's output from the model."""
    action: str                         # one of ACTIONS
    reasoning: str = ""
    target: str | None = None           # the model's own name for what it acts on: "Place Order button"
    x: int | None = None
    y: int | None = None
    text: str | None = None             # text to type, or the key name for "key"
    direction: str | None = None        # "up" / "down" for scroll
    # Observations about the screenshot it was shown (i.e. the result of the previous action):
    screen_error: str | None = None     # error / validation message visible on screen, verbatim
    target_visible: bool | None = None  # can it see what it needs for its next move?

    def problems(self, viewport: tuple[int, int]) -> list[str]:
        """Why this decision can't be carried out as given; empty if it's fine."""
        out = []
        if self.action not in ACTIONS:
            return [f"unknown action {self.action!r}"]
        if self.action == "click" or (self.action == "scroll" and (self.x is not None or self.y is not None)):
            if self.x is None or self.y is None:
                out.append(f"{self.action} needs both x and y")
            elif not (0 <= self.x < viewport[0] and 0 <= self.y < viewport[1]):
                out.append(f"({self.x}, {self.y}) is outside the {viewport[0]}x{viewport[1]} screenshot")
        if self.action == "type" and not self.text:
            out.append("type needs text")
        if self.action == "key" and not self.text:
            out.append("key needs a key name in text, e.g. Enter")
        if self.action == "scroll" and self.direction not in ("up", "down"):
            out.append("scroll needs direction up or down")
        return out


@dataclass
class StepContext:
    """Everything the model is allowed to see for one decision."""
    task_instruction: str
    done_when: str | None
    step: int                     # 1-based number of the action being decided
    max_steps: int
    history: list[str]            # one line per earlier action / notice, written by the loop
    screenshot_png: bytes
    viewport: tuple[int, int]
    feedback: str | None = None   # set when the previous decision was rejected


class Model(Protocol):
    name: str

    def decide(self, ctx: StepContext) -> Decision: ...


# --- Scripted model (tests, dry runs) ---------------------------------------

@dataclass
class ScriptedModel:
    """Returns decisions from a list (or a function of the step context), in order.

    Records every StepContext it was given in `.seen` so tests can check what
    a real model would have received. When the script runs out it gives up.
    """
    script: Sequence[Decision] | Callable[[StepContext], Decision]
    name: str = "scripted"
    seen: list[StepContext] = field(default_factory=list)

    def decide(self, ctx: StepContext) -> Decision:
        self.seen.append(ctx)
        if callable(self.script):
            return self.script(ctx)
        index = len(self.seen) - 1
        if index < len(self.script):
            return self.script[index]
        return Decision(action="give_up", reasoning="script exhausted")


# --- Claude ------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are testing a website the way a first-time visitor would. You are given a task \
and a screenshot of the browser viewport, and you choose one action at a time by calling \
the `act` tool. You see only the screenshot: no page source, no URL bar, nothing else.

Act like a person using a mouse and keyboard:
- Click on what you can see. Coordinates are pixels in the screenshot, origin at the top left; \
aim for the center of the control.
- To type into a field, click it first, then use `type`. Use `key` for keys such as Enter, Tab or Escape.
- Scroll when what you need might be above or below the visible area. Give x and y only to \
scroll a specific panel; otherwise the page scrolls.
- `back` is the browser's back button.
- Call `done` once the task is complete and you can see that it is. Call `give_up` if you \
believe the task cannot be completed on this site.

Every call also reports what you see on the current screenshot, which is the result of your \
previous action:
- `screen_error`: the exact text of any error, warning or validation message visible right now, \
or an empty string if there is none.
- `target_visible`: true if the control or information you need for your next move toward the \
goal is visible on this screenshot, false if you still have to look for it.

Name what you act on in `target` the way it appears on screen ("Add to bag button", \
"Email field", "size M option"). Keep `reasoning` to one or two sentences. Do not try to \
work around the site (for example by typing URLs); use it as it is presented. Always respond \
with exactly one `act` call."""

ACT_TOOL = {
    "name": "act",
    "description": "Report what is on the current screenshot and take the next action on the page.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "screen_error": {
                "type": "string",
                "description": "Exact text of any error/validation message visible now; empty string if none.",
            },
            "target_visible": {
                "type": "boolean",
                "description": "Is what you need for your next move visible on this screenshot?",
            },
            "reasoning": {"type": "string", "description": "One or two sentences on why this action."},
            "action": {"type": "string", "enum": list(ACTIONS)},
            "target": {"type": "string", "description": "What you act on, as it appears on screen."},
            "x": {"type": "integer", "description": "Pixel x for click (or scroll inside a panel)."},
            "y": {"type": "integer", "description": "Pixel y for click (or scroll inside a panel)."},
            "text": {"type": "string", "description": "Text to type, or key name for `key`."},
            "direction": {"type": "string", "enum": ["up", "down"], "description": "For scroll."},
        },
        "required": ["screen_error", "target_visible", "reasoning", "action"],
    },
}


def build_user_content(ctx: StepContext) -> list[dict[str, Any]]:
    """The user turn for one step: text context, then the screenshot. Nothing else."""
    lines = [f"Task: {ctx.task_instruction}"]
    if ctx.done_when:
        lines.append(f"The task is complete when: {ctx.done_when}")
    lines.append("")
    if ctx.history:
        lines.append("What you have done so far:")
        lines += [f"  {line}" for line in ctx.history]
    else:
        lines.append("This is the first screen.")
    lines.append("")
    lines.append(f"This is action {ctx.step} of at most {ctx.max_steps}. "
                 f"The screenshot is {ctx.viewport[0]}x{ctx.viewport[1]} pixels.")
    if ctx.feedback:
        lines.append(f"Your previous answer could not be used: {ctx.feedback}")
    return [
        {"type": "text", "text": "\n".join(lines)},
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.standard_b64encode(ctx.screenshot_png).decode("ascii"),
            },
        },
    ]


def decision_from_tool_input(data: dict[str, Any]) -> Decision:
    def opt_int(key):
        value = data.get(key)
        return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    def opt_str(key):
        value = data.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else None

    visible = data.get("target_visible")
    text = data.get("text")
    return Decision(
        action=str(data.get("action", "")),
        reasoning=opt_str("reasoning") or "",
        target=opt_str("target"),
        x=opt_int("x"),
        y=opt_int("y"),
        text=text if isinstance(text, str) and text != "" else None,  # keep spaces in typed text
        direction=opt_str("direction"),
        screen_error=opt_str("screen_error"),
        target_visible=visible if isinstance(visible, bool) else None,
    )


def check_access(model: str = DEFAULT_AGENT_MODEL, client: Any = None) -> str | None:
    """Confirm credentials work and the model exists before a batch starts.

    Returns None when everything is fine, else a message for the user.
    """
    import anthropic

    try:
        client = client or anthropic.Anthropic()
        client.models.retrieve(model)
    except TypeError:
        return ("no Anthropic credentials found: set ANTHROPIC_API_KEY "
                "(see .env.example) or log in with `ant auth login`")
    except anthropic.AuthenticationError:
        return "the Anthropic API rejected the credentials (check ANTHROPIC_API_KEY)"
    except anthropic.NotFoundError:
        return f"unknown model {model!r}"
    except anthropic.APIConnectionError as e:
        return f"could not reach the Anthropic API: {e}"
    return None


class ClaudeModel:
    """Asks Claude for each step's decision through the `act` tool."""

    def __init__(self, model: str = DEFAULT_AGENT_MODEL, effort: str = DEFAULT_EFFORT,
                 client: Any = None, max_attempts: int = 2):
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        self.client = client
        self.name = model
        self.effort = effort
        self.max_attempts = max_attempts
        self.usage = {"input_tokens": 0, "output_tokens": 0, "requests": 0}

    def _request(self, content: list[dict[str, Any]]):
        return self.client.beta.messages.create(
            model=self.name,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            tools=[ACT_TOOL],
            tool_choice={"type": "auto"},  # forced tool_choice is rejected on this model
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # on a safety decline, the API retries on a fallback model
            messages=[{"role": "user", "content": content}],
        )

    def decide(self, ctx: StepContext) -> Decision:
        import anthropic

        content = build_user_content(ctx)
        last_problem = "no response"
        for _attempt in range(self.max_attempts):
            try:
                response = self._request(content)
            except anthropic.RateLimitError:
                time.sleep(10)
                last_problem = "rate limited"
                continue
            except anthropic.APIConnectionError as e:
                last_problem = f"connection error: {e}"
                continue
            except anthropic.APIStatusError as e:
                raise ModelError(f"API error {e.status_code}: {e.message}") from e
            except TypeError as e:  # the SDK's "could not resolve authentication method"
                raise ModelError(f"no Anthropic credentials: {e}") from e

            self.usage["requests"] += 1
            usage = getattr(response, "usage", None)
            if usage is not None:
                self.usage["input_tokens"] += getattr(usage, "input_tokens", 0) or 0
                self.usage["output_tokens"] += getattr(usage, "output_tokens", 0) or 0

            if response.stop_reason == "refusal":
                details = getattr(response, "stop_details", None)
                raise ModelError(f"model refused ({getattr(details, 'category', None)})")
            if response.stop_reason == "max_tokens":
                last_problem = "response hit max_tokens"
                continue
            calls = [b for b in response.content if getattr(b, "type", None) == "tool_use" and b.name == "act"]
            if calls:
                return decision_from_tool_input(dict(calls[0].input))
            last_problem = "the response had no act tool call"
            content = content + [{"type": "text", "text": "Respond by calling the act tool."}]
        raise ModelError(last_problem)
