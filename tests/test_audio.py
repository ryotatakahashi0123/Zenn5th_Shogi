"""音声の権利: 音声ファイルや外部の音声サービスが、公開するものに混じっていないことを確かめる。"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SHIPPED = ["assets", "static", "shogi_analyzer", "shogi_coach", ".streamlit"]  # web.Dockerfile がコピーするフォルダー
AUDIO = {".mp3", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac", ".weba", ".mid", ".midi", ".webm", ".mp4"}


def files():
    return [f for d in SHIPPED for f in (ROOT / d).rglob("*") if f.is_file() and "__pycache__" not in f.parts] + [ROOT / "app.py"]


def test_no_audio_files_or_services():
    assert not [f for f in files() if f.suffix.lower() in AUDIO]
    for f in files():
        if f.suffix in (".py", ".html", ".toml"):
            assert not re.search(r"<audio|new Audio\(|AudioContext|data:audio|st\.audio|texttospeech|voicevox", f.read_text(encoding="utf-8"), re.I), f


@pytest.mark.skipif(not shutil.which("node"), reason="node が無い環境では飛ばす")
@pytest.mark.parametrize("text, want", [
    ("最善手は▲３四飛(24)でした。", "最善手は先手、さんよん ひしゃでした。"), ("△８九飛成", "後手、はちきゅう ひしゃ なり"),
    ("▲同　銀", "先手、どう ぎん"), ("▲４五桂打", "先手、よんごお けい うつ"), ("▲２二成銀", "先手、にいにい なりぎん"),
    ("15手目は勝率が43%下がった", "15 てめは勝率が43パーセント下がった"), ("一手ずつ、同じように", "一手ずつ、同じように")])
def test_moves_are_read_in_shogi_style(text, want):
    html = (ROOT / "assets/talk/index.html").read_text(encoding="utf-8")
    js = html[html.index("  var KANA"):html.index("  function speak(")]
    out = subprocess.run(["node", "-e", f"{js}\nconsole.log(spoken({json.dumps(text)}))"], capture_output=True, text=True, timeout=20)
    assert out.stdout.strip() == want, out.stderr
