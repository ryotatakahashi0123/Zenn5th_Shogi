"""感想戦の会話・思考時間の表示・手順の表示。エンジンは不要。"""
import json

import pytest

from shogi_analyzer import cast, regret, style, thinking


def item(ply, drop=0.12, **kw):
    return {"ply": ply, "side": "▲", "winrate_drop": drop, "best_before_jp": "３四飛(24)", "tags": [], **kw}


def gap(**kw):
    return {k: kw.get(k, []) for k in regret.GROUP_KEYS}


def test_all_images_exist():
    for who in cast.CAST:
        for face in cast.FACES:
            assert cast.image_uri(who, face).startswith("data:image/")


def test_single_picture_is_used_when_face_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(cast, "DIR", tmp_path)
    assert cast.image_uri("girl", "happy") == ""
    (tmp_path / "girl.png").write_bytes(b"x")
    assert "png" in cast.image_uri("girl", "happy")


def test_overall_uses_only_given_numbers_and_worst_move():
    lines = cast.overall_talk(gap(match=[item(15, 0.12), item(31, 0.434, tags=["読み抜け"])], data_only=[item(7, 0.08)]), True)
    text = " ".join(s["text"] for s in lines)
    assert "31手目" in text and "43%" in text and "15手目" not in text and "読み抜け" in text
    assert "7手目" in text and "▲３四飛(24)" in text
    assert {s["ply"] for s in lines} == {0, 31, 7}
    assert {s["who"] for s in lines} == set(cast.CAST)


@pytest.mark.parametrize("g, marked, word", [
    (gap(), True, "悪手候補も"), (gap(), False, "印を付けずに"),
    (gap(feeling_only=[item(9, 0.01)]), True, "悪手候補に入っていません"), (gap(good_match=[item(11)]), True, "最善手と同じ"),
    (gap(good_feeling_only=[item(17)]), True, "2つの手を見比べて"),
])
def test_overall_cases(g, marked, word):
    assert word in " ".join(s["text"] for s in cast.overall_talk(g, marked))


def test_every_group_has_move_talk():
    for k in regret.GROUP_KEYS:
        assert [s["who"].startswith("teacher") for s in cast.move_talk(gap(**{k: [item(3)]}), 3)] == [False, True]
    assert cast.move_talk(gap(match=[item(3)]), 4) == []


def test_payload_is_json_and_has_no_duplicate_image():
    p = cast.payload(cast.welcome() * 2)
    json.dumps(p)
    assert len(p["images"]) == 4 and p["lines"][0]["name"]


def test_thinking():
    assert [thinking.clean(v) for v in (None, 0, -5, 50, 400, 9999)] == [0, 0, 0, 100, 400, 3000]
    assert thinking.label(400) == "ふつう（1手 0.4秒）" and thinking.label(0) == "解析しない"
    assert "700" not in thinking.label(700) and "0.7秒" in thinking.label(700)


def test_steps():
    out = style.steps_html(2)
    assert out.count("aria-current") == 1 and out.count("✓") == 1
