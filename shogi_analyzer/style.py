"""画面の見た目（CSS）と、手順の表示。ふだんの色と書体は .streamlit/config.toml、それ以外はここで決める。

色の役割（発案者の指示 2026-12-21。混ぜて使わない）:
- オレンジ・赤: ソフト（将棋エンジンと決まった規則）がするふりかえりと、ふだんの操作
- 青: AI（Gemini）が書いた部分だけ。st.container(key="ai_...") の中が青くなる
- 緑: ダウンロードだけ。st.download_button と report.py のリンク
色だけで伝えず、「AI」などの言葉も必ず添える（色の見え方は人によって違うため）。
いちばん大事なボタンは1画面に1つを目安にし、消す操作は赤い字にして確認を出す。
Streamlit の部品は、key="abc" を付けると .st-key-abc という印が付くので、それを目当てに指定する。
"""
from __future__ import annotations

import html

STEPS = ["棋譜を入れる", "印を付ける", "答え合わせ"]

CSS = """<style>
/* どのボタンも指で押しやすい高さにする */
.stButton button,.stFormSubmitButton button,.stDownloadButton button,.stPopover button{min-height:48px;font-weight:700}
.stButton button p,.stFormSubmitButton button p,.stDownloadButton button p{font-weight:700}
.stButton button[kind="primary"],.stFormSubmitButton button[kind="primaryFormSubmit"],.stDownloadButton button[kind="primary"]{min-height:56px}
.stButton button[kind="primary"] p,.stDownloadButton button[kind="primary"] p{font-size:1.17rem}
[role="dialog"] .stButton button{min-height:52px!important}
/* その画面の入口になる、特に大きいボタン */
[class*="st-key-big_"] button{min-height:76px!important}
[class*="st-key-big_"] button p{font-size:1.35rem!important}
/* 消す操作 */
[class*="st-key-danger_"] button:not(:disabled){color:#b91c1c;border-color:#b91c1c66}
[class*="st-key-danger_"] button:hover:not(:disabled){background:#b91c1c;color:#fff}
/* ダウンロードは緑 */
.stDownloadButton button{border-color:#15803d;color:#15803d;background:transparent}
.stDownloadButton button:hover{border-color:#15803d;color:#fff;background:#15803d}
.stDownloadButton button[kind="primary"]{color:#fff;background:#15803d}
.stDownloadButton button[kind="primary"]:hover{background:#166534}
/* AI（Gemini）の部分は青 */
[class*="st-key-ai_"]{border:2px solid #1d4ed8;border-radius:12px;background:#1d4ed812;padding:14px 16px;box-sizing:border-box}
[class*="st-key-ai_"] .stButton button{border-color:#1d4ed8;background:#1d4ed8;color:#fff}
[class*="st-key-ai_"] .stButton button:hover{background:#1e40af;color:#fff}
.st-key-right_tabs [role="tab"]:nth-of-type(2) p{color:#1d4ed8}
.st-key-right_tabs [role="tab"]:nth-of-type(2) .react-aria-SelectionIndicator{background:#1d4ed8!important}
.stChatInput>div{border:2px solid #1d4ed8!important;background:#1d4ed812!important}
.fs-tag{display:inline-block;border-radius:1em;padding:2px 12px;font-size:.85rem;font-weight:700;color:#fff;margin:0 8px 4px 0}
.fs-tag.soft{background:#c2410c}.fs-tag.ai{background:#1d4ed8}
/* 案内の囲みは、AIの青と間違えないように灰色にする */
.stAlert [data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]){background:rgba(128,128,128,.14);color:inherit}
@media (prefers-color-scheme:dark){.st-key-right_tabs [role="tab"]:nth-of-type(2) p{color:#8ab4ff}.stDownloadButton button:not([kind="primary"]){color:#4ade80}
[class*="st-key-ai_"]{background:#1d4ed826;border-color:#5b8def}}
/* 選ぶ欄は、丸い印だけでなく枠全体を押せるようにする（label::after が枠いっぱいに広がる） */
[class*="st-key-kind_"] [role="radiogroup"],[class*="st-key-pick_"] [role="radiogroup"],.st-key-side_input [role="radiogroup"]{gap:8px}
[class*="st-key-kind_"] [role="radiogroup"]>div,[class*="st-key-pick_"] [role="radiogroup"]>div,.st-key-side_input [role="radiogroup"]>div{position:relative;border:1px solid rgba(128,128,128,.4);border-radius:12px;
padding:11px 16px;box-sizing:border-box;min-height:48px}
[class*="st-key-kind_"] [role="radiogroup"]>div:hover,[class*="st-key-pick_"] [role="radiogroup"]>div:hover,.st-key-side_input [role="radiogroup"]>div:hover{border-color:#c2410c}
[class*="st-key-kind_"] [data-testid="stRadioOption"],[class*="st-key-pick_"] [data-testid="stRadioOption"],.st-key-side_input [data-testid="stRadioOption"]{position:static!important}
[class*="st-key-kind_"] [data-testid="stRadioOption"]::after,[class*="st-key-pick_"] [data-testid="stRadioOption"]::after,.st-key-side_input [data-testid="stRadioOption"]::after{content:"";position:absolute;inset:0;z-index:1;cursor:pointer}
[class*="st-key-kind_"],[class*="st-key-kind_"] .stRadio,[class*="st-key-kind_"] [role="radiogroup"],[class*="st-key-kind_"] [role="radiogroup"]>div{width:100%}
[class*="st-key-kind_"] [role="radiogroup"]>div[data-selected],[class*="st-key-pick_"] [role="radiogroup"]>div[data-selected],.st-key-side_input [role="radiogroup"]>div[data-selected]{border-color:#c2410c;box-shadow:inset 0 0 0 1px #c2410c;background:#c2410c14}
/* 手送りのボタンは、スマホでも横に並べる */
.st-key-nav [data-testid="stHorizontalBlock"]{flex-wrap:nowrap;gap:8px}
.st-key-nav [data-testid="stColumn"]{min-width:0}
/* 切り替えの見出し */
.stTabs [role="tab"]{min-height:48px;padding-left:12px;padding-right:12px}
.stTabs [role="tab"] p{font-size:1rem;font-weight:700}
/* ログインの欄は、広がりすぎないようにする */
.st-key-auth{max-width:480px;margin:0 auto}
/* 手順 */
.fs-steps{display:flex;gap:8px;list-style:none;margin:0 0 4px!important;padding:0!important}
.fs-steps li{flex:1;display:flex;align-items:center;justify-content:center;gap:8px;min-height:44px;margin:0!important;padding:4px 6px!important;
border:1px solid rgba(128,128,128,.35);border-radius:12px;font-size:.95rem;line-height:1.3}
.fs-steps b{flex:none;display:inline-flex;width:24px;height:24px;border-radius:50%;align-items:center;justify-content:center;
background:rgba(128,128,128,.22);font-size:.8rem}
.fs-steps .now{border-color:#c2410c;background:#c2410c14;font-weight:700}
.fs-steps .now b,.fs-steps .done b{background:#c2410c;color:#fff}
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


def legend_html(ai: bool = True) -> str:
    """色の意味の説明。"""
    return ('<div><span class="fs-tag soft">オレンジ: 将棋エンジンと決まった規則</span>'
            + ('<span class="fs-tag ai">青: AI（Gemini）が書いた部分</span>' if ai else "") + "</div>")
