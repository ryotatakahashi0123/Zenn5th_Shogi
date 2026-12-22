"""次の一手の復習（shogi_analyzer/drill.py）。"""
from shogi_analyzer import drill
from shogi_analyzer.kifu_analysis import load_kifu

KIF = "\n".join(["手合割：平手", "手数----指手---------消費時間--", "   1 ７六歩(77)", "   2 ３四歩(33)", "   3 ２六歩(27)", "   4 投了"])


def game(rows, marks=(), side="▲"):
    return {"game_id": "abc", "label": "テスト", "kifu": load_kifu(KIF.encode("utf-8"), "a.kif"),
            "result": {"my_side": side, "rows": rows, "marks": list(marks)}}


def row(ply, side, move, best, drop):
    return {"ply": ply, "side": side, "move_usi": move, "best_before_usi": best, "winrate_drop": drop}


def test_picks_my_bad_moves_worst_first_and_marked_first():
    rows = [row(1, "▲", "7g7f", "2g2f", 0.12), row(2, "△", "3c3d", "8c8d", 0.5), row(3, "▲", "2g2f", "6g6f", 0.30)]
    ps = drill.problems([game(rows)])
    assert [p["ply"] for p in ps] == [3, 1]  # 相手の手は出さない。まずかった順
    assert ps[1]["best_jp"].endswith("２六歩") and ps[1]["played_jp"].endswith("７六歩")
    ps = drill.problems([game(rows, marks=[{"ply": 1, "kind": "bad"}])])
    assert [p["ply"] for p in ps] == [1, 3] and ps[0]["marked"]  # 印を付けた手は前に出す


def test_skips_small_drops_and_best_moves():
    rows = [row(1, "▲", "7g7f", "2g2f", drill.MIN_DROP - 0.01), row(3, "▲", "2g2f", "2g2f", 0.4), row(1, "▲", "7g7f", None, 0.4)]
    assert drill.problems([game(rows)]) == []
    assert len(drill.problems([game([row(1, "▲", "7g7f", "2g2f", drill.MIN_DROP)])])) == 1


def test_judge_log_and_ranking_by_best_time():
    ps = [{"id": "a:1", "best": "2g2f"}, {"id": "a:3", "best": "6g6f"}, {"id": "b:5", "best": "1g1f"}]
    assert drill.judge(ps[0], "2g2f") and not drill.judge(ps[0], "7g7f")
    log = []
    for pid, ok, sec in [("a:1", True, 12.0), ("a:1", True, 5.04), ("a:3", True, 8), ("b:5", False, 3), ("gone:1", True, 1)]:
        log = drill.add(log, pid, ok, sec, "2026-12-22")
    s = drill.stats(log)
    assert s["a:1"] == {"tries": 2, "ok": 2, "best": 5.0} and s["b:5"]["best"] is None
    rank = drill.ranking(log, ps)
    assert [(r["rank"], r["id"], r["best"]) for r in rank] == [(1, "a:1", 5.0), (2, "a:3", 8.0)]  # 不正解だけ・消えた局面は出さない


def test_log_keeps_latest():
    log = []
    for i in range(drill.MAX_LOG + 3):
        log = drill.add(log, f"x:{i}", True, 1, "")
    assert len(log) == drill.MAX_LOG and log[-1]["id"] == f"x:{drill.MAX_LOG + 2}"
