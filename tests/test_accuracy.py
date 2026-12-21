"""解析の精度に関わる規則（読みの選び方・確かめ直し・詰み・対局のまとめ・窓口の分け方）。エンジンは不要。"""
import cshogi
import pytest

from shogi_analyzer import kifu_analysis as ka
from shogi_analyzer import overview
from shogi_analyzer.usi_engine import MATE_CP, UsiEngine, pick_infos
from shogi_coach import engine_client


def info(cp, pv, k=1, depth=10, bound=""):
    return f"info depth {depth} multipv {k} score cp {cp}{' ' + bound if bound else ''} nodes 1 pv {pv}"


def kifu(*usi, sfen=None):
    b = cshogi.Board(sfen) if sfen else cshogi.Board()
    k = ka.Kifu(["", ""], b.sfen(), [])
    for u in usi:
        k.moves.append(b.move_from_usi(u))
        b.push_usi(u)
    return k


def pos(best, cp=0, mate=None, second=None):
    c = [{"cp": None if mate is not None else cp, "mate": mate, "pv": [best]}]
    return {"best": best, "depth": 1, "cands": c + ([{"cp": second, "mate": None, "pv": ["9g9f"]}] if second is not None else [])}


# ---- エンジンの出力の読み方
def test_bound_scores_are_not_used_as_evaluation():
    d = pick_infos([info(50, "7g7f 3c3d"), info(900, "7g7f", depth=11, bound="lowerbound"), "bestmove 7g7f"], "7g7f")
    assert d[1]["cp"] == 50 and d[1]["pv"] == ["7g7f", "3c3d"]


def test_bound_is_used_only_when_best_move_changed_or_nothing_else():
    d = pick_infos([info(50, "7g7f"), info(40, "2g2f", 2), info(80, "2g2f", depth=11, bound="lowerbound")], "2g2f")
    assert d[1]["pv"] == ["2g2f"] and d[1]["cp"] == 80
    assert d[2]["pv"] == ["7g7f"]  # 1番目だった手が2番目になる（同じ手が2つ並ばない）
    assert pick_infos([info(30, "7g7f", bound="upperbound")], "7g7f")[1]["cp"] == 30


def test_thinking_time_is_sent_as_movetime():
    e, sent = UsiEngine.__new__(UsiEngine), []
    e.timeout, e._multipv, e._send = 1, 1, sent.append
    e._lock = __import__("threading").Lock()
    e.proc = type("P", (), {"poll": lambda self: None})()
    e._read_until = lambda *a, **k: [info(1, "7g7f"), "bestmove 7g7f"]
    assert e.analyze("startpos", [], 1000).bestmove == "7g7f"
    assert "go movetime 1000" in sent and not any("byoyomi" in s for s in sent)


# ---- 判定
def cp_for(p):  # 勝率 → 評価値
    import math
    return round(-600 * math.log(1 / p - 1))


@pytest.mark.parametrize("after, label", [(0.29, "悪手"), (0.31, "疑問手"), (0.39, "疑問手"), (0.41, "緩手"), (0.44, "緩手"), (0.46, "")])
def test_label_boundaries(after, label):
    r = ka.build_rows(kifu("9g9f"), {0: pos("7g7f", 0), 1: pos("3c3d", -cp_for(after))})[0]
    assert r.label == label


def test_recheck_replaces_shallow_values_and_stops():
    k, calls = kifu("9g9f", "3c3d", "2g2f"), []

    def read(plies, ms):
        calls.append((list(plies), ms))
        if ms == 100:  # 短い読み: 1手目が悪手に見える
            return {n: v for n, v in {0: pos("7g7f", 300), 1: pos("3c3d", 0), 2: pos("2g2f", 0, second=0), 3: pos("8c8d", 0)}.items() if n in plies}
        return {n: pos("7g7f" if n == 0 else "3c3d", 0) for n in plies}  # 長い読み: 差は無い
    rows = ka.analyze_with(k, 100, read)
    assert calls == [([0, 1, 2, 3], 100), ([0, 1], 100 * ka.RECHECK_TIMES)]
    assert rows[0].label == "" and rows[0].rechecked and not rows[2].rechecked
    calls.clear()
    assert ka.analyze_with(k, 100, read, recheck=False)[0].label and len(calls) == 1


def test_recheck_rounds_are_limited():
    n_calls = []

    def read(plies, ms):  # 読むたびに、違う手が悪く見える
        n_calls.append(ms)
        return {n: pos("1a1a", 400 * (n % 2 * 2 - 1) * (1 if len(n_calls) % 2 else -1)) for n in plies}
    ka.analyze_with(kifu("7g7f", "3c3d", "2g2f", "8c8d"), 100, read)
    assert len(n_calls) <= 1 + ka.RECHECK_ROUNDS


# ---- 詰み
MATE_SFEN = "4k4/9/4P4/9/9/9/9/9/4K4 b G 1"  # ▲５二金で詰み


def test_checkmate_ends_and_missed_mate_is_noted():
    k = kifu("G*5b", sfen=MATE_SFEN)
    assert ka.end_eval(k) == (1, MATE_CP)
    r = ka.build_rows(k, {0: pos("G*5b", mate=1)})[0]
    assert r.winrate_sente == 1.0 and r.label == "" and ka.mate_note(vars(r)) == ""
    k = kifu("G*1a", sfen=MATE_SFEN)
    r = ka.build_rows(k, {0: pos("G*5b", mate=1), 1: pos("5a4a", 5000)})[0]
    assert "1手の詰みがあった" in ka.mate_note(vars(r))
    # 勝率がほとんど変わらなくても（詰みを逃しても勝勢のまま）、詰みを逃したことは分かる
    r = ka.build_rows(k, {0: pos("G*5b", mate=1), 1: pos("5a4a", -5000)})[0]
    assert r.label == "" and ka.mate_note(vars(r))


def test_walking_into_mate_is_noted():
    r = vars(ka.build_rows(kifu("9g9f"), {0: pos("7g7f", 0), 1: pos("3c3d", mate=7)})[0])
    assert r["mate_after"] == -7 and "自分の玉に7手の詰み" in ka.mate_note(r)
    assert ka.mate_note({"side": "▲", "winrate_sente": 0.5}) == ""  # 以前に保存した行


def test_repetition_is_a_draw():
    loop = ["2h3h", "8b7b", "3h2h", "7b8b"]
    k = kifu(*loop * 3)
    assert ka.end_eval(k) == (12, 0) and ka.end_eval(kifu(*loop * 2)) is None


# ---- 対局のまとめ
def row(ply, drop=0.0, best=False, label="", **kw):
    return {"ply": ply, "side": "▲" if ply % 2 else "△", "move_usi": "a", "best_before_usi": "a" if best else "b", "winrate_drop": drop,
            "label": label, "winrate_sente": 0.5, **kw}


def test_overview_counts_only_my_moves():
    o = overview.summarize([row(1, 0.04, best=True), row(2, 0.5, label="悪手"), row(3, 0.3, label="悪手"), row(4), row(5), row(6)], "▲")
    assert (o["moves"], o["best"], o["bad"], o["worst"]["ply"]) == (3, 1, 1, 3)
    assert o["avg_loss"] == pytest.approx(0.1)  # 最善手と同じ手の 0.04 は、読みのゆれなので数えない
    assert overview.summarize([], "▲")["best_rate"] is None


# ---- 窓口
def test_batches_cover_all_positions_once():
    b = engine_client.batches(list(range(101)), 400)
    assert sorted(n for x in b for n in x) == list(range(101)) and max(map(len, b)) == 20
    assert all(x == list(range(x[0], x[-1] + 1)) for x in b)
    assert max(map(len, engine_client.batches(list(range(401)), 100))) <= 64  # エンジンAPIの上限
    assert max(map(len, engine_client.batches(list(range(401)), 12000))) == 4


def test_http_client_joins_batches_and_retries(monkeypatch):
    import httpx
    monkeypatch.setattr(engine_client.time, "sleep", lambda s: None)
    seen, fails = [], [503, 429]

    def handler(req):
        body = __import__("json").loads(req.content)
        if fails:
            return httpx.Response(fails.pop(), text="busy")
        seen.append(body["plies"])
        return httpx.Response(200, json={"positions": {n: pos("7g7f", 0) for n in body["plies"]}})
    c = engine_client.HttpEngineClient("http://engine")
    c.http = httpx.Client(base_url="http://engine", transport=httpx.MockTransport(handler))
    got = []
    k = kifu(*["2h3h", "8b7b", "3h2h", "7b8b"] * 2)
    rows = c.analyze_game(k, 2000, progress=lambda *a: got.append(a))["rows"]
    assert len(rows) == 8 and sorted(n for x in seen for n in x) == list(range(9)) and got[-1] == (9, 9, False)
    c.http = httpx.Client(base_url="http://engine", transport=httpx.MockTransport(lambda r: httpx.Response(503, text="x")))
    with pytest.raises(engine_client.EngineError):
        c.analyze_game(k, 2000)
