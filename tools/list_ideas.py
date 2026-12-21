"""アプリに届いたアイデア・感想を一覧にする（管理者用）。

    BUCKET=<バケット名> python tools/list_ideas.py            # 画面に出す
    BUCKET=<バケット名> python tools/list_ideas.py ideas.csv  # CSV に書き出す（Excel・スプレッドシートで開ける）
BUCKET を付けなければ、手元の data/ を読む。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shogi_coach import ideas  # noqa: E402


if __name__ == "__main__":
    rows = ideas.load_all()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_bytes(ideas.to_csv(rows))
        print(f"{len(rows)}件を {sys.argv[1]} に書き出しました")
    else:
        for r in rows:
            print(f'- [{r.get("at", "")}] v{r.get("version", "")} {r.get("kind", "")}: {r.get("text", "")}')
        print(f"（{len(rows)}件）")
