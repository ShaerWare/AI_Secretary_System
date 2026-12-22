"""Long documents and long answers in the admin chat.

Regression for 2026-12-22: a member pasted a 77K-char transcript into a session with
250K chars of attached files and asked for a detailed summary by month. The local
Qwen stopped after two months (finish_reason=length), and on the follow-up the
trimmer dropped the transcript while keeping all the attached files, so the model
said it had no source text.
"""

from unittest.mock import patch

from app.utils import tokens
from app.utils.tokens import FILES_CUT_NOTE, FILES_END, FILES_START, trim_messages
from cloud_llm_service import ReportingStream
from modules.chat import facade


def _count(messages):
    # Deterministic: 1 token per char, no tiktoken.
    return sum(len(m["content"]) if isinstance(m.get("content"), str) else 0 for m in messages)


def _system(files: str) -> dict:
    return {
        "role": "system",
        "content": f"You are helpful.\n\n{FILES_START}\n{files}\n{FILES_END}\ntail-rules",
    }


@patch.object(tokens, "count_message_tokens", _count)
@patch.object(tokens, "count_tokens", lambda text, model="gpt-4": len(text))
class TestTrimMessages:
    def test_fits_untouched(self):
        msgs = [_system("f" * 100), {"role": "user", "content": "hi"}]
        assert trim_messages(msgs, 10_000) == (msgs, False)

    def test_document_survives_files_are_cut(self):
        doc = "D" * 3000
        msgs = [
            _system("F" * 6000),
            {"role": "user", "content": "old question"},
            {"role": "assistant", "content": "old answer"},
            {"role": "user", "content": doc},
            {"role": "assistant", "content": "summary"},
            {"role": "user", "content": "more detail please"},
        ]
        # window 8000 → budget 8000 - 2000 = 6000
        out, trimmed = trim_messages(msgs, 8000)
        assert trimmed
        contents = [m["content"] for m in out]
        assert doc in contents  # the document is kept
        assert "old question" not in contents  # the old turn goes first
        assert contents[-1] == "more detail please"
        system = out[0]["content"]
        assert FILES_CUT_NOTE in system
        assert system.startswith("You are helpful.")
        assert system.endswith("tail-rules")  # text after the files block stays
        assert _count(out) <= 6000

    def test_last_resort_drops_document(self):
        doc = "D" * 3000
        msgs = [
            {"role": "system", "content": "S" * 4000},  # no files block to cut
            {"role": "user", "content": doc},
            {"role": "assistant", "content": "summary"},
            {"role": "user", "content": "again"},
        ]
        out, trimmed = trim_messages(msgs, 8000)
        assert trimmed
        assert [m["content"] for m in out][1:] == ["again"]


class _FakeLLM:
    """Answers in pieces; reports length until the script runs out."""

    def __init__(self, parts):
        self.parts = list(parts)
        self.calls = []

    def generate_response_from_messages(self, messages, stream=False, params=None):
        self.calls.append(messages)
        text = self.parts.pop(0)
        reason = "length" if self.parts else "stop"

        def factory(report):
            def gen():
                yield text
                report.finish_reason = reason

            return gen()

        return ReportingStream(factory)


async def _collect(llm, answer, state):
    out = []
    async for piece in facade._stream_continuations(
        llm, [{"role": "user", "content": "summarise"}], answer, None, state
    ):
        out.append(piece)
    return out


async def test_continuations_until_stop():
    llm = _FakeLLM(["Feb…", "Mar…"])
    answer = ["Jan…"]
    state = {"finish_reason": "length", "max_input": 10**9}
    out = await _collect(llm, answer, state)
    assert out == ["Feb…", "Mar…"]
    assert answer == ["Jan…", "Feb…", "Mar…"]
    assert state["finish_reason"] == "stop"
    # Each call sees the answer so far and the continue instruction.
    assert llm.calls[1][-2] == {"role": "assistant", "content": "Jan…Feb…"}
    assert llm.calls[1][-1]["content"] == facade.CONTINUE_PROMPT


async def test_continuations_are_capped():
    llm = _FakeLLM(["x"] * (facade.MAX_CONTINUATIONS + 5))
    state = {"finish_reason": "length", "max_input": 10**9}
    out = await _collect(llm, ["start"], state)
    assert len(out) == facade.MAX_CONTINUATIONS
    assert state["finish_reason"] == "length"  # still cut — UI offers «Continue»


async def test_no_continuation_when_it_does_not_fit():
    llm = _FakeLLM(["never"])
    state = {"finish_reason": "length", "max_input": 1}
    assert await _collect(llm, ["start"], state) == []
    assert llm.calls == []
