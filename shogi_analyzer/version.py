"""アプリのバージョンと更新内容（画面のフッターと、最初の画面の「更新のお知らせ」に出す）。

公開するたびに VERSION・RELEASED・NEWS を書き換え、CHANGELOG.md の先頭にも同じ番号の項目を足す
（tests/test_version_docs.py が、番号がそろっているかを確かめる）。
"""
from __future__ import annotations

VERSION = "1.1.0"
RELEASED = "2026-12-21"
NEWS = [
    "案内役のキャラクターが付きました。答え合わせの結果によって表情が変わります。",
    "自分の悪手候補のうち、印を付けて気づけていた手に花丸が付くようになりました。",
    "「アイデア・感想を送る」から、使ってみた感想や直してほしいところを送れるようになりました。",
]


def label() -> str:
    return f"ふりかえり将棋 v{VERSION}（{RELEASED}）"
