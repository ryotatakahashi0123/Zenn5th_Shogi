"""案内役のキャラクター（表情・セリフ・花丸）。エンジンもLLMも呼ばない純粋関数。

説明の文は、regret.compare の結果から決まった規則で選ぶ（AIは選ばない。数値も新しく作らない）。
印の入力中は asking だけを使う。asking は解析結果を受け取らないので、答えが漏れることはない。
絵は assets/mascot/<表情>.png（無ければ .svg）。無ければロゴ（assets/logo.svg）を出す。
AIが作った仮の絵は、v1.3.1 で発案者の指示により外した（assets/mascot/README.md）。
"""
from __future__ import annotations

import base64
import html
from pathlib import Path

from . import regret

DIR = Path(__file__).resolve().parent.parent / "assets" / "mascot"
LOGO = DIR.parent / "logo.svg"  # 将棋の駒の上に、丸で「将」と書いたもの。絵の無い人と表情はこれを出す
FACES = {"ask": "問いかけている", "match": "うれしそう", "read": "赤いペンで書いている"}
TYPES = [(".png", "image/png"), (".svg", "image/svg+xml")]  # 先にあるものを使う
MAX_STAMPS = 12  # 1度に並べる花丸の数

# 選んでいる手の区分（regret.SECTIONS のキー）→（match / feeling / data, 説明）。感想戦（cast.move_talk）で先生が話す
MOVE_LINES = {
    "match": ("match", "悪手だと思った手が、エンジンでも悪手候補でした。自分で気づけています。"),
    "feeling_only": ("feeling", "悪手だと思った手ですが、エンジンでは勝率がほとんど下がっていません。どこが気になりましたか？"),
    "data_only": ("data", "エンジンでは悪手候補です。「悪手だと思った」の印は付いていませんでした。最善手と見比べてみましょう。"),
    "hesitate": ("feeling", "ほかの手と迷った場面です。エンジンの最善手と、迷った手を見比べてみましょう。"),
    "good_match": ("match", "好手だと思った手が、エンジンの最善手と同じでした。"),
    "good_feeling_only": ("feeling", "好手だと思った手ですが、エンジンの最善手は別の手でした。"),
    "good_data_only": ("data", "エンジンでは好手候補です。印は付いていませんでしたが、良い手を指していました。"),
    "opp_match": ("match", "相手の悪手だと思った手が、エンジンでも悪手候補でした。"),
    "opp_feeling_only": ("feeling", "相手の悪手だと思った手ですが、エンジンでは勝率がほとんど下がっていません。"),
    "opp_data_only": ("data", "エンジンでは相手の悪手候補です。とがめるチャンスだったかもしれません。"),
    "surprise": ("feeling", "予想外で驚いた手です。エンジンがどう見ているか、確かめてみましょう。"),
    "opp_good_match": ("match", "相手の好手だと思った手が、エンジンの最善手と同じでした。"),
    "opp_good_feeling_only": ("feeling", "相手の好手だと思った手ですが、エンジンの最善手は別の手でした。"),
    "good_opponent": ("data", "エンジンでは相手の好手候補です。印は付いていませんでした。"),
}


def asking(ply: int, mine: bool, marked: bool, total: int) -> tuple[str, str]:
    """印の入力中のセリフ。解析結果は受け取らない（答えを見る前なので、手がかりを出さない）。"""
    if ply == 0:
        return "ask", "1手ずつ進めて、気になった手があったら教えてください。"
    if marked:
        return "ask", f"この手の印を預かりました（いま{total}件）。続けて次の手も見てみましょう。"
    return "ask", "この手、どう思った？" if mine else "相手のこの手、どう思った？"


def for_move(gap: dict, ply: int) -> tuple[str, str] | None:
    """選んでいる手のセリフ。どの区分にも入っていない手は None。"""
    for key in regret.GROUP_KEYS:
        if any(m["ply"] == ply for m in gap.get(key, [])):
            return MOVE_LINES[key]
    return None


def stamps(gap: dict) -> list[dict]:
    """自分の悪手候補の一覧（手数の順）。noticed は、解析を見る前に「悪手だと思った」印を付けていたか。"""
    return sorted([{"ply": m["ply"], "noticed": k == "match"} for k in ("match", "data_only") for m in gap.get(k, [])],
                  key=lambda s: s["ply"])


def image_uri(face: str) -> str:
    """表情の絵を、画面に埋め込む形にする。絵が無ければロゴ。"""
    if face not in FACES:
        raise ValueError(f"知らない表情です: {face}")
    return embed([DIR / face])


def embed(stems: list[Path]) -> str:
    """拡張子を除いた候補を順に探し、最初にある絵を埋め込む形にする。どれも無ければロゴ、ロゴも無ければ空。"""
    for f in [s.with_suffix(ext) for s in stems for ext, _ in TYPES] + [LOGO]:
        if f.is_file():
            mime = dict(TYPES)[f.suffix]
            return f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode("ascii")
    return ""


def bubble_html(face: str, text: str) -> str:
    """キャラクターと吹き出し。"""
    uri = image_uri(face)
    img = (f'<img src="{uri}" alt="ふりかえり将棋" style="width:72px;height:auto;flex:none">' if uri else "")
    return ('<div style="display:flex;align-items:center;gap:12px;margin:4px 0 8px">' + img
            + '<div style="border:2px solid rgba(128,128,128,.45);border-radius:12px;padding:8px 14px;line-height:1.6">'
            + html.escape(text) + "</div></div>")


STAMP_CSS = """<style>
.fs-row{display:flex;flex-wrap:wrap;gap:10px;margin:4px 0 8px}
.fs{width:62px;height:62px;border-radius:50%;display:flex;flex-direction:column;align-items:center;justify-content:center;
font-size:13px;line-height:1.25;box-sizing:border-box;border:2px dashed rgba(128,128,128,.7)}
.fs.on{border:4px double #d0342c;color:#d0342c;font-weight:bold;animation:fs-in .35s ease-out both}
@keyframes fs-in{from{transform:scale(1.8) rotate(-18deg);opacity:0}to{transform:none;opacity:1}}
@media (prefers-reduced-motion:reduce){.fs.on{animation:none}}
</style>"""


def stamps_html(items: list[dict]) -> str:
    """花丸の並び。気づけた手は赤い丸、気づいていなかった手は点線の丸。"""
    out, n = [], 0
    for s in items[:MAX_STAMPS]:
        delay = f' style="animation-delay:{n * 0.15:.2f}s"' if s["noticed"] else ""
        n += s["noticed"]
        out.append(f'<div class="fs{" on" if s["noticed"] else ""}"{delay}><span>{int(s["ply"])}手目</span>'
                   f'<span>{"花丸" if s["noticed"] else "次こそ"}</span></div>')
    rest = len(items) - MAX_STAMPS
    more = f'<div style="align-self:center">ほか{rest}手</div>' if rest > 0 else ""
    return STAMP_CSS + '<div class="fs-row">' + "".join(out) + more + "</div>"
