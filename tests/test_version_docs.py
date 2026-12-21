"""バージョンの番号がそろっているか、説明書に書いた関数やファイルが本当にあるかを確かめる。"""
import ast
import re
from pathlib import Path

from shogi_analyzer import version
from tools import make_ai_pack

ROOT = Path(__file__).resolve().parent.parent
MODULES = {"app": "app.py", "trend_job": "shogi_coach/trend.py", "trend": "shogi_analyzer/trend.py",
           **{p.stem: str(p.relative_to(ROOT)) for d in ("shogi_analyzer", "shogi_coach") for p in (ROOT / d).glob("*.py")
              if p.stem not in ("__init__", "trend")}}


def names(path: str) -> set[str]:
    out = set()
    for n in ast.walk(ast.parse((ROOT / path).read_text(encoding="utf-8"))):
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            out.add(n.id)
    return out


def test_changelog_has_current_version():
    first = re.search(r"^## (\S+)（(\S+)）", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert first.groups() == (version.VERSION, version.RELEASED) and version.NEWS


def test_docs_refer_to_existing_functions_and_files():
    known, checked = {m: names(p) for m, p in MODULES.items()}, 0
    for doc in (ROOT / "docs").glob("0*.md"):
        text = doc.read_text(encoding="utf-8")
        for mod, name in re.findall(r"`([a-z_]+)\.([A-Za-z_]+)`", text):
            if mod in known and name != "py":
                assert name in known[mod], f"{doc.name}: {mod}.{name} がありません"
                checked += 1
        for f in re.findall(r"`(test_\w+\.py)`", text):
            assert (ROOT / "tests" / f).is_file(), f"{doc.name}: {f} がありません"
    assert checked > 50


def test_ai_packs_build():
    heads = [body.split("\n")[0] for _, body in make_ai_pack.app_sections()]
    assert len(heads) == 7, "app.py の見出しが変わりました。make_ai_pack.PACKS の番号を直してください"
    for i, word in ((1, "ログイン"), (2, "手番"), (3, "棋譜入力"), (4, "ラベルの印"), (5, "エンジン解析"), (6, "AIエージェント")):
        assert word in heads[i]
    for name in make_ai_pack.PACKS:
        assert "変えてはいけないこと" in make_ai_pack.build(name)
