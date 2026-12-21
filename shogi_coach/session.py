"""Streamlit から使う、1対局ぶんのコーチとの会話。"""
from __future__ import annotations

import uuid

import cshogi
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from shogi_analyzer import fact_check
from shogi_analyzer.kifu_analysis import Kifu
from .agent import _jlog, root_agent, with_style

APP = "furikaeri_shogi"
_sessions = InMemorySessionService()
_runner = Runner(agent=root_agent, app_name=APP, session_service=_sessions)


class CoachSession:
    def __init__(self, kifu: Kifu, ms: int = 400, runner: Runner | None = None,
                 rows: list[dict] | None = None):
        """rows: 画面側で解析済みの全手解析結果。渡すとエージェントは同じ結果を使う（再解析しない）。"""
        from .tools import summarize_game
        self.runner = runner or _runner
        self.user_id = "web"
        self.session_id = uuid.uuid4().hex
        self.plies = len(kifu.moves)
        self._results: list = []   # この対局で道具が返した結果（回答の検証に使う）
        self._asked: list[str] = []  # 本人の質問文（質問に出てくる手は、回答に出てきてもよい）
        self.unverified: list[str] = []  # 直近の回答で、書き直しても根拠が見つからなかった記述
        state = {"kifu": {"start_sfen": kifu.start_sfen,
                          "moves": [cshogi.move_to_usi(m) for m in kifu.moves]},
                 "ms": ms}
        if rows is not None:
            state.update(game=summarize_game(rows), rows=rows)
            self._results.append(state["game"])
        self.runner.session_service.create_session_sync(
            app_name=self.runner.app_name, user_id=self.user_id, session_id=self.session_id, state=state)

    def set_regret(self, gap: dict) -> None:
        """本人の印とエンジン判定の突き合わせ（shogi_analyzer.regret.compare の結果）を渡す。

        印は会話の途中でも変わるので、質問のたびに呼んで最新にする。
        """
        from .tools import summarize_regret
        self._set_state(regret=summarize_regret(gap))

    def set_history(self, history: dict) -> None:
        """これまでの対局の集計（shogi_analyzer.learn.aggregate の結果。今回の対局は含めない）を渡す。"""
        self._set_state(history=history)

    def _set_state(self, **delta) -> None:
        import asyncio
        from google.adk.events import Event, EventActions
        svc = self.runner.session_service
        s = svc.get_session_sync(app_name=self.runner.app_name, user_id=self.user_id,
                                 session_id=self.session_id)
        asyncio.run(svc.append_event(s, Event(
            author="user", actions=EventActions(state_delta=delta))))

    def ask(self, text: str, on_tool=None, mode: str = "all") -> str:
        """mode: ふりかえりの相手（agent.STYLES）。口調だけが変わる。

        メッセージを送り、最終回答の文章を返す。on_tool(name, args) はツール呼び出しごとに呼ばれる。

        回答に出てくる指し手と数字を、道具の結果と突き合わせる（fact_check）。根拠の無いものがあれば1回だけ書き直させ、
        それでも残ったら、回答の末尾に「確認できていない」と書く。
        """
        self._asked.append(text)
        answer = self._send(text, on_tool, mode)
        problems = self._check(answer)
        first = len(problems)
        if problems:
            try:
                second = self._send(fact_check.retry_prompt(problems), on_tool, mode)
            except Exception:  # 書き直しに失敗しても、最初の回答は出す
                second = ""
            again = self._check(second)
            if second and len(again) < len(problems):
                answer, problems = second, again
        self.unverified = problems
        _jlog(event="fact_check", session=self.session_id, first=first, unverified=len(problems))
        return answer + (fact_check.note(problems) if problems else "")

    def _check(self, answer: str) -> list[str]:
        return fact_check.check(answer, fact_check.collect(self._results, "\n".join(self._asked), self.plies))

    def _send(self, text: str, on_tool, mode: str) -> str:
        msg = types.Content(role="user", parts=[types.Part(text=with_style(text, mode))])
        answer = []
        for ev in self.runner.run(user_id=self.user_id, session_id=self.session_id, new_message=msg):
            for fc in ev.get_function_calls() or []:
                if on_tool:
                    on_tool(fc.name, dict(fc.args or {}))
            self._results += [fr.response for fr in ev.get_function_responses() or []]
            if ev.is_final_response() and ev.content and ev.content.parts:
                answer += [p.text for p in ev.content.parts if getattr(p, "text", None)]
        return "".join(answer).strip()

    def review(self, on_tool=None) -> str:
        return self.ask("この対局をふりかえってください。", on_tool)

    @property
    def state(self) -> dict:
        s = self.runner.session_service.get_session_sync(
            app_name=self.runner.app_name, user_id=self.user_id, session_id=self.session_id)
        return dict(s.state) if s else {}
