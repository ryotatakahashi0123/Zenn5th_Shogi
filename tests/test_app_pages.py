"""画面が開くことの確認（Streamlit の AppTest）。エンジンも Gemini も呼ばない。"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from shogi_analyzer import version
from shogi_coach import ideas, storage

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "BUCKET", "")
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    ideas._sent.clear()
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.session_state["user"] = "tester"
    return at


def click(at, label):
    next(b for b in at.button if b.label == label).click()
    return at.run()


def test_login_page_shows_version():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert any(version.label() in c.value for c in at.caption)


def test_home_idea_and_back(app):
    at = app.run()
    assert not at.exception
    click(at, "アイデア・感想を送る")
    click(at, "送る")  # 空のままでは送れない
    assert at.error and not ideas.load_all()
    at.text_area[0].input("ボタンを大きくしてほしい")
    click(at, "送る")
    assert not at.exception and not at.error
    assert ideas.load_all()[0]["text"] == "ボタンを大きくしてほしい"
    assert at.text_area[0].value == ""
    click(at, "◀ 元の画面に戻る")
    assert at.session_state["mode"] == "home"
