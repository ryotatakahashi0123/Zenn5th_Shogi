"""対局のまとめ（答え合わせの最初に出す数字）。全手解析の行を数えるだけで、エンジンもLLMも呼ばない。"""
from __future__ import annotations

from .kifu_analysis import mate_note
from .learn import PHASES, phase


def summarize(rows: list[dict], my_side: str) -> dict:
    """自分の手についての数。割合の分母は、自分が指した手の数。

    best_rate: エンジンの最善手と同じだった割合。avg_loss: 1手あたりの勝率の下落の平均（最善手と同じ手は0とする）。
    worst: 勝率の下落がいちばん大きい、判定の付いた手（無ければ None）。mates: 詰みを逃した手・詰みが生じた手。
    """
    mine = [r for r in rows if r["side"] == my_side]
    loss = lambda r: 0.0 if r["move_usi"] == r["best_before_usi"] else r["winrate_drop"]
    mean = lambda rs: sum(map(loss, rs)) / len(rs) if rs else None
    bad = [r for r in mine if r["label"]]
    return {
        "moves": len(mine),
        "best": sum(r["move_usi"] == r["best_before_usi"] for r in mine),
        "best_rate": sum(r["move_usi"] == r["best_before_usi"] for r in mine) / len(mine) if mine else None,
        "avg_loss": mean(mine),
        "loss_by_phase": {p: mean([r for r in mine if phase(r["ply"], len(rows)) == p]) for p in PHASES},
        "bad": len(bad),
        "worst": max(bad, key=loss) if bad else None,
        "mates": [{"ply": r["ply"], "note": mate_note(r)} for r in mine if mate_note(r)],
        "rechecked": sum(bool(r.get("rechecked")) for r in rows),
    }
