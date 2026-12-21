"""アプリ内のアイデア・感想の受付（画面は app.idea_page）。保存先の ideas/ に1件ずつ JSON で置く。

利用者名は、本人が選んだときだけ一緒に保存する。games/ の30日削除の対象ではないので、消すまで残る。
読むのは管理者だけ（管理画面 app.admin_page と tools/list_ideas.py）。AIエージェントには渡さない。
"""
from __future__ import annotations

import csv
import io
import json
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

from . import storage

JST = timezone(timedelta(hours=9))
KINDS = ["こうしてほしい", "使いにくい・分かりにくい", "動かない・おかしい", "感想"]  # v2.3.0 までに届いた分の種類
SURVEY = "アンケート"
OTHER = "その他"
# 発案者が Google フォームで作ったレビューのアンケート（2026-11-23）と同じ設問・選択肢・必須。(名前, 形, 設問, 選択肢か両端の言葉, 必須)
QUESTIONS = [
    ("exp", "one", "将棋の経験を教えてください",
     ["ルールを知らない", "ルールは分かるが、ほとんど指さない", "ときどき指す（初心者〜級位者）", "よく指す（有段者レベル）"], True),
    ("overall", "scale", "ふりかえり将棋の総合的な満足度を教えてください", ["不満", "とても満足"], True),
    ("clear", "scale", "ふりかえり（AIの解説）は分かりやすかったですか？", ["分かりにくい", "とても分かりやすい"], True),
    ("good", "many", "良かったと感じた点を選んでください（複数選択可）",
     ["「その動きはダメ！」という指摘が役に立った", "解説の言葉が分かりやすかった", "使い方がかんたんだった", "画面が見やすかった",
      "将棋に興味がわいた・もっと強くなりたいと思った", OTHER], False),
    ("hard", "text", "使いにくかった点・分かりにくかった点を教えてください", [], False),
    ("wish", "text", "あったらうれしい機能や、改善のアイデアを自由に教えてください", [], False),
    ("again", "one", "またふりかえり将棋を使いたいと思いますか？",
     ["ぜひ使いたい", "機会があれば使いたい", "どちらとも言えない", "あまり使いたくない", "使いたくない"], True),
    ("message", "text", "そのほか、ご感想や開発者へのメッセージがあれば自由にご記入ください", [], False),
]
SCALE = [1, 2, 3, 4, 5]
MAX_TEXT = 1000
STATUS = ["未対応", "対応中", "済み"]  # 管理者が付ける。届いたときは未対応
MAX_MEMO = 500
MAX_PER_DAY = 10  # 1人が24時間に送れる数（いたずらで保存先が膨らまないように。プロセス内だけの記録）
_sent: dict[str, list[float]] = {}
_lock = threading.Lock()


def clean(kind: str, text: str) -> tuple[str, str]:
    """使えない内容は ValueError（文はそのまま画面に出す）。"""
    text = (text or "").strip()
    if kind not in KINDS:
        raise ValueError("種類を選んでください")
    if not text:
        raise ValueError("内容を入力してください")
    if len(text) > MAX_TEXT:
        raise ValueError(f"内容は{MAX_TEXT}文字までです")
    return kind, text


def clean_survey(raw: dict) -> dict:
    """アンケートの答えを確かめて、答えた分だけを返す。使えない答えは ValueError（文はそのまま画面に出す）。"""
    out = {}
    for i, (key, form, title, options, must) in enumerate(QUESTIONS, 1):
        v = raw.get(key)
        if form == "text":
            v = (v or "").strip()
            if len(v) > MAX_TEXT:
                raise ValueError(f"問{i}は{MAX_TEXT}文字までです")
        elif form == "many":
            v = [o for o in options if o in (v or [])]
        elif v is not None and v not in (SCALE if form == "scale" else options):
            raise ValueError(f"問{i}の答えを選び直してください")
        if v:
            out[key] = v
        elif must:
            raise ValueError(f"問{i}に答えてください")
    other = (raw.get("good_other") or "").strip()[:MAX_TEXT]
    if other:  # 「その他」に書いてあれば、選んだものとして扱う
        out["good"] = [o for o in out.get("good", []) if o != OTHER] + [OTHER]
        out["good_other"] = other
    return out


def answer_text(answers: dict, key: str) -> str:
    v = answers.get(key, "")
    if isinstance(v, list):
        return "、".join(f'{o}（{answers["good_other"]}）' if o == OTHER and answers.get("good_other") else o for o in v)
    return str(v)


def send_survey(user: str, raw: dict, with_name: bool = False, version: str = "", now: float | None = None) -> str:
    """アンケートを1件保存して、保存した位置を返す。text は、管理画面で読むための文。"""
    answers = clean_survey(raw)
    text = "\n".join(f"問{i} {q[2]}\n　→ {answer_text(answers, q[0])}{' / 5' if q[1] == 'scale' else ''}"
                     for i, q in enumerate(QUESTIONS, 1) if q[0] in answers)
    return _save(user, SURVEY, text, with_name, version, now, {"answers": answers})


def send(user: str, kind: str, text: str, with_name: bool = False, version: str = "", now: float | None = None) -> str:
    """1件保存して、保存した位置を返す。"""
    return _save(user, *clean(kind, text), with_name, version, now, {})


def _save(user: str, kind: str, text: str, with_name: bool, version: str, now: float | None, extra: dict) -> str:
    now = time.time() if now is None else now
    with _lock:
        recent = [t for t in _sent.get(user, []) if now - t < 24 * 3600]
        if len(recent) >= MAX_PER_DAY:
            raise ValueError(f"1日に送れるのは{MAX_PER_DAY}件までです。時間をおいて、もう一度送ってください")
        _sent[user] = recent + [now]
    at = datetime.fromtimestamp(now, JST)
    path = f"ideas/{at:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.json"
    try:
        storage.put(path, json.dumps({"at": at.isoformat(timespec="seconds"), "kind": kind, "text": text,
                                      "user": user if with_name else "", "version": version, **extra}, ensure_ascii=False),
                    "application/json")
    except Exception:
        with _lock:  # 保存できなかった分は数えない
            if now in _sent.get(user, []):
                _sent[user].remove(now)
        raise
    # この行が Cloud Logging に出ると、管理者にメールが届く（deploy/notify.sh）。書かれた内容と利用者名は、ログに出さない
    print(json.dumps({"severity": "NOTICE", "service": "shogi-web", "event": "idea_received", "kind": kind, "version": version},
                     ensure_ascii=False), flush=True)
    return path


def load_all() -> list[dict]:
    """届いたアイデアの一覧（古い順）。壊れたものは飛ばす。"""
    out = []
    for path in storage.ls("ideas/"):
        try:
            out.append({**json.loads(storage.get(path)), "path": path})
        except Exception:
            continue
    return out


def _check(path: str) -> str:
    if not re.fullmatch(r"ideas/[0-9a-f-]+\.json", path):
        raise ValueError("意見の場所が正しくありません")
    return path


def update(path: str, status: str, memo: str = "") -> None:
    """管理者が、対応の状態と管理用のメモを付ける。本人が書いた内容は変えない。"""
    if status not in STATUS:
        raise ValueError("状態を選んでください")
    raw = storage.get(_check(path))
    if raw is None:
        raise ValueError("この意見は、もうありません")
    storage.put(path, json.dumps({**json.loads(raw), "status": status, "memo": (memo or "").strip()[:MAX_MEMO]}, ensure_ascii=False),
                "application/json")


def delete(path: str) -> None:
    storage.delete(_check(path))


FIELDS = [("at", "日時"), ("version", "バージョン"), ("kind", "種類"), ("user", "利用者名（本人が選んだときだけ）"), ("text", "内容"),
          ("status", "状態"), ("memo", "メモ")]


def cell(value) -> str:
    """表計算ソフトが式として動かさないよう、記号で始まる内容の前に ' を付ける。"""
    s = str(value or "")
    return "'" + s if s.lstrip()[:1] in ("=", "+", "-", "@") else s


def to_csv(rows: list[dict]) -> bytes:
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow([name for _, name in FIELDS] + [q[2] for q in QUESTIONS])  # アンケートは、設問ごとの列にも入れる（集計しやすいように）
    w.writerows([[cell(r.get(k) or (STATUS[0] if k == "status" else "")) for k, _ in FIELDS]
                 + [cell(answer_text(r.get("answers") or {}, q[0])) for q in QUESTIONS] for r in rows])
    return f.getvalue().encode("utf-8-sig")
