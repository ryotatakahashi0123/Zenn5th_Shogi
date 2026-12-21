"""アプリ内のアイデア・感想の受付。"""
import pytest

from shogi_coach import ideas, storage


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "BUCKET", "")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    ideas._sent.clear()


def test_send_without_and_with_name():
    path = ideas.send("ryota", ideas.KINDS[0], "  もっと大きく ", version="1.1.0", now=1_800_000_000)
    assert path.startswith("ideas/")  # games/ の外に置く（30日で消えない）
    ideas.send("ryota", ideas.KINDS[3], "楽しい", with_name=True, now=1_800_000_100)
    a, b = ideas.load_all()
    assert (a["text"], a["user"], a["version"]) == ("もっと大きく", "", "1.1.0")
    assert b["user"] == "ryota"


@pytest.mark.parametrize("kind, text", [("無い種類", "x"), (ideas.KINDS[0], "  "), (ideas.KINDS[0], "あ" * 1001)])
def test_reject(kind, text):
    with pytest.raises(ValueError):
        ideas.send("ryota", kind, text)
    assert ideas.load_all() == []


def test_daily_limit_and_failed_save_is_not_counted(monkeypatch):
    for i in range(ideas.MAX_PER_DAY):
        ideas.send("ryota", ideas.KINDS[0], "x", now=1000 + i)
    with pytest.raises(ValueError):
        ideas.send("ryota", ideas.KINDS[0], "x", now=2000)
    ideas.send("other", ideas.KINDS[0], "x", now=2000)
    ideas.send("ryota", ideas.KINDS[0], "x", now=1000 + 24 * 3600 + 100)

    def boom(*a):
        raise OSError("保存できない")
    monkeypatch.setattr(storage, "put", boom)
    with pytest.raises(OSError):
        ideas.send("new", ideas.KINDS[0], "x", now=5000)
    assert ideas._sent["new"] == []


def test_csv_cell_does_not_become_formula():
    assert ideas.cell("=1+1") == "'=1+1" and ideas.cell("ふつう") == "ふつう"


FULL = {"exp": "ルールを知らない", "overall": 5, "clear": 3, "again": "ぜひ使いたい"}


def test_survey_is_saved_with_columns():
    ideas.send_survey("ryota", {**FULL, "good": ["画面が見やすかった"], "good_other": "=音声", "hard": " "}, version="2.4.0")
    r = ideas.load_all()[0]
    assert r["kind"] == ideas.SURVEY and r["user"] == "" and "hard" not in r["answers"]
    assert "画面が見やすかった、その他（=音声）" in r["text"] and "5 / 5" in r["text"]
    import csv
    import io
    head, row = csv.reader(io.StringIO(ideas.to_csv([r]).decode("utf-8-sig")))
    assert dict(zip(head, row))["ふりかえり将棋の総合的な満足度を教えてください"] == "5"


@pytest.mark.parametrize("bad", [{"exp": None}, {"overall": 6}, {"clear": None}, {"again": "無い答え"}, {"wish": "あ" * 1001}])
def test_survey_bad_answers(bad):
    with pytest.raises(ValueError):
        ideas.send_survey("ryota", {**FULL, **bad})
    assert ideas.load_all() == []
