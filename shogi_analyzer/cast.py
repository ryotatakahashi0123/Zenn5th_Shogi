"""ふりかえりの会話: みんなで感想戦・A先生としっかり・CちゃんとDくん（ほめる）の3つから選ぶ。エンジンもLLMも呼ばない純粋関数。

会話は、regret.compare の結果（印とエンジンの判定）から、決まった文を選んで組み立てる。数字と最善手は解析の行から写すだけ。
4人は利用者の印を見て話すだけで、利用者の代わりに印や感想を付けない。
解析結果を含むので、talk・overall_talk・move_talk は印の入力を完了したあとの画面だけで使う。
絵は assets/cast/<人>_<表情>.png（無ければ .svg）、声はブラウザーの読み上げ機能（assets/talk/index.html）。
"""
from __future__ import annotations

import base64
from collections import Counter
from pathlib import Path

from . import mascot, regret

DIR = Path(__file__).resolve().parent.parent / "assets" / "cast"
FACES = ["smile", "happy", "think", "surprise"]
# 名前は発案者の指示（2026-12-21）。性別や年齢による役割の決めつけにならないよう、記号のような名前にし、肩書きの表示もしない。
# pitch・rate は読み上げの声の高さと速さ
CAST = {
    "teacher_f": {"name": "A先生", "pitch": 1.0, "rate": 1.0},
    "teacher_m": {"name": "Bさん", "pitch": 0.6, "rate": 0.95},
    "girl": {"name": "Cちゃん", "pitch": 1.5, "rate": 1.08},
    "boy": {"name": "Dくん", "pitch": 1.2, "rate": 1.1},
}
# ふりかえりの相手（棋譜を入れるときに選び、結果の画面でも変えられる）: キー →（呼び名, 説明）
MODES = {
    "all": ("みんなで感想戦", "4人で話しながら"),
    "teacher": ("A先生としっかり", "大事な手を数字で確かめる"),
    "praise": ("CちゃんとDくん", "できたところをたくさんほめる"),
}
DEFAULT_MODE = "all"
TOP = 3  # A先生と生徒の会話で、1つの種類から取り上げる手の数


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
        say("teacher_m", "happy", "そのとおり。最後に将棋エンジンと答え合わせをします。だれとふりかえるかも選べますよ。"),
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


def _top(items: list[dict]) -> list[dict]:
    """勝率の下落が大きい順に TOP 手。"""
    return sorted(items, key=lambda m: (-m.get("winrate_drop", 0.0), m["ply"]))[:TOP]


def teacher_talk(gap: dict, marked: bool) -> list[dict]:
    """A先生1人の、しっかりしたふりかえり。悪手候補を下落の大きい順に確かめ、最後に次の課題を1つ出す。"""
    def a(text, ply=0, face="smile"):
        out.append(say("teacher_f", face, text, ply))
    out: list[dict] = []
    known, missed = gap.get("match", []), gap.get("data_only", [])
    n = len(known) + len(missed)
    a("それでは、自分の手を順番に確かめましょう。" + (f"悪手候補は{n}手ありました。" if n else "悪手候補はありませんでした。")
      + (f"そのうち{len(known)}手は、答えを見る前に気づけています。" if marked and n else ""))
    for m in _top(known + missed):
        tags = m.get("tags") or []
        a(f"{m['ply']}手目 {m['side']}{m['move_jp']}は「{m['label']}」の判定で、勝率が{pct(m['winrate_drop'])}下がりました。最善手は{_best(m)}です。"
          + (("気づけていた手ですね。" + (f"原因には「{'・'.join(tags)}」を選んでいました。" if tags else "何が原因だったかも、書き残しておきましょう。"))
             if m in known else "「悪手だと思った」の印はありませんでした。最善手と何が違うのか、局面図で確かめてください。" if marked
             else "最善手と何が違うのか、局面図で確かめてください。"), m["ply"], "think")
    if n > TOP:
        a(f"ほかの悪手候補{n - TOP}手は、下の「ラベルごとのふりかえり」にあります。")
    for m in _top(gap.get("feeling_only", []))[:1]:
        a(f"{m['ply']}手目は悪手だと思ったようですが、エンジンでは悪手候補に入っていません（勝率の下落 {pct(m['winrate_drop'])}）。気になった理由を言葉にしておきましょう。", m["ply"])
    for m in _top(gap.get("good_feeling_only", []))[:1]:
        a(f"好手だと思った{m['ply']}手目は、最善手が{_best(m)}でした。勝率の下落は{pct(m['winrate_drop'])}です。2つの手を見比べてください。", m["ply"])
    if gap.get("opp_data_only") and marked:
        m = _worst(gap["opp_data_only"])
        a(f"相手の{m['ply']}手目も悪手候補でした。印がなかったので、とがめる機会だったかもしれません。", m["ply"], "think")
    if missed and marked:
        a(f"次の課題は、今回気づけなかった{len(missed)}手のような手に、1手でも多く自分で気づくことです。")
    elif n:
        a(f"次の課題は、{_worst(known + missed)['ply']}手目のような局面で、ほかの手も候補に挙げて比べることです。")
    else:
        a("次の課題は、好手だと思った手に、理由を一言添えることです。")
    return out


def praise_talk(gap: dict, marked: bool, best: int = 0) -> list[dict]:
    """CちゃんとDくんが、できたところをたくさんほめる。ほめるのは、印と解析の行で確かめられることだけ。悪手候補があったことは隠さない。

    best: 自分の手のうち、エンジンの最善手と同じだった手の数。
    """
    n = sum(len(gap.get(k, [])) for k in regret.MARKED_KEYS)
    lines = [("おつかれさま！対局をふりかえろうとしているのが、もうすごいことだよ。", 0),
             ((f"答えを見る前に、{n}手も自分で考えて印を付けたんだね。えらい！" if n > 1 else "答えを見る前に、自分で考えて印を付けたんだね。えらい！")
              if marked else "まず結果を見てみようって思ったのも、いいね！", 0)]
    if best:
        lines.append((f"エンジンの最善手と同じ手を、{best}手も指していたよ。すごい！" if best > 1 else "エンジンの最善手と同じ手を、指せていたよ。すごい！", 0))
    lines += [(f"{m['ply']}手目に、自分で気づけたのがすごい！気づけた手は、次に直せる手だよ。", m["ply"]) for m in _top(gap.get("match", []))]
    lines += [(f"{m['ply']}手目は、好手だと思ったとおり、最善手と同じだったよ。ばっちり！", m["ply"]) for m in gap.get("good_match", [])[:TOP]]
    lines += [(f"{m['ply']}手目は好手候補だったよ。さりげなく良い手を指していて、かっこいい！", m["ply"]) for m in gap.get("good_data_only", [])[:TOP]]
    if gap.get("data_only"):
        m = _worst(gap["data_only"])
        lines.append((f"{m['ply']}手目は、勝率が{pct(m['winrate_drop'])}下がった手だったみたい。ここが分かったから、次はもっと強くなれるね！", m["ply"]))
    lines.append(("またいっしょにふりかえろうね！", 0))
    return [say(("girl", "boy")[i % 2], "happy" if i % 3 else "smile", text, ply) for i, (text, ply) in enumerate(lines)]


def talk(mode: str, gap: dict, marked: bool, best: int = 0) -> list[dict]:
    """選んだ相手との、全体のふりかえり。知らないモードは、みんなで感想戦にする。"""
    if mode == "teacher":
        return teacher_talk(gap, marked)
    if mode == "praise":
        return praise_talk(gap, marked, best)
    return overall_talk(gap, marked)


_PRAISE = {"match": "感覚とデータが合っているね。さすが！", "feeling": "立ち止まって考えたのが、すごくいいね！", "data": "ここを見返しているのが、えらい！"}


def move_talk(gap: dict, ply: int, mode: str = DEFAULT_MODE) -> list[dict]:
    """局面図で選んでいる手についての、短い会話。どの区分にも入っていない手は空。"""
    said = mascot.for_move(gap, ply)
    if not said:
        return []
    kind, text = said
    if mode == "teacher":
        return [say("teacher_f", "think" if kind == "data" else "smile", text)]
    if mode == "praise":
        return [say("girl", "happy", _PRAISE[kind]), say("boy", "smile", text)]
    who, f1, word, teacher, f2 = _REACT[kind]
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
