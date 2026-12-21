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
KINDS = ["こうしてほしい", "使いにくい・分かりにくい", "動かない・おかしい", "感想"]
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


def send(user: str, kind: str, text: str, with_name: bool = False, version: str = "", now: float | None = None) -> str:
    """1件保存して、保存した位置を返す。"""
    kind, text = clean(kind, text)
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
                                      "user": user if with_name else "", "version": version}, ensure_ascii=False),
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
    w.writerow([name for _, name in FIELDS])
    w.writerows([[cell(r.get(k) or (STATUS[0] if k == "status" else "")) for k, _ in FIELDS] for r in rows])
    return f.getvalue().encode("utf-8-sig")
