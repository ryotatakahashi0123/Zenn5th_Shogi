"""AIエージェントの文章を、道具の結果と突き合わせる（決まった規則。LLMもエンジンも呼ばない）。

原則「LLMは数値を作らない。LLMの出力は信用せず検証する」のための検査。文章に出てくる
  - 指し手（「▲３四飛」「３四飛」など）
  - 割合（「43%」）
  - 手数（「15手目」）
が、AIエージェントに渡した道具の結果か、本人の質問文にあるかを確かめる。
分かるのは「根拠の無い手や数字が混じっている」ことまで。根拠のある数字を、別の手の説明に使う間違いは見つけられない。
"""
from __future__ import annotations

import json
import re
import unicodedata

_KAN = {k: str(i) for i, k in enumerate("一二三四五六七八九", 1)}
# 駒の名前は長いものから探す（「成銀」を「銀」と読まない）
_PIECE = "成香|成桂|成銀|歩|香|桂|銀|金|角|飛|玉|王|と|馬|龍|竜"
_MOVE = re.compile(rf"([▲△☗☖]?)\s*(?:([1-9])([1-9一二三四五六七八九])|(同)\s*)({_PIECE})(不成|成)?")
_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|パーセント)")
_PLY = re.compile(r"(\d+)\s*手目")
MAX_SHOWN = 6


def moves_in(text: str) -> list[str]:
    """文の中の指し手を、比べられる形（「34飛」「77角成」「同銀」）にする。▲△・打・右左などは区別しない。"""
    out = []
    for _, f, r, same, piece, promo in _MOVE.findall(unicodedata.normalize("NFKC", text)):
        piece = piece.replace("王", "玉").replace("竜", "龍")
        out.append(("同" if same else f + _KAN.get(r, r)) + piece + ("成" if promo == "成" else ""))
    return out


def _norm(v) -> str:
    return unicodedata.normalize("NFKC", v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str))


def _pcts(v) -> set[float]:
    return {float(x) for x in _PCT.findall(_norm(v))}


def collect(results: list, extra: str = "", plies: int = 0) -> dict:
    """道具の結果（辞書の並び）と、本人の文から、文章に出てきてよい手・割合を集める。

    by_ply: その手についての割合（"ply" を持つ辞書と、形勢の推移 track の行）。common: 手に結び付かない割合（これまでの記録と本人の文）。
    """
    by_ply: dict[int, set[float]] = {}
    common = _pcts(extra)

    def walk(v):
        if isinstance(v, dict):
            if isinstance(v.get("ply"), int):
                by_ply.setdefault(v["ply"], set()).update(_pcts(v))
            for k, x in v.items():
                if "rate" in str(k) and "winrate" not in str(k):  # 集計（past_tendencies）の割合は 0〜1 の数
                    common.update(round(y * 100, 1) for y in _numbers(x) if 0 <= y <= 1)
                walk(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                walk(x)
        elif isinstance(v, str) and (m := re.match(r"(\d+) [▲△]\S+ 先手\d+%$", v)):
            by_ply.setdefault(int(m[1]), set()).update(_pcts(v))
    walk(results)
    moves = set(moves_in(_norm(results) + "\n" + extra))
    # 「同銀」は「７七銀」と書いてあっても同じ手のことがあるので、駒が合えばよいことにする
    return {"moves": moves, "same": {re.sub(r"^(同|\d\d)", "", m) for m in moves}, "plies": plies,
            "by_ply": by_ply, "common": common, "pcts": _pcts(results) | common}


def _numbers(v) -> list[float]:
    if isinstance(v, bool):
        return []
    if isinstance(v, (int, float)):
        return [float(v)]
    if isinstance(v, dict):
        return [y for x in v.values() for y in _numbers(x)]
    return []


def _pct_ok(x: float, pcts: set[float]) -> bool:
    """その割合か、反対側から見た割合（先手60% = 後手40%）があれば、根拠があるとみなす。1ポイントの丸めの違いは許す。"""
    return x in (0, 50, 100) or any(abs(x - p) <= 1.0 or abs(x - (100 - p)) <= 1.0 for p in pcts)


def check(answer: str, facts: dict) -> list[str]:
    """根拠の見つからない記述を、画面に出せる言葉で返す（重複なし、出てきた順）。無ければ空。

    手数が1つだけ書いてある行の割合は、その手と前後の手の割合だけを根拠にする（形勢の推移には多くの数字があり、
    全部を根拠にすると、別の手の数字でも通ってしまうため）。
    """
    out = []
    for line in _norm(answer).splitlines():
        for m in _MOVE.finditer(line):
            name = moves_in(m.group(0))[0]
            if not (name in facts["moves"] or (name.startswith("同") and name[1:] in facts["same"])):
                out.append(f"指し手「{re.sub('[1-9]', lambda d: chr(ord(d[0]) + 0xFEE0), m.group(0).strip())}」")  # 棋譜の書き方（全角）で出す
        plies = {int(n) for n in _PLY.findall(line)}
        out += [f"手数「{n}手目」" for n in sorted(plies) if facts["plies"] and not 1 <= n <= facts["plies"]]
        allowed, where = facts["pcts"], ""
        if len(plies) == 1 and (n := next(iter(plies))) in facts["by_ply"]:
            allowed = facts["common"].union(*(facts["by_ply"].get(k, set()) for k in (n - 1, n, n + 1)))
            where = f"{n}手目の"
        out += [f"{where}割合「{x}%」" for x in _PCT.findall(line) if not _pct_ok(float(x), allowed)]
    return list(dict.fromkeys(out))


def retry_prompt(problems: list[str]) -> str:
    return ("いまの回答に、ツールの結果で確認できない記述がありました: " + "、".join(problems[:20])
            + "。ツールの結果にある指し手と数字だけを使って、同じ内容・同じ形の回答を最初から書き直してください。"
              "差や合計を自分で計算した数字も書かないでください。前置きやお詫びは書かないでください。")


def note(problems: list[str]) -> str:
    """直しても残った記述を、本人に知らせる文（講評の末尾に付ける）。"""
    more = f" ほか{len(problems) - MAX_SHOWN}件" if len(problems) > MAX_SHOWN else ""
    return ("\n\n> 自動チェック: 次の記述は、将棋エンジンの結果で確認できていません。参考にしないでください。"
            + "、".join(problems[:MAX_SHOWN]) + more)
