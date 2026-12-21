"""解析の精度を、長く読んだ基準値と比べて測る（しきい値や時間の配分を変えたときに使う）。

    python tools/bench_accuracy.py <基準値のJSON...>

基準値は {"moves": [USI], "ref": [{"best", "c": [{"cp", "mate", "m"}]}]}（局面ごと。同じエンジンに、ずっと長く読ませた結果）。
時間ではなく局面数（ノード数）で読ませるので、機械の速さや混み具合で結果が変わらない。Cloud Run の 2 CPU では 1ミリ秒 = 約1100局面。
同じエンジンどうしの比較なので、分かるのは「長く読んだ結果にどれだけ近いか」。将棋の真の正解との差ではない。
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cshogi

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shogi_analyzer import kifu_analysis as ka  # noqa: E402
from shogi_analyzer.usi_engine import ANALYSIS_OPTIONS, UsiEngine, _parse_info, pick_infos  # noqa: E402

PER_MS = 1100


class NodeEngine(UsiEngine):
    """movetime の代わりに、同じ長さに当たる局面数で読む。old なら、2.0.0 より前の値の取り方（最後の行をそのまま使う）。"""
    old = False

    def analyze(self, position, moves=None, byoyomi_ms=400, multipv=1):
        if multipv != self._multipv:
            self._send(f"setoption name MultiPV value {multipv}")
            self._multipv = multipv
        self._send(f"position {position}" + (" moves " + " ".join(moves) if moves else ""))
        self._send(f"go nodes {byoyomi_ms * PER_MS}")
        lines = self._read_until("bestmove", timeout=120)
        bm = lines[-1].split()[1]
        if self.old:
            infos = {}
            for x in lines:
                if x.startswith("info ") and " score " in x and " pv " in x:
                    d = _parse_info(x)
                    infos[d.get("multipv", 1)] = d
        else:
            infos = pick_infos(lines, bm)
        r = self._result("", infos.get(1, {}))
        r.bestmove, r.candidates = bm, [self._result("", infos[k]) for k in sorted(infos)]
        return r


def reference(d):
    return {n: {"best": p["best"], "depth": 0, "cands": [{"cp": c["cp"], "mate": c["mate"], "pv": [c["m"]]} for c in p["c"]]}
            for n, p in enumerate(d["ref"])}


def run(path, name, ms, recheck, old):
    d = json.loads(Path(path).read_text())
    board = cshogi.Board()
    k = ka.Kifu(["", ""], board.sfen(), [])
    for u in d["moves"][:len(d["ref"]) - 1] if not d["over"] else d["moves"]:  # 基準値のある局面まで
        m = board.move_from_usi(u)
        k.moves.append(m)
        board.push(m)
    want = ka.build_rows(k, reference(d))
    eng = NodeEngine("./engine/YaneuraOu", {**ANALYSIS_OPTIONS, "USI_Hash": 256, "Threads": 1,
                                            **({"ConsiderationMode": "false"} if old else {})})
    eng.old, used = old, [0]

    def read(plies, ms_):
        used[0] += len(plies) * ms_
        return ka.read_positions(k, eng, plies, ms_)
    with eng:
        return want, ka.analyze_with(k, ms, read, recheck), used[0]


def score(name, results):
    pairs = [(w, g) for want, got, _ in results for w, g in zip(want, got)]
    n = len(pairs)
    flagged, found = [p for p in pairs if p[0].label], [p for p in pairs if p[1].label]
    both = sum(bool(w.label and g.label) for w, g in pairs)
    print(f"{name:26s} 1手の時間={sum(r[2] for r in results) / n:5.0f}ms 勝率の誤差={sum(abs(w.winrate_sente - g.winrate_sente) for w, g in pairs) / n:.2%} "
          f"下落の誤差={sum(abs(w.winrate_drop - g.winrate_drop) for w, g in pairs) / n:.2%} 判定の一致={sum(w.label == g.label for w, g in pairs) / n:.1%} "
          f"悪手候補: 見つけた={both}/{len(flagged)} 余分={len(found) - both} 最善手の一致={sum(w.best_before_usi == g.best_before_usi for w, g in pairs) / n:.1%} "
          f"好手候補: 見つけた={sum(w.good and g.good for w, g in pairs)}/{sum(w.good for w, _ in pairs)} 余分={sum(g.good and not w.good for w, g in pairs)}（{n}手）", flush=True)


if __name__ == "__main__":
    CONFIGS = [("以前（実際は約0.1秒）", 104, False, True), ("0.4秒", 400, False, False), ("0.4秒 + 確かめ直し", 400, True, False),
               ("1秒 + 確かめ直し", 1000, True, False)]
    pick = [a for a in sys.argv[1:] if a.isdigit()]
    files = [a for a in sys.argv[1:] if not a.isdigit()]
    for i, c in enumerate(CONFIGS):
        if not pick or str(i) in pick:
            with ThreadPoolExecutor(4) as pool:
                score(c[0], list(pool.map(lambda f: run(f, *c), files)))
