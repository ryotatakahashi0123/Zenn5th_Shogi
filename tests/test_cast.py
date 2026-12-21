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


def test_logo_is_used_until_hand_drawn_picture_is_placed(tmp_path, monkeypatch):
    # AIが作った仮の絵は外した（v1.3.1）。絵が無いあいだは4人ともロゴ
    assert all("svg" in cast.image_uri(who, "smile") for who in cast.CAST)
    assert len({cast.image_uri(who, "smile") for who in cast.CAST}) == 1
    monkeypatch.setattr(cast, "DIR", tmp_path)
    assert cast.image_uri("girl", "happy") == cast.image_uri("boy", "smile")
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


def bad(ply, drop, **kw):
    return item(ply, drop, label="悪手", move_jp="６六角(88)", **kw)


BAD_GAP = dict(match=[bad(15, 0.5, tags=["読み抜け"])], data_only=[bad(7, 0.06), bad(9, 0.3), bad(21, 0.2)])


def test_names_and_modes():
    assert [c["name"] for c in cast.CAST.values()] == ["A先生", "Bさん", "Cちゃん", "Dくん"]
    g = gap(**BAD_GAP)
    assert {s["who"] for s in cast.talk("teacher", g, True)} == {"teacher_f"}
    assert {s["who"] for s in cast.talk("praise", g, True)} == {"girl", "boy"}
    assert cast.talk("知らない", g, True) == cast.overall_talk(g, True)


def test_teacher_takes_worst_moves_in_order():
    lines = cast.teacher_talk(gap(**BAD_GAP), True)
    assert [s["ply"] for s in lines if s["ply"]] == [15, 9, 21]  # 下落の大きい順に3手まで
    text = " ".join(s["text"] for s in lines)
    assert "悪手候補は4手" in text and "1手は、答えを見る前に" in text and "ほかの悪手候補1手" in text and "読み抜け" in text


def test_praise_does_not_hide_bad_move():
    lines = cast.praise_talk(gap(**BAD_GAP), True, best=6)
    text = " ".join(s["text"] for s in lines)
    assert "6手" in text and "15手目に、自分で気づけた" in text
    assert "9手目は、勝率が30%下がった" in text


@pytest.mark.parametrize("mode", list(cast.MODES))
@pytest.mark.parametrize("marked", [True, False])
def test_modes_work_without_any_result(mode, marked):
    lines = cast.talk(mode, gap(), marked)
    assert lines and cast.payload(lines)["lines"]
    if not marked:  # 印を付けていない人に、印を付けたとは言わない
        assert "印を付けたんだね" not in " ".join(s["text"] for s in lines)


def test_ai_style_keeps_rules():
    from shogi_coach.agent import STYLES, with_style
    assert set(STYLES) == set(cast.MODES)
    assert with_style("依頼", "all") == "依頼" == with_style("依頼", "知らない")
    for m in ("teacher", "praise"):
        out = with_style("依頼", m)
        assert out.startswith("依頼\n") and "絶対に守ること" in out
