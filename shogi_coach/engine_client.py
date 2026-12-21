"""エンジンへの窓口。ENGINE_URL があれば Cloud Run の shogi-engine を IAM 認証付きで呼び、
なければ同じプロセス内でエンジンを動かす（ローカル開発・1サービス構成用）。
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict

import cshogi

from shogi_analyzer.kifu_analysis import Kifu, analyze_with

ENGINE_URL = os.environ.get("ENGINE_URL", "").rstrip("/")
PARALLEL = max(1, int(os.environ.get("ENGINE_PARALLEL", "3")))  # 同時に呼ぶ数。shogi-engine の --max-instances（1台1依頼）に合わせる
BATCH_MS = 8000      # 1回の依頼で読む長さの目安（短いほど進み具合が細かく出て、ほかの利用者も待たされにくい）
RETRY_STATUS = (429, 500, 502, 503, 504)  # 起動中・混雑・入れ替え中。少し待てば通ることが多い
RETRIES = 5


def batches(plies: list[int], ms: int) -> list[list[int]]:
    """局面を、続いた手数の束に分ける（続いた局面を同じエンジンで読むと、前の読みが生きる）。後ろの束から。"""
    size = min(64, max(4, BATCH_MS // max(ms, 1)))
    plies = sorted(set(plies))
    return [plies[i:i + size] for i in range(0, len(plies), size)][::-1]


def _body(kifu: Kifu) -> dict:
    return {"start_sfen": kifu.start_sfen, "moves": [cshogi.move_to_usi(m) for m in kifu.moves]}


class EngineError(RuntimeError):
    pass


class HttpEngineClient:
    """Cloud Run 間の呼び出し。web 側サービスアカウントの ID トークンを付ける。"""

    def __init__(self, url: str):
        import httpx
        self.url = url
        self.http = httpx.Client(base_url=url, timeout=httpx.Timeout(600, connect=10))
        self._token, self._exp = "", 0.0
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(PARALLEL)  # 全利用者で共通。エンジンの台数を超えて依頼しない

    def _auth(self) -> dict:
        if not self.url.startswith("https://"):
            return {}  # ローカルの http://localhost では認証しない
        with self._lock:
            if time.time() > self._exp:
                import google.auth.transport.requests
                import google.oauth2.id_token
                self._token = google.oauth2.id_token.fetch_id_token(
                    google.auth.transport.requests.Request(), self.url)
                self._exp = time.time() + 45 * 60  # IDトークンは1時間有効。余裕をみて更新
        return {"Authorization": f"Bearer {self._token}"}

    def _post(self, path: str, body: dict) -> dict:
        import httpx
        for i in range(RETRIES):
            try:
                with self._slots:
                    r = self.http.post(path, json=body, headers=self._auth())
                if r.status_code not in RETRY_STATUS:
                    break
                error = f"engine {r.status_code}: {r.text[:200]}"
            except httpx.TransportError as e:  # つながらない・途中で切れた
                error = f"engine に接続できません: {type(e).__name__}"
            if i == RETRIES - 1:
                raise EngineError(error)
            time.sleep(min(8, 2 ** i))
        if r.status_code == 400:
            raise ValueError(r.json().get("detail", "入力エラー"))
        if r.status_code >= 300:
            raise EngineError(f"engine {r.status_code}: {r.text[:200]}")
        return r.json()

    def analyze_game(self, kifu: Kifu, ms: int = 400, progress=None, recheck: bool = True) -> dict:
        """全手解析。局面を束に分け、shogi-engine を並列に呼ぶ。progress(読んだ局面の数, 全体, 確かめ直しか) を呼ぶ。"""
        body, stage = _body(kifu), []

        def read(plies, ms_):
            stage.append(ms_)
            done, out, again = 0, {}, len(stage) > 1
            with ThreadPoolExecutor(PARALLEL) as pool:
                jobs = [pool.submit(self._post, "/v1/positions", {**body, "plies": b, "ms": ms_})
                        for b in batches(plies, ms_)]
                try:
                    for j in as_completed(jobs):
                        got = {int(k): v for k, v in j.result()["positions"].items()}  # JSON では手数が文字列になる
                        out.update(got)
                        done += len(got)
                        if progress:
                            progress(done, len(plies), again)
                except Exception:
                    for j in jobs:  # 1つでも失敗したら、残りの束は始めない
                        j.cancel()
                    raise
            return out
        return {"plies": len(kifu.moves), "rows": [asdict(r) for r in analyze_with(kifu, ms, read, recheck)]}

    def deep_dive(self, kifu: Kifu, ply: int) -> dict:
        return self._post("/v1/position", {**_body(kifu), "ply": ply})

    def compare_move(self, kifu: Kifu, ply: int, alt_move_usi: str) -> dict:
        return self._post("/v1/compare", {**_body(kifu), "ply": ply, "alt_move": alt_move_usi})


class LocalEngineClient:
    def __init__(self):
        from shogi_analyzer.usi_engine import ANALYSIS_OPTIONS, UsiEngine
        self.engine = UsiEngine(os.environ.get("ENGINE_PATH", "./engine/YaneuraOu"), {
            **ANALYSIS_OPTIONS, "USI_Hash": 256,
            "Threads": int(os.environ.get("ENGINE_THREADS", "2")),
        })

    def analyze_game(self, kifu: Kifu, ms: int = 400, progress=None, recheck: bool = True) -> dict:
        from shogi_analyzer.kifu_analysis import read_positions
        stage = []

        def read(plies, ms_):
            stage.append(ms_)
            done = [0]

            def tick():
                done[0] += 1
                if progress:
                    progress(done[0], len(plies), len(stage) > 1)
            return read_positions(kifu, self.engine, plies, ms_, tick)
        return {"plies": len(kifu.moves), "rows": [asdict(r) for r in analyze_with(kifu, ms, read, recheck)]}

    def deep_dive(self, kifu: Kifu, ply: int) -> dict:
        from shogi_analyzer import service
        return service.deep_dive(self.engine, kifu, ply)

    def compare_move(self, kifu: Kifu, ply: int, alt_move_usi: str) -> dict:
        from shogi_analyzer import service
        return service.compare_move(self.engine, kifu, ply, alt_move_usi)


_client = None
_client_lock = threading.Lock()


def get_client():
    global _client
    with _client_lock:
        if _client is None:
            _client = HttpEngineClient(ENGINE_URL) if ENGINE_URL else LocalEngineClient()
        return _client
