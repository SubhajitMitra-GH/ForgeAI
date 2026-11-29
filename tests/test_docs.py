from pathlib import Path

from pypdf import PdfWriter

from forgeai.docs import conflict_rule, find_document_date, load_folder
from forgeai.schemas import DocInfo

DEMO = Path(__file__).resolve().parents[1] / "demos"


def test_loads_csv_text_and_skips_the_rest(tmp_path):
    (tmp_path / "ports.csv").write_text("name,depth\nAlpha,12\nBeta,9\n")
    (tmp_path / "notes.md").write_text("Food waste rules apply 12 nautical miles from land.")
    (tmp_path / "image.png").write_bytes(b"\x89PNG")
    (tmp_path / "empty.csv").write_text("name,depth\n")
    (tmp_path / ".DS_Store").write_bytes(b"x")
    w = PdfWriter(); w.add_blank_page(100, 100)
    with open(tmp_path / "scanned.pdf", "wb") as f:
        w.write(f)

    c = load_folder(tmp_path)
    names = {d.name for d in c.documents}
    skipped = {s.name: s.reason for s in c.skipped}
    assert names == {"ports.csv", "notes.md"}
    assert "unsupported" in skipped["image.png"]
    assert "no data rows" in skipped["empty.csv"]
    assert "scanned" in skipped["scanned.pdf"]
    assert ".DS_Store" not in skipped  # hidden files ignored quietly
    csv_doc = c.get("ports.csv")
    assert csv_doc.info.rows == 2 and csv_doc.info.columns == ["name", "depth"]
    assert "Columns: name, depth" in csv_doc.pages[0]


def test_semicolon_csv_is_detected(tmp_path):
    (tmp_path / "t.csv").write_text("a;b\n1;2\n3;4\n")
    d = load_folder(tmp_path).get("t.csv")
    assert d.header == ["a", "b"] and d.rows[1] == ["3", "4"]


def test_corrupt_pdf_is_skipped_not_crashing(tmp_path):
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.4 garbage")
    c = load_folder(tmp_path)
    assert not c.documents
    assert any(w in c.skipped[0].reason for w in ("could not read", "scanned"))


def test_real_demo_pdf_has_pages_and_date():
    c = load_folder(DEMO / "marpol-garbage" / "docs")
    d = c.get("MEPC.295(71)_2017_Annex_V_guidelines.pdf")
    assert d.info.pages == 32 and d.info.words > 10000
    assert d.info.date == "2017-07-07"


def test_date_most_repeated_wins_over_cited_dates():
    text = "Adopted on 15 July 2011. Adopted on 15 July 2011. Enters into force 1 January 2013."
    assert find_document_date(text) == ("2011-07-15", "15 July 2011")
    assert find_document_date("Published July 7, 2017")[0] == "2017-07-07"
    assert find_document_date("Version 2020-03-01")[0] == "2020-03-01"
    assert find_document_date("no dates here") == (None, None)


def test_conflict_rule_orders_newest_first_and_handles_undated():
    docs = [DocInfo(name="old.pdf", kind="pdf", date="2011-07-15"),
            DocInfo(name="new.pdf", kind="pdf", date="2017-07-07"),
            DocInfo(name="table.csv", kind="csv")]
    rule = conflict_rule(docs)
    assert rule.index("new.pdf") < rule.index("old.pdf")
    assert "table.csv" in rule and "disagree" in rule
    assert "say that they disagree" in conflict_rule([DocInfo(name="x", kind="text")])
