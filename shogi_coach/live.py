"""再読み込みしても元の画面に戻すための仕組み。

1. ログインの合言葉（トークン）: ブラウザーの Cookie に置く。保存先には、そのハッシュ・利用者名・パスワードの指紋だけを置く。
   ログアウトすると消え、パスワードを変えると使えなくなる。期限は DAYS 日
2. 画面の中身: このプロセスのメモリに、画面ごと（URL の s）に KEEP_SECONDS だけ取っておく。保存先には書かない
   （保存に同意していない棋譜も戻せるように）。サーバーが入れ替わったら消えるので、そのときは保存した対局から開き直す
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import time

from . import auth, storage

COOKIE = "furikaeri_login"
DAYS = 7
KEEP_SECONDS, MAX_KEPT = 60 * 60, 60
# 取っておく値。ほかの値は、画面を開いたときに作り直される
KEYS = ["mode", "src", "marks", "drafts", "revealed", "mark_ply", "ply_keep", "key", "rows", "coach", "chat", "actions", "saved", "job",
        "pipe", "ms", "side", "side_now", "side_stash", "alt_cache", "ext_cache", "talk_mode", "entry", "entry_used", "idea_back",
        "no_save_ok", "auto_review", "home_page"]
_kept: dict[tuple[str, str], tuple[float, dict]] = {}
_lock = threading.Lock()


def _path(token: str) -> str | None:
    if not re.fullmatch(r"\d{10}\.[A-Za-z0-9_-]{40,60}", token or ""):
        return None
    return f"auth/sessions/{token[:10]}-{hashlib.sha256(token.encode()).hexdigest()}.json"


def _mark(rec: dict) -> str:
    return hashlib.sha256(rec["hash"].encode()).hexdigest()[:16]


def issue(user: str, now: float | None = None) -> str:
    """ログインした利用者のトークンを作る。期限の切れたものは、ここで片付ける。"""
    now = time.time() if now is None else now
    for p in storage.ls("auth/sessions/"):
        m = re.fullmatch(r"auth/sessions/(\d{10})-[0-9a-f]{64}\.json", p)
        if m and int(m[1]) < now:
            storage.delete(p)
    token = f"{int(now + DAYS * 86400)}.{secrets.token_urlsafe(32)}"
    storage.put(_path(token), json.dumps({"user": user, "pw": _mark(auth.load_users()[user])}), "application/json")
    return token


def check(token: str, now: float | None = None) -> str | None:
    """正しいトークンなら利用者名。期限切れ・ログアウト済み・パスワードを変えた後なら None。"""
    path = _path(token)
    if not path or int(token[:10]) < (time.time() if now is None else now):
        return None
    raw = storage.get(path)
    if not raw:
        return None
    d = json.loads(raw)
    rec = auth.load_users().get(d["user"])
    return d["user"] if rec and _mark(rec) == d["pw"] else None


def revoke(token: str) -> None:
    if path := _path(token):
        storage.delete(path)


def cookie_js(token: str) -> str:
    """Cookie を書く（空なら消す）。token は issue が作った文字だけなので、そのまま埋め込める。"""
    if token and not _path(token):
        raise ValueError("トークンの形が正しくありません")
    age = DAYS * 86400 if token else 0
    return (f'<script>document.cookie = "{COOKIE}={token}; path=/; max-age={age}; SameSite=Strict" '
            '+ (location.protocol === "https:" ? "; Secure" : "");</script>')


def keep(user: str, screen: str, state) -> None:
    now = time.time()
    snap = {k: state[k] for k in KEYS if k in state}
    with _lock:
        for k in [k for k, (t, _) in _kept.items() if now - t > KEEP_SECONDS]:
            del _kept[k]
        _kept[(user, screen)] = (now, snap)
        while len(_kept) > MAX_KEPT:
            del _kept[min(_kept, key=lambda k: _kept[k][0])]


def restore(user: str, screen: str) -> dict | None:
    with _lock:
        t, snap = _kept.get((user, screen), (0.0, None))
    return dict(snap) if snap is not None and time.time() - t <= KEEP_SECONDS else None


def forget(user: str) -> None:
    """ログアウトしたら、その利用者の画面の中身を捨てる。"""
    with _lock:
        for k in [k for k in _kept if k[0] == user]:
            del _kept[k]
