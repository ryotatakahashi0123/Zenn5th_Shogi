"""画面が開くことの確認（Streamlit の AppTest）。エンジンも Gemini も呼ばない。"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from shogi_analyzer import version
from shogi_coach import ideas, storage

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "BUCKET", "")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    ideas._sent.clear()
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.session_state["user"] = "tester"
    return at


def click(at, label):
    next(b for b in at.button if b.label == label).click()
    return at.run()


def test_login_page_shows_version():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert any(version.label() in c.value for c in at.caption)


def test_home_idea_and_back(app):
    at = app.run()
    assert not at.exception
    click(at, "感想を送る")
    click(at, "送る")  # 空のままでは送れない
    assert at.error and not ideas.load_all()
    at.text_area[1].input("ボタンを大きくしてほしい")
    for r, v in zip([r for r in at.radio if (r.key or "").startswith("idea_")], ("ルールを知らない", 5, 4, "ぜひ使いたい")):
        r.set_value(v)
    click(at, "送る")
    assert not at.exception and not at.error
    a = ideas.load_all()[0]["answers"]
    assert a == {"exp": "ルールを知らない", "overall": 5, "clear": 4, "wish": "ボタンを大きくしてほしい", "again": "ぜひ使いたい"}
    assert at.text_area[1].value == ""
    click(at, "戻る")
    assert at.session_state["mode"] == "home"


KIF = (ROOT / "sample.kif").read_bytes()


def key(at, k):
    next(b for b in at.button if b.key == k).click()
    return at.run()


class FakeEngine:
    """解析の代わりに、判定の無い行を返す。呼ばれたときの思考時間を覚える。"""
    def __init__(self):
        self.ms = []

    def analyze_game(self, kifu, ms, **kw):
        import cshogi
        from shogi_analyzer.service import move_list
        self.ms.append(ms)
        return {"rows": [{**m, "move_usi": cshogi.move_to_usi(kifu.moves[m["ply"] - 1]), "best_before_usi": "7g7f", "label": "",
                          "best_before_jp": "７六歩", "winrate_drop": 0.0, "winrate_sente": 0.5, "good": False, "good_gap": 0.0,
                          "best_pv": [], "pv": []} for m in move_list(kifu)]}


def test_thinking_time_from_sidebar_asks_before_change(app):
    at = app.run()
    key(at, "ms_open")
    at.radio(key="pick_edit").set_value(1000).run()
    key(at, "ms_next")
    assert at.session_state["ms"] == 400  # 確かめるまでは変わらない
    assert any("に変えますか" in m.value for m in at.markdown)
    key(at, "ms_no")
    assert at.session_state["ms"] == 400 and not at.session_state["ms_edit"]
    key(at, "ms_open")
    at.radio(key="pick_edit").set_value(1000).run()
    key(at, "ms_next")
    key(at, "ms_ok")
    assert at.session_state["ms"] == 1000 and at.session_state["ms_change"] is None
    assert not at.exception


def test_same_game_with_other_thinking_time_asks(app, monkeypatch):
    from shogi_coach import engine_client
    fake = FakeEngine()
    monkeypatch.setattr(engine_client, "get_client", lambda: fake)
    at = app.run()
    key(at, "big_start")
    at.session_state["no_save_ok"] = True
    at.text_area(key="kifu_text").input(KIF.decode("cp932"))
    at.radio(key="side_input").set_value("先手")
    at.radio(key="pick_start").set_value(200)
    key(at, "big_begin")
    assert not at.exception
    assert at.session_state["mode"] == "study" and at.session_state["ms"] == 200  # はじめての棋譜は、確認なしで使う
    click(at, "棋譜入力")
    at.radio(key="side_input").set_value("先手")
    at.radio(key="pick_start").set_value(1000)
    key(at, "big_begin")
    assert at.session_state["ms"] == 200 and at.session_state["ms_change"] == 1000
    key(at, "ms_ok")
    assert at.session_state["ms"] == 1000 and not at.exception
    assert set(fake.ms) == {200, 1000}


def test_talk_mode_is_remembered(app):
    at = app.run()
    key(at, "big_start")
    at.radio(key="pick_talk_start").set_value("praise").run()
    assert at.session_state["talk_mode"] == "praise" and storage.load_prefs("tester")["talk_mode"] == "praise"
    again = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    again.session_state["user"] = "tester"
    again.run()
    key(again, "big_start")
    assert again.radio(key="pick_talk_start").value == "praise"
    assert not again.exception


def test_old_analysis_can_be_redone_with_marks_kept(app, monkeypatch):
    """1.x の版で保存した対局を開くと、やり直すボタンが出る。押すと解析し直し、印は残る。"""
    import time
    from shogi_analyzer.kifu_analysis import ENGINE_REV
    from shogi_coach import engine_client
    fake = FakeEngine()
    monkeypatch.setattr(engine_client, "get_client", lambda: fake)
    from shogi_analyzer.kifu_analysis import load_kifu
    rows = fake.analyze_game(load_kifu(KIF, "a.kif"), 400)["rows"]
    fake.ms.clear()
    storage.save_kifu("tester", "20261220-0123456789ab", "a.kif", KIF)
    storage.save_json("tester", "20261220-0123456789ab", "summary", {"games": 1, "label": "a.kif", "pending": True})
    old = {"label": "a.kif", "ms": 400, "my_side": "▲", "rows": rows, "marks": [{"ply": 15, "kind": "bad", "tags": [], "note": ""}],
           "chat": [], "actions": [], "revealed": True}
    storage.save_json("tester", "20261220-0123456789ab", "result", old)
    at = app.run()
    next(b for b in at.button if b.label in ("開く", "続ける")).click()
    at.run()
    assert not at.exception
    key(at, "reanalyze")
    for _ in range(20):
        if at.session_state["key"]:  # 新しい解析を受け取った
            break
        time.sleep(0.2)
        at.run()
    assert not at.exception and fake.ms and 15 in at.session_state["marks"]
    assert not any(b.key == "reanalyze" for b in at.button)
    assert storage.load_game("tester", "20261220-0123456789ab")["result"]["engine_rev"] == ENGINE_REV


def test_drill_page_shows_worst_position_list_and_log(app):
    import cshogi
    from shogi_analyzer.kifu_analysis import load_kifu
    from shogi_analyzer.service import move_list
    kifu = load_kifu(KIF, "a.kif")
    rows = [{**m, "move_usi": cshogi.move_to_usi(kifu.moves[m["ply"] - 1]), "winrate_drop": 0.0, "best_before_usi": None}
            for m in move_list(kifu)]
    rows[2].update(winrate_drop=0.35, best_before_usi="1g1f" if rows[2]["move_usi"] != "1g1f" else "9g9f")
    gid = "20261222-0123456789ab"
    storage.save_kifu("tester", gid, "a.kif", KIF)
    storage.save_json("tester", gid, "summary", {"games": 1, "label": "a.kif"})
    storage.save_json("tester", gid, "result", {"label": "a.kif", "my_side": rows[2]["side"], "rows": rows, "marks": []})
    storage.save_drill("tester", {"log": [{"id": f"{gid}:3", "ok": True, "sec": 4.2, "at": ""}]})
    at = key(app.run(), "drill_home")
    assert not at.exception
    text = " ".join(c.value for c in at.caption)
    assert "1 / 1問" in text and "3手目" in text and "前回 4.2秒" in text
    assert [t.label for t in at.tabs] == ["問題", "一覧", "記録"]
    assert any(b.key == "drill_flip" for b in at.button)
    assert at.dataframe[0].value["秒"].tolist() == [4.2] and at.dataframe[0].value["結果"].tolist() == ["正解"]
