"""思考時間（将棋エンジンが1手に使う時間）の選択肢と表示。画面は app.pick_ms と app.ms_dialog。"""
from __future__ import annotations

DEFAULT_MS = 400
MIN_MS, MAX_MS = 100, 3000
# （ミリ秒, 呼び名）。400 と 0 は以前からの値。200 と 1000 は仮の値（発案者の確認待ち）
CHOICES = [(200, "はやい"), (400, "ふつう"), (1000, "じっくり"), (0, "解析しない")]
CUSTOM = -1  # 「自分で決める」


def clean(ms) -> int:
    """0（解析しない）か、100〜3000 にそろえる。"""
    ms = int(ms or 0)
    return 0 if ms <= 0 else min(max(ms, MIN_MS), MAX_MS)


def name(ms: int) -> str:
    return next((n for v, n in CHOICES if v == ms), "自分で決めた時間")


def label(ms: int) -> str:
    return "解析しない" if ms == 0 else f"{name(ms)}（1手 {ms / 1000:g}秒）"


def caption(ms: int) -> str:
    """選択肢の下に出す説明。時間は、思考時間に手数を掛けただけの目安。"""
    if ms == CUSTOM:
        return f"{MIN_MS / 1000:g}〜{MAX_MS / 1000:g}秒"
    return "印とコメントだけを残す" if ms == 0 else f"1手 {ms / 1000:g}秒。100手で{ms / 10:.0f}秒ほど"
