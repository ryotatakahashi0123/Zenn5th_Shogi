"""アプリのバージョンと更新内容（画面のフッターと、最初の画面の「更新のお知らせ」に出す）。

公開するたびに VERSION・RELEASED・NEWS を書き換え、CHANGELOG.md の先頭にも同じ番号の項目を足す
（tests/test_version_docs.py が、番号がそろっているかを確かめる）。
"""
from __future__ import annotations

VERSION = "2.2.0"
RELEASED = "2026-12-21"
NEWS = [
    "左の欄で、パスワードを変えられます（生年月日でもできます）。",
    "画面の説明を短くしました。",
    "解析が正確になりました。以前の対局もやり直せます。",
    "「対局のまとめ」が出ます。詰みを逃した手も分かります。",
    "AIの文章に、根拠の無い手や数字がないかを自動で確かめます。",
]


def label() -> str:
    return f"ふりかえり将棋 v{VERSION}（{RELEASED}）"
