"""案内役のキャラクター（表情・セリフ・花丸）。エンジンは不要。"""
import inspect

from shogi_analyzer import mascot, regret


def gap(**kw):
    return {k: [{"ply": p} for p in kw.get(k, [])] for k in regret.GROUP_KEYS}


def test_every_group_has_line_and_every_face_has_image():
    assert set(mascot.MOVE_LINES) == set(regret.GROUP_KEYS)
    assert {f for f, _ in mascot.MOVE_LINES.values()} == {"match", "feeling", "data"}
    for face in mascot.FACES:
        assert mascot.image_uri(face).startswith("data:image/")


def test_asking_never_receives_engine_result():
    # 答えを見る前の画面で使うので、解析結果を渡せない形にしておく
    assert list(inspect.signature(mascot.asking).parameters) == ["ply", "mine", "marked", "total"]
    assert mascot.asking(3, True, False, 0)[1] == "この手、どう思った？"
    assert "2件" in mascot.asking(3, True, True, 2)[1]


def test_for_move_and_stamps():
    g = gap(match=[15], data_only=[7, 21], opp_match=[8])
    assert mascot.for_move(g, 15)[0] == "match" and mascot.for_move(g, 7)[0] == "data"
    assert mascot.for_move(g, 1) is None
    assert mascot.stamps(g) == [{"ply": 7, "noticed": False}, {"ply": 15, "noticed": True}, {"ply": 21, "noticed": False}]


def test_html_escapes_and_limits():
    assert "<b>" not in mascot.bubble_html("ask", "<b>x</b>")
    out = mascot.stamps_html([{"ply": i, "noticed": False} for i in range(1, 15)])
    assert out.count("次こそ") == mascot.MAX_STAMPS and "ほか2手" in out


def test_png_is_used_before_svg(tmp_path, monkeypatch):
    monkeypatch.setattr(mascot, "DIR", tmp_path)
    monkeypatch.setattr(mascot, "LOGO", tmp_path / "logo.svg")
    assert mascot.image_uri("ask") == ""  # 絵もロゴも無くても止まらない
    (tmp_path / "logo.svg").write_text("<svg>logo</svg>")
    assert mascot.image_uri("ask") == mascot.embed([tmp_path / "x"])  # 絵が無ければロゴ
    (tmp_path / "ask.svg").write_text("<svg/>")
    assert "svg" in mascot.image_uri("ask")
    (tmp_path / "ask.png").write_bytes(b"x")
    assert "png" in mascot.image_uri("ask")
