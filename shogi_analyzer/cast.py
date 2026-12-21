"""感想戦: 生徒2人と先生2人の会話。エンジンもLLMも呼ばない純粋関数。

会話は、regret.compare の結果（印とエンジンの判定）から、決まった文を選んで組み立てる。数字と最善手は解析の行から写すだけ。
4人は利用者の印を見て話すだけで、利用者の代わりに印や感想を付けない。
解析結果を含むので、overall_talk と move_talk は印の入力を完了したあとの画面だけで使う。
絵は assets/cast/<人>_<表情>.png（無ければ .svg）、声はブラウザーの読み上げ機能（assets/talk/index.html）。
"""
from __future__ import annotations

import base64
from collections import Counter
from pathlib import Path

from . import mascot

DIR = Path(__file__).resolve().parent.parent / "assets" / "cast"
FACES = ["smile", "happy", "think", "surprise"]
# 名前は仮（発案者の確認待ち）。pitch・rate は読み上げの声の高さと速さ
CAST = {
    "girl": {"name": "はる", "role": "生徒", "pitch": 1.5, "rate": 1.08},
    "boy": {"name": "そら", "role": "生徒", "pitch": 1.2, "rate": 1.1},
    "teacher_f": {"name": "みどり先生", "role": "先生", "pitch": 1.0, "rate": 1.0},
    "teacher_m": {"name": "いわお先生", "role": "先生", "pitch": 0.6, "rate": 0.95},
}


def say(who: str, face: str, text: str, ply: int = 0) -> dict:
    return {"who": who, "face": face, "text": text, "ply": ply}


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _worst(items: list[dict]) -> dict:
    return max(items, key=lambda m: m.get("winrate_drop", 0.0))


def _best(m: dict) -> str:
    return m["side"] + m["best_before_jp"]


def welcome() -> list[dict]:
    """はじめて使う人への案内。"""
    return [
        say("boy", "think", "このアプリ、何をすればいいの？"),
        say("teacher_f", "smile", "まず、自分の対局の棋譜を入れます。ファイルでも、貼り付けでも、盤を押して入力しても大丈夫ですよ。"),
        say("girl", "smile", "次に、気になった手に印を付けるんだね。答えを見る前に！"),
        say("teacher_m", "happy", "そのとおり。最後に将棋エンジンと答え合わせをして、感覚とのずれを確かめましょう。"),
    ]


def overall_talk(gap: dict, marked: bool) -> list[dict]:
    """答え合わせのあとの会話。自分の手だけを取り上げ、種類ごとに勝率の下落がいちばん大きい手を1つ選ぶ。"""
    out = [say("teacher_f", "smile", "おつかれさまでした。いっしょに答え合わせをしましょう。")]
    if not marked:
        out.append(say("boy", "think", "今回は、印を付けずに結果を見たんだね。"))
    if gap.get("match"):
        m = _worst(gap["match"])
        out += [say("girl", "happy", f"{m['ply']}手目は、答えを見る前に気づけていたね！", m["ply"]),
                say("teacher_m", "smile", f"エンジンでは、勝率が{pct(m['winrate_drop'])}下がった手です。最善手は{_best(m)}でした。", m["ply"])]
    if gap.get("data_only"):
        m = _worst(gap["data_only"])
        out += [say("boy", "surprise", f"えっ、{m['ply']}手目は悪手候補だったの？", m["ply"]),
                say("teacher_f", "think", f"「悪手だと思った」の印が付いていなかった手ですね。勝率は{pct(m['winrate_drop'])}下がっていて、"
                                          f"最善手は{_best(m)}でした。局面図で見比べてみましょう。", m["ply"])]
    if gap.get("feeling_only"):
        m = _worst(gap["feeling_only"])
        out += [say("girl", "think", f"{m['ply']}手目は、悪手だと思ったのに違ったのかな？", m["ply"]),
                say("teacher_m", "smile", f"エンジンでは、悪手候補に入っていません。勝率の下落は{pct(m['winrate_drop'])}です。"
                                          "どこが気になったのかを、思い出してみましょう。", m["ply"])]
    if gap.get("good_match"):
        m = gap["good_match"][0]
        out += [say("boy", "happy", f"{m['ply']}手目は、好手だと思った手が最善手と同じだったよ！", m["ply"]),
                say("teacher_f", "happy", "自信を持ってよい手でした。どう考えて指したかも、書き残しておきましょう。", m["ply"])]
    elif gap.get("good_feeling_only"):
        m = _worst(gap["good_feeling_only"])
        out += [say("boy", "think", f"{m['ply']}手目は、好手だと思ったんだけどなあ。", m["ply"]),
                say("teacher_f", "smile", f"エンジンの最善手は{_best(m)}でした。勝率の下落は{pct(m['winrate_drop'])}です。2つの手を見比べてみましょう。", m["ply"])]
    tags = Counter(t for k in ("match", "feeling_only") for m in gap.get(k, []) for t in m.get("tags", []))
    if tags:
        out.append(say("teacher_m", "smile", f"原因には「{tags.most_common(1)[0][0]}」を選んでいましたね。次の対局では、そこを1つだけ意識してみましょう。"))
    elif len(out) == 1:
        out.append(say("girl", "smile", "自分の手には、悪手候補も「悪手だと思った」の印もなかったよ。"))
    out.append(say("teacher_f", "smile", "気になる手は、もう一度盤で動かしてみてくださいね。" if marked
                   else "次は先に印を付けてみましょう。自分の感覚とのずれが分かりますよ。"))
    return out


_REACT = {  # 表情（mascot.MOVE_LINES の1つ目）→（生徒, 表情, ひとこと, 答える先生, 先生の表情）
    "match": ("girl", "happy", "感覚とデータが合っているね！", "teacher_m", "smile"),
    "feeling": ("girl", "think", "うーん、ここは迷うところだね。", "teacher_f", "think"),
    "data": ("boy", "surprise", "あれ、ここには印がなかったね。", "teacher_f", "smile"),
}


def move_talk(gap: dict, ply: int) -> list[dict]:
    """局面図で選んでいる手についての、短い会話。どの区分にも入っていない手は空。"""
    said = mascot.for_move(gap, ply)
    if not said:
        return []
    face, text = said
    who, f1, word, teacher, f2 = _REACT[face]
    return [say(who, f1, word), say(teacher, f2, text)]


def image_uri(who: str, face: str) -> str:
    """絵を画面に埋め込む形にする。<人>_<表情> が無ければ <人>（1枚だけの絵）を使い、どちらも無ければ空。"""
    if who not in CAST or face not in FACES:
        raise ValueError(f"知らない人か表情です: {who} {face}")
    for stem in (f"{who}_{face}", who):
        for ext, mime in mascot.TYPES:
            f = DIR / (stem + ext)
            if f.is_file():
                return f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode("ascii")
    return ""


def payload(lines: list[dict]) -> dict:
    """画面の部品（assets/talk）に渡す形にする。同じ絵は1回だけ入れる。"""
    images = {}
    for s in lines:
        images.setdefault(f"{s['who']}_{s['face']}", image_uri(s["who"], s["face"]))
    return {"lines": [{**s, **CAST[s["who"]], "img": f"{s['who']}_{s['face']}"} for s in lines], "images": images}
