"""画面の見た目（CSS）と、手順の表示。色は .streamlit/config.toml、押す部品の大きさや囲みはここで決める。

GitHub のデザインシステム Primer の考え方を参考にしている（https://primer.style）:
- 緑の大きなボタンは、その画面でいちばん大事な操作だけに使う（1画面に1つを目安にする）
- ほかの操作は薄い灰色のボタンにする。消す操作は赤い字にして、確認を出す
- ボタンの言葉は短くし、途中で折り返さない
Streamlit の部品は、key="abc" を付けると .st-key-abc という印が付くので、それを目当てに指定する。
"""
from __future__ import annotations

import html

STEPS = ["棋譜を入れる", "印を付ける", "答え合わせ"]

CSS = """<style>
/* どのボタンも指で押しやすい高さにする */
.stButton button,.stFormSubmitButton button,.stDownloadButton button,.stPopover button{min-height:48px;font-weight:600}
.stButton button p,.stFormSubmitButton button p,.stDownloadButton button p{font-weight:600}
.stButton button[kind="primary"],.stFormSubmitButton button[kind="primaryFormSubmit"],.stDownloadButton button[kind="primary"]{min-height:56px}
.stButton button[kind="primary"] p,.stDownloadButton button[kind="primary"] p{font-size:1.1rem}
[role="dialog"] .stButton button{min-height:52px!important}
/* その画面の入口になる、特に大きいボタン */
[class*="st-key-big_"] button{min-height:76px!important}
[class*="st-key-big_"] button p{font-size:1.35rem!important}
/* 消す操作 */
[class*="st-key-danger_"] button:not(:disabled){color:#d1242f;border-color:#d1242f66}
[class*="st-key-danger_"] button:hover:not(:disabled){background:#d1242f;color:#fff}
/* 選ぶ欄は、丸い印だけでなく枠全体を押せるようにする（label::after が枠いっぱいに広がる） */
[class*="st-key-kind_"] [role="radiogroup"],[class*="st-key-pick_"] [role="radiogroup"],.st-key-side_input [role="radiogroup"]{gap:8px}
[class*="st-key-kind_"] [role="radiogroup"]>div,[class*="st-key-pick_"] [role="radiogroup"]>div,.st-key-side_input [role="radiogroup"]>div{position:relative;border:1px solid rgba(128,128,128,.4);border-radius:6px;
padding:11px 16px;box-sizing:border-box;min-height:48px}
[class*="st-key-kind_"] [role="radiogroup"]>div:hover,[class*="st-key-pick_"] [role="radiogroup"]>div:hover,.st-key-side_input [role="radiogroup"]>div:hover{border-color:#1a7f37}
[class*="st-key-kind_"] [data-testid="stRadioOption"],[class*="st-key-pick_"] [data-testid="stRadioOption"],.st-key-side_input [data-testid="stRadioOption"]{position:static!important}
[class*="st-key-kind_"] [data-testid="stRadioOption"]::after,[class*="st-key-pick_"] [data-testid="stRadioOption"]::after,.st-key-side_input [data-testid="stRadioOption"]::after{content:"";position:absolute;inset:0;z-index:1;cursor:pointer}
[class*="st-key-kind_"],[class*="st-key-kind_"] .stRadio,[class*="st-key-kind_"] [role="radiogroup"],[class*="st-key-kind_"] [role="radiogroup"]>div{width:100%}
[class*="st-key-kind_"] [role="radiogroup"]>div[data-selected],[class*="st-key-pick_"] [role="radiogroup"]>div[data-selected],.st-key-side_input [role="radiogroup"]>div[data-selected]{border-color:#1a7f37;box-shadow:inset 0 0 0 1px #1a7f37;background:#1a7f3714}
/* 手送りのボタンは、スマホでも横に並べる */
.st-key-nav [data-testid="stHorizontalBlock"]{flex-wrap:nowrap;gap:8px}
.st-key-nav [data-testid="stColumn"]{min-width:0}
/* 切り替えの見出し */
.stTabs [role="tab"]{min-height:48px;padding-left:12px;padding-right:12px}
.stTabs [role="tab"] p{font-size:1rem;font-weight:600}
/* ログインの欄は、広がりすぎないようにする */
.st-key-auth{max-width:480px;margin:0 auto}
/* 手順 */
.fs-steps{display:flex;gap:8px;list-style:none;margin:0 0 4px!important;padding:0!important}
.fs-steps li{flex:1;display:flex;align-items:center;justify-content:center;gap:8px;min-height:44px;margin:0!important;padding:4px 6px!important;
border:1px solid rgba(128,128,128,.35);border-radius:6px;font-size:.95rem;line-height:1.3}
.fs-steps b{flex:none;display:inline-flex;width:24px;height:24px;border-radius:50%;align-items:center;justify-content:center;
background:rgba(128,128,128,.22);font-size:.8rem}
.fs-steps .now{border-color:#1a7f37;background:#1a7f3714;font-weight:600}
.fs-steps .now b,.fs-steps .done b{background:#1a7f37;color:#fff}
@media (max-width:640px){.st-key-nav kbd,.st-key-nav [data-testid*="hortcut"]{display:none!important}.st-key-nav button{padding:4px 6px}
.fs-steps li{flex-direction:column;gap:2px;font-size:.8rem;padding:6px 2px}h1{font-size:1.7rem!important}}
</style>"""


def steps_html(now: int) -> str:
    """いまどこにいるか（1〜3）。0 なら、どれも始まっていない案内として出す。"""
    out = []
    for i, name in enumerate(STEPS, 1):
        state = "now" if i == now else "done" if i < now else ""
        aria = ' aria-current="step"' if i == now else ""
        out.append(f'<li class="{state}"{aria}><b>{"✓" if state == "done" else i}</b><span>{html.escape(name)}</span></li>')
    return '<ol class="fs-steps">' + "".join(out) + "</ol>"
