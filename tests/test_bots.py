import io

import pytest

import forgeai.bots as B


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "BOTS_DIR", tmp_path / "bots")
    monkeypatch.setattr(B, "DEMOS_DIR", tmp_path / "runs")
    return tmp_path


def _make_bot(base, name, tools=()):
    d = base / name
    (d / "docs").mkdir(parents=True)
    (d / "docs" / "a.txt").write_text("text")
    tool_yaml = "".join(f"\n- name: {t}\n  serves: [x]\n  reason: r" for t in tools) or " []"
    (d / "agent.yaml").write_text(f"name: {name}\ndocuments: docs\nsystem_prompt:\n  scope: s\n"
                                  f"tools:{tool_yaml}\n")
    return d


def test_names_are_cleaned_and_checked(dirs):
    assert B.clean_name("My Leave Bot!") == "my-leave-bot"
    assert B.check_new_name("ok-name") is None
    assert "lowercase" in B.check_new_name("-bad")
    _make_bot(dirs / "bots", "taken")
    assert "already exists" in B.check_new_name("taken")


def test_list_shows_mine_and_demos_and_finds_by_name_or_number(dirs):
    _make_bot(dirs / "bots", "hr-helper")
    _make_bot(dirs / "runs", "port-call", tools=["weather"])
    _make_bot(dirs / "runs", "port-call.prev-20260101")  # old overwritten runs are hidden
    bots = B.list_bots()
    assert [(b.name, b.kind) for b in bots] == [("hr-helper", "mine"), ("port-call", "demo")]
    assert bots[1].tools == ["weather"] and bots[0].documents == ["a.txt"]
    assert B.find("2").name == "port-call" and B.find("HR-helper").name == "hr-helper"
    assert B.find("nope") is None


def test_demos_cannot_be_deleted_but_own_bots_can(dirs):
    _make_bot(dirs / "bots", "mine")
    _make_bot(dirs / "runs", "demo")
    with pytest.raises(ValueError, match="demo"):
        B.delete(B.find("demo"))
    B.delete(B.find("mine"))
    assert not (dirs / "bots" / "mine").exists() and (dirs / "runs" / "demo").exists()


def test_collect_copies_files_and_folders_and_reports_what_it_skips(dirs):
    src = dirs / "src"
    (src / "sub").mkdir(parents=True)
    (src / "policy.pdf").write_bytes(b"%PDF-1.4")
    (src / "sub" / "table.csv").write_text("a,b\n1,2")
    (src / "photo.png").write_bytes(b"x")
    (src / ".hidden.txt").write_text("x")
    single = dirs / "notes.txt"
    single.write_text("hello")
    skipped = []
    added = B.collect([str(src), f"'{single}'", str(dirs / "missing.pdf"), str(single)],
                      dirs / "out", say=skipped.append)
    assert sorted(added) == ["notes-2.txt", "notes.txt", "policy.pdf", "table.csv"]
    assert any("photo.png" in s for s in skipped) and any("missing.pdf" in s for s in skipped)
    assert not (dirs / "out" / ".hidden.txt").exists()


class _Resp(io.BytesIO):
    def __init__(self, data, url, ctype):
        super().__init__(data)
        self._url, self._ctype = url, ctype
        self.headers = self

    def get_content_type(self):
        return self._ctype

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_links_download_files_but_refuse_web_pages_and_huge_files(dirs, monkeypatch):
    pages = {"https://x.org/rules.pdf": (b"%PDF-1.4 data", "application/pdf"),
             "https://x.org/download?id=3": (b"a,b\n1,2", "text/csv"),
             "https://x.org/page": (b"<html>", "text/html"),
             "https://x.org/huge.pdf": (b"0" * 2048, "application/pdf")}
    monkeypatch.setattr(B.urllib.request, "urlopen",
                        lambda req, timeout: _Resp(*pages[req.full_url][:1], req.full_url,
                                                   pages[req.full_url][1]))
    monkeypatch.setattr(B, "MAX_FILE_MB", 1 / 1024)  # 1 KB limit for the test
    skipped = []
    added = B.collect(list(pages), dirs / "out", say=skipped.append)
    assert added == ["rules.pdf", "download.csv"]
    assert any("Web pages are not supported" in s for s in skipped)
    assert any("larger than" in s for s in skipped)
