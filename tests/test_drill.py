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


def test_judge_and_time_log():
    ps = [{"id": "a:1", "best": "2g2f", "label": "A", "ply": 1}, {"id": "b:5", "best": "1g1f", "label": "B", "ply": 5}]
    assert drill.judge(ps[0], "2g2f") and not drill.judge(ps[0], "7g7f")
    log = []
    for pid, ok, sec in [("a:1", True, 12.0), ("a:1", False, 5.04), ("b:5", False, 3), ("gone:1", True, 1)]:
        log = drill.add(log, pid, ok, sec, "2026-12-22")
    s = drill.stats(log)
    assert s["a:1"] == {"tries": 2, "ok": 1, "last": 5.0} and s["b:5"]["ok"] == 0
    h = drill.history(log, ps)
    assert [(x["id"], x["label"], x["sec"]) for x in h] == [("gone:1", "gone", 1.0), ("b:5", "B", 3.0), ("a:1", "A", 5.0),
                                                            ("a:1", "A", 12.0)]  # 新しい順
    assert not hasattr(drill, "ranking")  # 順位は付けない（発案者の指示 2026-12-22）


def test_problem_keeps_my_side():
    ps = drill.problems([game([row(2, "△", "3c3d", "8c8d", 0.3)], side="△")])
    assert ps[0]["side"] == "△"


def test_log_keeps_latest():
    log = []
    for i in range(drill.MAX_LOG + 3):
        log = drill.add(log, f"x:{i}", True, 1, "")
    assert len(log) == drill.MAX_LOG and log[-1]["id"] == f"x:{drill.MAX_LOG + 2}"


def test_problem_pdf_and_flipped_boards():
    import cshogi
    from shogi_analyzer import entry, report
    from shogi_analyzer.service import to_svg
    ps = drill.problems([game([row(1, "▲", "7g7f", "2g2f", 0.3)])]) + drill.problems([game([row(2, "△", "3c3d", "8c8d", 0.3)], side="△")])
    assert report.drill_pdf(ps, "2026-12-22").startswith(b"%PDF")
    b = cshogi.Board()
    normal, flip = to_svg(b, None, 1), to_svg(b, None, 1, flip=True)
    # 反転すると、先手の玉（5九）は上（y=10.5）に後手側の向きで、後手の玉は下に先手側の向きで描く
    assert '<use xlink:href="#black-king" x="100.5" y="170.5" />' in normal
    assert '<use xlink:href="#white-king" x="100.5" y="10.5" />' in flip and '<use xlink:href="#black-king" x="100.5" y="170.5" />' in flip
    assert entry.board_svg(b, sel="7g", flip=True).count('<rect x="140.5" y="50.5"') == 1  # 7七 は反転すると左から7列目・上から3行目
