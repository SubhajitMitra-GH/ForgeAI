"""Unit tests for the model wrapper's helpers (no model needed)."""

from typing import Literal

from pydantic import BaseModel

from forgeai.llm import _extract_json, _parse, _template, _with_template


class Inner(BaseModel):
    doc: str


class Sample(BaseModel):
    ok: bool
    tags: list[str]
    kind: Literal["a", "b"]
    note: str | None = None
    src: Inner


def test_extract_json_strips_code_fences_and_chatter():
    raw = 'Sure! Here it is:\n```json\n{"ok": true}\n```\nHope that helps.'
    assert _extract_json(raw) == '{"ok": true}'


def test_extract_json_returns_text_unchanged_when_no_object():
    assert _extract_json("no json here") == "no json here"


def test_parse_accepts_raw_line_breaks_inside_strings():
    raw = '{"ok": true, "tags": ["line one\nline two"], "kind": "a", "src": {"doc": "d"}}'
    assert _parse(raw, Sample).tags == ["line one\nline two"]


def test_parse_null_optional_field_uses_default():
    raw = '{"ok": true, "tags": [], "kind": "a", "note": null, "src": {"doc": "d"}}'
    assert _parse(raw, Sample).note is None
    from forgeai.schemas import AgentStep
    step = _parse('{"action": "answer", "tool_name": null, "tool_input": null, "answer": "x"}',
                  AgentStep)
    assert step.tool_name == "" and step.answer == "x"


def test_parse_broken_json_raises_validation_error():
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        _parse('{"ok": tru', Sample)


def test_template_shows_fill_in_values_not_a_schema():
    t = _template(Sample)
    assert '"ok": <true or false>' in t
    assert '"tags": ["<text>", ...]' in t
    assert '<one of: "a" | "b">' in t
    assert '"doc": "<text>"' in t  # nested model is expanded
    assert "properties" not in t  # the thing small models used to echo back


def test_template_goes_on_first_user_message_only():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"},
            {"role": "assistant", "content": "bad"}, {"role": "user", "content": "retry"}]
    out = _with_template(msgs, Sample)
    assert "template" in out[1]["content"]
    assert out[3]["content"] == "retry"
    assert msgs[1]["content"] == "q"  # original list not modified
