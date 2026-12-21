"""再読み込みで元の画面に戻る仕組みと、ページ分け。"""
from datetime import date

import pytest

from shogi_coach import auth, live, storage
from tests.test_app_pages import KIF, app, key  # noqa: F401


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "BUCKET", "")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    auth._fails.clear()
    live._kept.clear()


def test_token_lifecycle():
    auth.add_user("aa", "password1", birth=date(2000, 1, 1))
    t = live.issue("aa", now=1_800_000_000)
    assert live.check(t, now=1_800_000_100) == "aa"
    assert live.check(t, now=1_800_000_000 + live.DAYS * 86400 + 1) is None
    assert t not in "".join(storage.ls("auth/")) and live.check("x") is None and live.check(t[:-1] + "!", now=1_800_000_100) is None
    other = live.issue("aa", now=1_800_000_000)
    live.revoke(other)
    assert live.check(other, now=1_800_000_100) is None and live.check(t, now=1_800_000_100) == "aa"
    auth.add_user("aa", "password2")  # パスワードを変えたら、前のトークンは使えない
    assert live.check(t, now=1_800_000_100) is None
    live.issue("aa", now=1_900_000_000)
    assert len(storage.ls("auth/sessions/")) == 1  # 期限切れは片付ける
    with pytest.raises(ValueError):
        live.cookie_js('"</script>')


def test_screen_is_private_and_limited(monkeypatch):
    live.keep("aa", "s1", {"mode": "input", "other": 1})
    assert live.restore("aa", "s1") == {"mode": "input"} and live.restore("bb", "s1") is None
    monkeypatch.setattr(live, "MAX_KEPT", 2)
    live.keep("aa", "s2", {})
    live.keep("aa", "s3", {})
    assert len(live._kept) == 2
    live.forget("aa")
    assert live.restore("aa", "s3") is None


def test_reload_returns_to_same_screen(app):  # noqa: F811
    from streamlit.testing.v1 import AppTest
    from tests.test_app_pages import ROOT
    at = app.run()
    key(at, "big_start")
    sid = at.session_state["screen"]
    again = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    again.session_state["user"] = "tester"
    again.query_params["s"] = sid
    again.run()
    assert not again.exception and again.session_state["mode"] == "input"


@pytest.mark.parametrize("n, pages", [(20, 0), (21, 2), (45, 3)])
def test_saved_games_are_paged(app, n, pages):  # noqa: F811
    for i in range(n):
        storage.save_json("tester", f"20261221-{i:012x}", "summary", {"label": f"対局{i}", "plies": 1})
    at = app.run()
    opens = lambda: [b for b in at.button if (b.key or "").startswith("open_")]
    assert not at.exception and len(opens()) == 20
    assert sum((b.key or "").startswith("home_page_") for b in at.button) == pages
    if pages:
        key(at, f"home_page_{pages}")
        assert len(opens()) == n - 20 * (pages - 1) and not at.exception
