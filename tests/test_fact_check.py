"""AIエージェントの文章の検証。エンジンも Gemini も不要。"""
import pytest

from shogi_analyzer import fact_check as fc

GAME = {"plies": 40, "track": ["14 △８六飛 先手52%", "15 ▲６六角 先手21%", "16 △８九飛成 先手20%", "30 ▲７七銀 先手83%"],
        "flagged": [{"ply": 15, "move": "▲６六角", "winrate_drop_for_mover": "31%", "best_move": "▲３四飛"}]}
FACTS = fc.collect([GAME, {"games": 3, "bad_rate_by_phase": {"序盤": 0.125}}], "17手目で▲２二角成なら？", 40)


@pytest.mark.parametrize("text", [
    "### 15手目 ▲６六角（実戦）→ ▲３四飛（最善）", "15手目で先手の勝率は52%から21%に下がりました（下落31%）。", "15手目の後、後手の勝率は79%です。",
    "15手目は3四飛が最善でした。", "これまでの記録では、序盤の悪手候補は12.5%です。", "17手目の▲２二角成は確認していません。",
    "30手目で同銀と取りました。", "100%の自信はなくて大丈夫です。", "一手一手を大切に。飛車と角を活用しましょう。"])
def test_grounded_text_passes(text):
    assert fc.check(text, FACTS) == []


@pytest.mark.parametrize("text, word", [
    ("▲５五角打が有力でした。", "▲５五角"), ("15手目で勝率が43%下がりました。", "15手目の割合「43%」"),
    ("15手目の勝率は83%でした。", "83%"),  # 30手目の数字を、15手目の説明に使っている
    ("55手目が敗着です。", "55手目"), ("全体で64%でした。", "64%"), ("同桂が最善です。", "同桂")])
def test_ungrounded_text_is_found(text, word):
    assert any(word in p for p in fc.check(text, FACTS))


def test_note_limits_and_retry():
    many = [f"割合「{n}%」" for n in range(10)]
    assert "ほか4件" in fc.note(many) and "割合「0%」" in fc.retry_prompt(many)


class Runner:
    """台本の回答を順に返す、ADK の代わり。"""
    app_name = "t"

    def __init__(self, answers):
        from google.adk.sessions import InMemorySessionService
        self.answers, self.asked, self.session_service = list(answers), [], InMemorySessionService()

    def run(self, user_id, session_id, new_message):
        from google.adk.events import Event
        from google.genai import types
        self.asked.append(new_message.parts[0].text)
        yield Event(author="a", content=types.Content(role="user", parts=[types.Part(
            function_response=types.FunctionResponse(name="analyze_game", response=GAME))]))
        yield Event(author="a", content=types.Content(role="model", parts=[types.Part(text=self.answers.pop(0))]))


@pytest.mark.parametrize("answers, calls, ends", [
    (["15手目は▲３四飛が最善。"], 1, "最善。"),
    (["15手目は▲５五角が最善。", "15手目は▲３四飛が最善。"], 2, "▲３四飛が最善。"),
    (["▲５五角が最善。▲４五桂もある。", "▲５五角が最善。"], 2, "指し手「▲５五角」")])
def test_session_rewrites_once_then_warns(answers, calls, ends):
    from shogi_analyzer.kifu_analysis import load_kifu
    from shogi_coach.session import CoachSession
    r = Runner(answers)
    s = CoachSession(load_kifu("sample.kif"), runner=r)
    assert s.ask("ふりかえって").endswith(ends)
    assert len(r.asked) == calls and bool(s.unverified) == ("指し手" in ends)
