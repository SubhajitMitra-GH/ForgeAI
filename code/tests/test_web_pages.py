"""The web UI renders without a model (Ollama check replaced), using the real demo runs."""

from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")

import forgeai.bots as B  # noqa: E402
from forgeai.llm import LLM  # noqa: E402
from forgeai.schemas import Requirements  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "forgeai" / "web.py")


def _demo(base: Path, name: str, report: bool) -> None:
    d = base / name
    (d / "docs").mkdir(parents=True)
    (d / "docs" / "a.txt").write_text("text")
    (d / "agent.yaml").write_text(f"name: {name}\ndocuments: docs\nsystem_prompt:\n  scope: s\n"
                                  "tools: []\n")
    req = Requirements(brief="b", scope="s", audience="a", tone="t", must_answer_topics=["x"],
                       must_refuse_topics=["y"], groundability=[], conflict_rule="c",
                       clarifications=[], documents=[], mode="auto")
    (d / "requirements.json").write_text(req.model_dump_json())
    if report:
        (d / "report.md").write_text("# Report")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(LLM, "check_ready", lambda self: None)
    # own fake demos: never touch the owner's bots, and do not depend on a run in progress
    monkeypatch.setattr(B, "BOTS_DIR", tmp_path / "bots")
    monkeypatch.setattr(B, "DEMOS_DIR", tmp_path / "runs")
    _demo(tmp_path / "runs", "marpol-garbage", report=True)
    _demo(tmp_path / "runs", "port-call", report=False)
    return st_testing.AppTest.from_file(APP, default_timeout=30)


def test_bots_page_lists_the_demos_and_shows_their_details(app):
    app.run()
    assert not app.exception
    assert app.radio[0].options == ["marpol-garbage  ·  demo", "port-call  ·  demo"]
    text = " ".join(m.value for m in app.markdown)
    assert "Covers:" in text and "Answers about:" in text
    assert "Report" in [t.label for t in app.tabs]  # the MARPOL demo has a report


def test_switching_bots_works_more_than_once(app):
    # bug seen in the browser: the second switch was lost (the widget was rebuilt each run)
    app.run()
    for name in ("port-call", "marpol-garbage", "port-call"):
        app.radio[0].set_value(name).run()
        assert not app.exception
        assert any(s.value == name for s in app.subheader)
