"""アプリに届いたアイデア・感想を一覧にする（管理者用）。

    BUCKET=<バケット名> python tools/list_ideas.py            # 画面に出す
    BUCKET=<バケット名> python tools/list_ideas.py ideas.csv  # CSV に書き出す（Excel・スプレッドシートで開ける）
BUCKET を付けなければ、手元の data/ を読む。
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shogi_coach import ideas  # noqa: E402

FIELDS = ["at", "version", "kind", "user", "text"]


def cell(value) -> str:
    """表計算ソフトが式として動かさないよう、記号で始まる内容の前に ' を付ける。"""
    s = str(value or "")
    return "'" + s if s.lstrip()[:1] in ("=", "+", "-", "@") else s


if __name__ == "__main__":
    rows = ideas.load_all()
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["日時", "バージョン", "種類", "利用者名（本人が選んだときだけ）", "内容"])
            w.writerows([[cell(r.get(k)) for k in FIELDS] for r in rows])
        print(f"{len(rows)}件を {sys.argv[1]} に書き出しました")
    else:
        for r in rows:
            print(f'- [{r.get("at", "")}] v{r.get("version", "")} {r.get("kind", "")}: {r.get("text", "")}')
        print(f"（{len(rows)}件）")
