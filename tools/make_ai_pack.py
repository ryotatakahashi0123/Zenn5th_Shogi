"""AI（ChatGPT・Gemini・Claude）に渡す資料を、作業の種類ごとに1つのテキストにまとめる。

    python tools/make_ai_pack.py              # 種類の一覧
    python tools/make_ai_pack.py marks        # ai_pack/marks.txt を作る

無料の範囲ではファイルを何度も渡せないので、守る決まり（AGENTS.md）と、その作業に関係するコードだけを1つにする。
app.py は長いので、「# ---- 」で始まる見出しごとに切り分け、必要な部分だけを入れる。追加の部品は要らない。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "ai_pack"

# 種類: (説明, app.py の見出しの番号, ほかのファイル)。app.py の見出しは app_sections の順（0 = 冒頭の共通部分）
PACKS = {
    "mascot": ("キャラクター・感想戦・花丸・見た目", [0], ["shogi_analyzer/mascot.py", "shogi_analyzer/cast.py", "shogi_analyzer/style.py",
               "assets/talk/index.html", ".streamlit/config.toml", "tests/test_cast.py", "assets/mascot/README.md", "tests/test_mascot.py"]),
    "ideas": ("アイデア・感想の受付", [0, 3], ["shogi_coach/ideas.py", "shogi_coach/storage.py", "tools/list_ideas.py", "tests/test_ideas.py"]),
    "login": ("ログイン・利用者登録", [0, 1], ["shogi_coach/auth.py", "tests/test_learn_auth.py"]),
    "input": ("棋譜の入力・最初の画面・保存した対局", [0, 2, 3], ["shogi_analyzer/entry.py", "shogi_analyzer/kifu_analysis.py",
                                               "shogi_coach/storage.py", "tests/test_entry.py", "tests/test_kifu_input.py"]),
    "marks": ("印を付ける画面・突き合わせの規則", [0, 4], ["shogi_analyzer/regret.py", "shogi_analyzer/alts.py", "tests/test_regret.py"]),
    "result": ("解析結果の画面・形勢グラフ・局面図", [0, 5], ["shogi_analyzer/regret.py", "shogi_analyzer/service.py",
                                               "shogi_analyzer/mascot.py", "tests/test_board_view.py"]),
    "agent": ("AIエージェント（Gemini）の講評と質問", [0, 6], ["shogi_coach/agent.py", "shogi_coach/tools.py", "shogi_coach/session.py",
                                                  "shogi_analyzer/coach_view.py", "tests/test_agent_flow.py"]),
    "note": ("ふりかえりノートのPDF・印刷用ページ", [], ["shogi_analyzer/report.py", "tests/test_report.py"]),
    "trend": ("これまでの記録・傾向まとめ", [], ["shogi_analyzer/learn.py", "shogi_analyzer/trend.py", "shogi_coach/trend.py",
                                        "tests/test_alts_trend.py"]),
    "deploy": ("Google Cloud への公開", [], ["deploy/update.sh", "deploy/setup.sh", "cloudbuild.yaml", "cloudbuild.web.yaml",
                                       "web.Dockerfile", "engine_service/Dockerfile"]),
}


def app_sections() -> list[tuple[int, str]]:
    """app.py を見出しごとに切った（始まりの行番号, 中身）。0番は最初の見出しより前。"""
    text = (ROOT / "app.py").read_text(encoding="utf-8")
    cuts = [0] + [m.start() for m in re.finditer(r"^# ---- ", text, re.M)] + [len(text)]
    return [(text.count("\n", 0, a) + 1, text[a:b]) for a, b in zip(cuts, cuts[1:])]


def build(name: str) -> str:
    title, sections, files = PACKS[name]
    parts = [f"# ふりかえり将棋の資料: {title}\n"
             "リポジトリの一部だけを抜き出したものです。ここに無いコードについて推測で書かず、必要なファイル名を質問してください。",
             "## 守る決まり（AGENTS.md）\n\n" + (ROOT / "AGENTS.md").read_text(encoding="utf-8")]
    secs = app_sections()
    for i in sections:
        line, body = secs[i]
        parts.append(f"## app.py（{line}行目から。抜粋）\n\n~~~~python\n{body.rstrip()}\n~~~~")
    for f in files:
        parts.append(f"## {f}\n\n~~~~\n{(ROOT / f).read_text(encoding='utf-8').rstrip()}\n~~~~")
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PACKS:
        print("使い方: python tools/make_ai_pack.py <種類>\n")
        for k, v in PACKS.items():
            print(f"  {k:8} {v[0]}（約{len(build(k)) // 1000}千文字）")
        sys.exit(0 if len(sys.argv) == 1 else 2)
    OUT.mkdir(exist_ok=True)
    text = build(sys.argv[1])
    (OUT / f"{sys.argv[1]}.txt").write_text(text, encoding="utf-8")
    print(f"ai_pack/{sys.argv[1]}.txt を作りました（{len(text):,}文字）")
