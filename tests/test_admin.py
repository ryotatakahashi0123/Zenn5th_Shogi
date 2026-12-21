"""管理画面と、管理者の印。"""
from datetime import date

import pytest

from shogi_coach import auth, ideas, storage
from tests.test_app_pages import app, key  # noqa: F401


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "BUCKET", "")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    auth._fails.clear()
    ideas._sent.clear()


def test_admin_flag_only_from_tool_and_kept():
    auth.register("someone", "password1", "password1", birth=date(2000, 1, 1))
    assert not auth.is_admin("someone") and not auth.is_admin("nobody")
    auth.add_user("boss", "boss-pass", birth=date(2000, 1, 1), admin=True)
    auth.add_user("boss", "boss-pass2")
    assert auth.is_admin("boss")
    with pytest.raises(ValueError):  # 管理者は、生年月日では初期化できない
        auth.reset_password("boss", date(2000, 1, 1), "newpass12", "newpass12")
    with pytest.raises(ValueError):
        auth.change_password("boss", "wrong", "newpass12", "newpass12")
    auth.change_password("boss", "boss-pass2", "newpass12", "newpass12")
    assert auth.login("boss", "newpass12") and auth.is_admin("boss")


def test_idea_status_and_delete(capsys):
    ideas.send("u1", ideas.KINDS[0], "=秘密の内容", with_name=True)
    log = capsys.readouterr().out
    assert "idea_received" in log and "秘密" not in log and "u1" not in log  # 通知用のログに、内容と名前を出さない
    p = ideas.load_all()[0]["path"]
    ideas.update(p, "済み", " 直した ")
    r = ideas.load_all()[0]
    assert (r["status"], r["memo"], r["text"]) == ("済み", "直した", "=秘密の内容") and "'=秘密" in ideas.to_csv([r]).decode("utf-8-sig")
    for bad in ("auth/users.json", "ideas/../auth/users.json"):
        with pytest.raises(ValueError):
            ideas.delete(bad)
        with pytest.raises(ValueError):
            ideas.update(bad, "済み")
    ideas.delete(p)
    assert ideas.load_all() == []


def test_page_is_only_for_admin(app):  # noqa: F811
    ideas.send("u1", ideas.KINDS[0], "字を大きく")
    at = app.run()
    assert not any(b.key == "admin_side" for b in at.button)
    at.session_state["mode"] = "admin"  # 画面を直接開こうとしても、出さない
    at.run()
    assert at.error and not any("字を大きく" in t.value for t in at.text)
    auth.add_user("tester", "tester-pass", admin=True)
    del at.session_state["is_admin"]
    at.session_state["mode"] = "home"
    at.run()
    key(at, "admin_side")
    assert not at.exception and any("字を大きく" in t.value for t in at.text)


def test_change_password_by_birthday():
    auth.register("someone", "password1", "password1", birth=date(2000, 1, 1))
    with pytest.raises(ValueError):
        auth.change_password("someone", "", "newpass12", "newpass12", birth=date(2001, 1, 1))
    auth.change_password("someone", "", "newpass12", "newpass12", birth=date(2000, 1, 1))
    assert auth.login("someone", "newpass12") and auth.has_birth("someone")
    auth.add_user("nobirth", "password1")  # 生年月日が未登録なら、生年月日では変えられない
    with pytest.raises(ValueError):
        auth.change_password("nobirth", "", "newpass12", "newpass12", birth=date(2000, 1, 1))


def test_password_form(app):  # noqa: F811
    auth.add_user("tester", "password1", birth=date(2000, 1, 1))
    at = app.run()
    at.radio(key="pw_by").set_value("いまのパスワード").run()
    for t, v in zip([t for t in at.text_input if t.label in ("いまのパスワード", "もう一度") or t.label.startswith("新しい")][:3],
                    ("password1", "newpass12", "newpass12")):
        t.input(v)
    next(b for b in at.button if b.label == "変える").click()
    at.run()
    assert not at.exception and auth.login("tester", "newpass12")
