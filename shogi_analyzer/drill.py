"""次の一手の復習（発案者の指示 2026-12-22）。

保存した対局から、自分の手で勝率が大きく下がった局面を「まずかった順」に選び、最善手を当てる問題にする。
自分で印を付けた手は優先する。答えた記録（正解か・回答時間）を残し、正解した局面を回答時間の自己ベスト順に並べる。
画面（app.py）に規則を書かず、ここに置く（別の画面からも呼べるように）。
"""
from __future__ import annotations

from . import entry
from .alts import start_sfen

MIN_DROP = 0.10       # これ以上勝率が下がった自分の手を問題にする（疑問手以上）
MARK_BONUS = 0.20     # 自分で印を付けた手は、この分だけ前に出す
MAX_PROBLEMS = 30
MAX_LOG = 500         # 残す回答の数（古いものから消す）


def problems(games: list[dict], limit: int = MAX_PROBLEMS) -> list[dict]:
    """games: [{"game_id", "label", "kifu", "result"}]（result は保存した result.json）。まずかった順の問題を返す。"""
    out = []
    for g in games:
        res, kifu = g.get("result") or {}, g["kifu"]
        rows, me = res.get("rows") or [], res.get("my_side")
        marked = {int(p) for p in _mark_plies(res.get("marks"))}
        for r in rows:
            best, drop = r.get("best_before_usi"), float(r.get("winrate_drop") or 0)
            if r.get("side") != me or not best or best == r.get("move_usi") or drop < MIN_DROP:
                continue
            ply = int(r["ply"])
            sfen = start_sfen(kifu, ply)
            out.append({"id": f'{g["game_id"]}:{ply}', "game_id": g["game_id"], "label": g.get("label") or g["game_id"],
                        "ply": ply, "sfen": sfen, "best": best, "best_jp": _jp(sfen, best),
                        "played_jp": _jp(sfen, r.get("move_usi") or ""), "drop": drop, "marked": ply in marked,
                        "score": drop + (MARK_BONUS if ply in marked else 0)})
    out.sort(key=lambda p: -p["score"])
    return out[:limit]


def _mark_plies(marks) -> list:
    if isinstance(marks, dict):
        return list(marks.keys())
    return [m.get("ply") if isinstance(m, dict) else m for m in (marks or []) if (m.get("ply") if isinstance(m, dict) else m)]


def _jp(sfen: str, usi: str) -> str:
    try:
        return entry.replay([usi], sfen)[1][0]
    except Exception:
        return usi


def judge(problem: dict, usi: str) -> bool:
    """答えた手が最善手と同じなら正解。"""
    return usi == problem["best"]


def add(log: list[dict], pid: str, ok: bool, sec: float, at: str) -> list[dict]:
    """回答を1件足した記録を返す（古いものから MAX_LOG 件まで）。"""
    return (list(log) + [{"id": pid, "ok": bool(ok), "sec": round(float(sec), 1), "at": at}])[-MAX_LOG:]


def stats(log: list[dict]) -> dict[str, dict]:
    """局面ごとの（回答数, 正解数, 自己ベストの秒数。正解が無ければ None）。"""
    out: dict[str, dict] = {}
    for a in log:
        s = out.setdefault(a["id"], {"tries": 0, "ok": 0, "best": None})
        s["tries"] += 1
        if a["ok"]:
            s["ok"] += 1
            s["best"] = a["sec"] if s["best"] is None else min(s["best"], a["sec"])
    return out


def ranking(log: list[dict], probs: list[dict]) -> list[dict]:
    """正解した局面を、回答時間の自己ベストが速い順に並べる（1位から）。いまの問題に無い局面は出さない。"""
    st_, by = stats(log), {p["id"]: p for p in probs}
    rows = [{**by[k], **v} for k, v in st_.items() if k in by and v["best"] is not None]
    rows.sort(key=lambda r: (r["best"], -r["ok"]))
    return [{**r, "rank": i} for i, r in enumerate(rows, start=1)]
