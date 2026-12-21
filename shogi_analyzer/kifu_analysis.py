"""棋譜（KIF / CSA）を読み込み、全局面をUSIエンジンで解析してCSV用の行を作る。

棋譜パースは cshogi（GPL-3.0）を使う。
"""
from __future__ import annotations

import csv
import math
import re
from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Callable, Iterable

import cshogi
import cshogi.KIF
import cshogi.CSA

from .usi_engine import UsiEngine, MATE_CP

# 悪手判定は「指した側から見た勝率の下落幅」で行う。
# 評価値(cp)のままだと、既に勝負が決まった局面（±数千点）での小さな差まで悪手扱いになるため。
WINRATE_SCALE = 600  # 勝率 = 1 / (1 + exp(-cp / 600))。将棋ソフトで広く使われる近似
THRESHOLDS = [(0.20, "悪手"), (0.10, "疑問手"), (0.05, "緩手")]
# 好手候補は「最善手を指し、次善手なら勝率がこれ以上低かった」手。最善手と同じだけでは序盤の普通の手まで入るため、
# 「その手でなければ損をしていた」局面に絞る。値は疑問手のしきい値に合わせた仮の値（発案者の確認待ち）
GOOD_GAP = 0.10
ANALYZE_MULTIPV = 2  # 次善手との差を出すため、全手解析では候補手を2つ読む
# 確かめ直し: 短い読みで差が出た手だけ、指す前と指した後の局面を RECHECK_TIMES 倍の時間で読み直す。
# 判定が変わりうる手（しきい値の少し下から）に時間を集めるため。効果は tools/bench_accuracy.py で測った（CHANGELOG の 2.0.0）。範囲と倍率そのものは仮の値
RECHECK_TIMES = 4
RECHECK_DROP = 0.03   # 勝率の下落がこれ以上なら読み直す（緩手のしきい値 0.05 の少し下）
RECHECK_GAP = 0.06    # 最善手を指していて、次善手との差がこれ以上なら読み直す（好手候補の 0.10 の少し下）
RECHECK_ROUNDS = 2    # 読み直して新しく差が出た手も、もう1回だけ読み直す
ENGINE_REV = 2        # 解析のしかたの版。保存した結果に付け、以前の解析（思考時間が効いていなかった）を見分ける
MAX_PLIES = 400      # これより長い棋譜は受け付けない（解析時間の上限）
PV_PLIES = 12        # 行に残す読み筋の長さ（画面・ノートに出す長さ service.LINE_PLIES と同じ）


def winrate(cp_sente: int) -> float:
    """先手視点の評価値を先手の勝率(0〜1)に変換する。"""
    return 1.0 / (1.0 + math.exp(-cp_sente / WINRATE_SCALE))


@dataclass
class Kifu:
    names: list[str]          # [先手名, 後手名]
    start_sfen: str
    moves: list[int]          # cshogi の move(int)


@dataclass
class MoveRow:
    ply: int                  # 手数（1手目=1）
    side: str                 # ▲ / △
    move_usi: str
    move_jp: str              # 例: ７六歩(77)
    eval_sente: int           # この手を指した後の局面の評価値（先手視点, cp）
    best_before_usi: str      # 指す前の局面での最善手
    best_before_jp: str
    winrate_sente: float      # この手を指した後の先手勝率（0〜1）
    eval_drop: int            # 指した側から見た評価値の下落幅（正=損をした, cp）
    winrate_drop: float       # 指した側から見た勝率の下落幅（判定に使う）
    label: str                # 悪手 / 疑問手 / 緩手 / ""
    pv: str
    good_gap: float = 0.0     # 指す前の局面での、最善手と次善手の勝率の差（指す側から見た値。次善手が無ければ 0）
    good: bool = False        # 好手候補（最善手を指し、good_gap が GOOD_GAP 以上）
    best_pv: str = ""         # 指す前の局面での、最善手から始まる読み筋（USI、空白区切り）。pv は実戦の手の後の読み筋
    rechecked: bool = False   # 指す前と指した後の局面を、長く読み直して確かめた手
    mate_before: int | None = None  # 指す前の局面で見つかった詰み（指す側から見た値。正 = 相手を詰ませる手数、負 = 詰まされる）
    mate_after: int | None = None   # 指した後の局面で見つかった詰み（同じく、指した側から見た値。0 = この手で詰ませて終わった）


def is_good(played_best: bool, gap: float) -> bool:
    return played_best and gap >= GOOD_GAP


def _cp(cand: dict) -> int:
    """候補手の評価値（手番側から見た値）。詰みは ±MATE_CP。"""
    if cand.get("mate") is not None:
        return MATE_CP if cand["mate"] > 0 else -MATE_CP
    return cand.get("cp") or 0


def second_gap(pos: dict) -> float:
    """最善手と次善手の勝率の差（手番側から見た値）。次善手が無い局面（指せる手が1つ等）は 0。"""
    c = pos["cands"]
    if len(c) < 2 or not c[1]["pv"]:
        return 0.0
    return max(0.0, winrate(_cp(c[0])) - winrate(_cp(c[1])))


def decode_kifu(data: bytes) -> str:
    """UTF-8（BOM有無）→ Shift_JIS(cp932) の順で文字コードを判定する。"""
    for enc in ("utf-8-sig", "cp932"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("棋譜の文字コードを判定できません（UTF-8 / Shift_JIS のみ対応）")


def detect_format(text: str) -> str:
    """棋譜テキストの形式（"csa" か "kif"）。CSA は「+7776FU」のような指し手の行か、版数・初期局面の行で見分ける。"""
    for line in text.splitlines():
        if re.match(r"[+-]\d{4}[A-Z]{2}\b|V\d|PI|P1", line.strip()):
            return "csa"
    return "kif"


def load_kifu_text(text: str, fmt: str = "") -> Kifu:
    """棋譜テキスト（貼り付けなど）を読み込む。fmt が空なら内容から KIF / CSA を見分ける。

    読めないもの・指し手が無いもの・長すぎるものは ValueError（画面にそのまま出せる日本語の文）。
    """
    if not text.strip():
        raise ValueError("棋譜が空です")
    fmt = fmt or detect_format(text)
    try:
        p = cshogi.CSA.Parser.parse_str(text)[0] if fmt == "csa" else cshogi.KIF.Parser.parse_str(text)
        kifu = Kifu(list(p.names), p.sfen, list(p.moves))
    except Exception as e:
        raise ValueError(f"棋譜として読み取れませんでした（KIF / CSA 形式に対応しています）: {e}") from e
    if not kifu.moves:
        raise ValueError("指し手を1つも読み取れませんでした。KIF または CSA 形式の棋譜か確認してください"
                         "（「▲７六歩 △３四歩」と並べた KI2 形式には対応していません）")
    if len(kifu.moves) > MAX_PLIES:
        raise ValueError(f"{MAX_PLIES}手を超える棋譜には対応していません（{len(kifu.moves)}手）")
    validate_kifu(kifu)
    return kifu


def load_kifu(source: str | Path | bytes, filename: str = "") -> Kifu:
    """KIF / CSA を拡張子で判別して読み込む（.csa / .kif / .kifu 以外は内容から見分ける）。

    source: ファイルパス、またはアップロードされたバイト列（Streamlit 用）。
    """
    if isinstance(source, bytes):
        data, name = source, filename
    else:
        data, name = Path(source).read_bytes(), filename or Path(source).name
    ext = Path(name).suffix.lower()
    return load_kifu_text(decode_kifu(data), {".csa": "csa", ".kif": "kif", ".kifu": "kif"}.get(ext, ""))


def validate_kifu(kifu: Kifu):
    """全手が合法か確認する。不正な手をエンジンに送るとエンジンが停止するため必須。"""
    board = cshogi.Board(kifu.start_sfen)
    for i, mv in enumerate(kifu.moves, start=1):
        if not board.is_legal(mv):
            raise ValueError(f"{i}手目 {cshogi.move_to_usi(mv)} は不正な手です（棋譜を確認してください）")
        board.push(mv)


# ---------------- 全手解析 ----------------
# 1. 開始局面から最後の局面まで、全局面を同じ時間で読む
# 2. 判定が変わりうる手だけ、指す前と指した後の局面を長く読み直す（確かめ直し）
# 局面を読む部分（read）は差し替えられる。エンジンの窓口（shogi_coach.engine_client）は、局面を分けて並列に読む

def read_positions(kifu: Kifu, engine: UsiEngine, plies: Iterable[int], ms: int,
                   progress: Callable[[], None] | None = None) -> dict[int, dict]:
    """plies（0 = 開始局面、n = n手目を指した後）の局面を読み、手数 → 結果（JSON にできる dict）を返す。

    後ろの局面から読む。先の局面を読んだ内容がエンジンの置換表に残り、手前の局面の読みに生きるため。
    """
    usi = [cshogi.move_to_usi(m) for m in kifu.moves]
    out = {}
    for n in sorted(set(plies), reverse=True):
        r = engine.analyze(f"sfen {kifu.start_sfen}", usi[:n], ms, multipv=ANALYZE_MULTIPV)
        out[n] = {"best": r.bestmove, "depth": r.depth,
                  "cands": [{"cp": c.score_cp, "mate": c.score_mate, "pv": c.pv[:PV_PLIES]} for c in r.candidates]}
        if progress:
            progress()
    return out


def end_eval(kifu: Kifu) -> tuple[int, int] | None:
    """エンジンで読まなくても決まる終わり方（詰み・千日手）を、(手数, 先手から見た評価値) で返す。無ければ None。"""
    board, seen = cshogi.Board(kifu.start_sfen), Counter()
    key = lambda: board.sfen().rsplit(" ", 1)[0]  # 手数を除いた局面
    seen[key()] += 1
    for n, mv in enumerate(kifu.moves, start=1):
        board.push(mv)
        seen[key()] += 1
        sign = 1 if board.turn == cshogi.BLACK else -1
        if board.is_game_over():  # 指せる手が無い = 手番の側の負け
            return n, -MATE_CP * sign
        if seen[key()] >= 4:  # 同じ局面が4回目。王手の連続なら、王手をかけていた側の負け
            d = board.is_draw()
            return n, {cshogi.REPETITION_WIN: MATE_CP, cshogi.REPETITION_LOSE: -MATE_CP}.get(d, 0) * sign
    return None


def build_rows(kifu: Kifu, positions: dict[int, dict], rechecked: Iterable[int] = ()) -> list[MoveRow]:
    """局面ごとの読みの結果から、1手ごとの行を作る（決まった計算だけ。エンジンは呼ばない）。"""
    board, deep, end = cshogi.Board(kifu.start_sfen), set(rechecked), end_eval(kifu)
    top = lambda pos: pos["cands"][0] if pos["cands"] else {"cp": 0, "mate": None, "pv": []}
    rows: list[MoveRow] = []
    for i, mv in enumerate(kifu.moves, start=1):
        before = positions[i - 1]
        sign = 1 if board.turn == cshogi.BLACK else -1
        first, move_usi, best = top(before), cshogi.move_to_usi(mv), before["best"]
        row = dict(ply=i, side="▲" if sign == 1 else "△", move_usi=move_usi, move_jp=_usi_to_jp(board, move_usi),
                   best_before_usi=best, best_before_jp=_usi_to_jp(board, best),
                   best_pv=" ".join(first["pv"]) if first["pv"][:1] == [best] else "", mate_before=first["mate"])
        before_eval = sign * _cp(first)
        board.push(mv)
        finished = bool(end) and end[0] == i
        if finished:
            after_eval, pv = end[1], []
            row["mate_after"] = 0 if board.is_game_over() else None
        else:
            after = top(positions[i])
            after_eval, pv = -sign * _cp(after), after["pv"]
            row["mate_after"] = -after["mate"] if after["mate"] is not None else None
        wr_drop = max(0.0, sign * (winrate(before_eval) - winrate(after_eval)))
        gap = second_gap(before)
        rows.append(MoveRow(
            **row, eval_sente=after_eval, winrate_sente=round(winrate(after_eval), 3),
            eval_drop=max(0, sign * (before_eval - after_eval)), winrate_drop=round(wr_drop, 3),
            # 最善手と一致したら印を付けない
            label="" if move_usi == best else next((lab for th, lab in THRESHOLDS if wr_drop >= th), ""),
            pv=" ".join(pv), good_gap=round(gap, 3), good=is_good(move_usi == best, gap),
            rechecked=i - 1 in deep and (finished or i in deep),
        ))
        if finished:
            break
    return rows


def suspects(rows: list[MoveRow]) -> set[int]:
    """読み直す局面（指す前と指した後）。判定が付いた手と、少しの読み違いで判定が変わりうる手。"""
    out = set()
    for r in rows:
        best = r.move_usi == r.best_before_usi
        # 詰みがあった局面で最善手以外を指した手も、詰みを逃したかどうかを確かめる
        if (r.good_gap >= RECHECK_GAP) if best else (r.winrate_drop >= RECHECK_DROP or r.mate_before is not None):
            out |= {r.ply - 1, r.ply}
    return out


def analyze_with(kifu: Kifu, ms: int, read: Callable[[list[int], int], dict[int, dict]],
                 recheck: bool = True) -> list[MoveRow]:
    """全手解析。read(手数の並び, ミリ秒) が局面を読む。"""
    end = end_eval(kifu)
    last = end[0] - 1 if end else len(kifu.moves)
    positions, deep = read(list(range(last + 1)), ms), set()
    rows = build_rows(kifu, positions)
    for _ in range(RECHECK_ROUNDS if recheck else 0):
        todo = {n for n in suspects(rows) if n <= last} - deep
        if not todo:
            break
        positions.update(read(sorted(todo), ms * RECHECK_TIMES))
        deep |= todo
        rows = build_rows(kifu, positions, deep)
    return rows


def analyze_kifu(kifu: Kifu, engine: UsiEngine, byoyomi_ms: int = 500, recheck: bool = True) -> list[MoveRow]:
    return analyze_with(kifu, byoyomi_ms, lambda plies, ms: read_positions(kifu, engine, plies, ms), recheck)


def mate_note(r: dict) -> str:
    """詰みについての一言（決まった規則。手数はエンジンが見つけた手順の長さで、最短とは限らない）。無ければ空。"""
    before, after = r.get("mate_before"), r.get("mate_after")
    if before is not None and before > 0 and not (after is not None and after >= 0):
        return f"相手の玉に{before}手の詰みがあった"
    if after is not None and after < 0 and not (before is not None and before < 0):
        return f"この手で、自分の玉に{-after}手の詰みが生じた"
    return ""


def write_csv(rows: list[MoveRow], path: str | Path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # Excelで文字化けしないようBOM付き
        w = csv.DictWriter(f, fieldnames=list(MoveRow.__dataclass_fields__))
        w.writeheader()
        for r in rows:
            w.writerow(asdict(r))


def kif_move(board: cshogi.Board, move: int) -> str:
    """指し手の日本語表記（KIF）。先手の玉は「王」、後手の玉は「玉」と書く（発案者の指示 2026-10-15）。
    board は指す前の局面（手番で先手か後手かを決める）。玉以外の手には「玉」の字が出ないので、そのまま置き換えてよい。"""
    s = cshogi.KIF.move_to_kif(move)
    return s.replace("玉", "王") if board.turn == cshogi.BLACK else s


def _usi_to_jp(board: cshogi.Board, usi: str) -> str:
    if usi in ("resign", "win", "none", ""):
        return {"resign": "投了", "win": "勝ち宣言"}.get(usi, usi)
    try:
        return kif_move(board, board.move_from_usi(usi))
    except Exception:
        return usi
