"""Fake News Detector - Streamlit web app.

Run from the project root:  streamlit run app.py
"""
from __future__ import annotations

import html
import json
import sys
from datetime import datetime
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import config  # noqa: E402
from src.analysis import (  # noqa: E402
    ArticleFetchError, build_report, fetch_article, format_percent, word_highlights, writing_signals,
)
from src.calibrate import load_calibration  # noqa: E402
from src.predict import explain, load_model, predict_news  # noqa: E402

st.set_page_config(page_title="Fake News Detector", page_icon="📰", layout="wide",
                   initial_sidebar_state="collapsed")

EXAMPLES = {
    "Wire-service style": (
        "Central bank holds rates steady as inflation cools",
        "The central bank left its benchmark interest rate unchanged on Wednesday, saying inflation "
        "had eased for a third straight month while hiring remained solid. Policymakers voted 9-1 to "
        "keep the rate in its current range, the bank said in a statement after a two-day meeting. "
        "Officials said they would watch incoming data on wages and consumer spending before deciding "
        "whether further changes were needed later in the year.",
    ),
    "Clickbait style": (
        "BREAKING: Leaked video EXPOSES what the elites are hiding from you",
        "You won't believe what just got leaked! This shocking video shows exactly what the mainstream "
        "media refuses to tell you. Watch it before they take it down! Everyone is sharing this and the "
        "establishment is furious. Wake up, people, this is the truth they never wanted you to see. "
        "Read more and share this everywhere right now before it disappears!",
    ),
}

CSS = """
<style>
#MainMenu, footer, [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stSidebar"],
[data-testid="collapsedControl"] {display: none !important;}
.block-container {padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1180px;}
.topbar {display: flex; align-items: center; justify-content: space-between; gap: 16px;
         padding: 18px 24px; border-radius: 18px; color: #fff; margin-bottom: 18px;
         background: linear-gradient(120deg, #0f172a 0%, #1e3a8a 45%, #4f46e5 100%);
         box-shadow: 0 12px 32px rgba(30,58,138,.25);}
.brand {display: flex; align-items: center; gap: 14px;}
.logo {width: 46px; height: 46px; border-radius: 12px; background: rgba(255,255,255,.14);
       display: grid; place-items: center; font-size: 24px; border: 1px solid rgba(255,255,255,.25);}
.brand h1 {color: #fff; font-size: 1.45rem; margin: 0; padding: 0; line-height: 1.2;}
.brand p {margin: 2px 0 0 0; opacity: .85; font-size: .92rem;}
.badges {display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end;}
.badge {background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.25);
        padding: 5px 12px; border-radius: 999px; font-size: .8rem; white-space: nowrap;}
.card {background: #fff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 18px 20px;
       box-shadow: 0 1px 2px rgba(15,23,42,.04); margin-bottom: 14px;}
.card h3 {font-size: 1rem; margin: 0 0 12px 0; padding: 0; color: #0f172a;}
.verdict-card {border-radius: 16px; padding: 20px 22px; border: 1px solid; margin-bottom: 14px;}
.verdict-card.fake {background: #fef2f2; border-color: #fecaca;}
.verdict-card.real {background: #f0fdf4; border-color: #bbf7d0;}
.v-title {font-size: 1.6rem; font-weight: 800; margin: 0;}
.fake .v-title {color: #b91c1c;} .real .v-title {color: #15803d;}
.v-sub {color: #475569; margin: 4px 0 16px 0; font-size: .95rem;}
.meter {position: relative; height: 12px; border-radius: 999px;
        background: linear-gradient(90deg, #22c55e 0%, #facc15 50%, #ef4444 100%);}
.marker {position: absolute; top: -6px; width: 6px; height: 24px; border-radius: 3px;
         background: #0f172a; box-shadow: 0 0 0 3px #fff;}
.meter-labels {display: flex; justify-content: space-between; font-size: .78rem; color: #64748b; margin-top: 6px;}
.conf {margin-top: 14px; font-size: 1rem;}
.w {display: inline-block; padding: 3px 10px; margin: 0 6px 6px 0; border-radius: 8px; font-size: .85rem;}
.w.f {background: #fee2e2; color: #991b1b;} .w.r {background: #dcfce7; color: #166534;}
.wl {font-size: .85rem; color: #334155; font-weight: 600; margin: 14px 0 6px 0;}
.sig {display: flex; gap: 12px; padding: 10px 0; border-bottom: 1px solid #f1f5f9;}
.sig:last-child {border-bottom: none;}
.sig .ic {width: 26px; height: 26px; border-radius: 8px; display: grid; place-items: center;
          font-size: .85rem; flex: none; font-weight: 700;}
.sig.ok .ic {background: #dcfce7; color: #15803d;} .sig.warn .ic {background: #fef3c7; color: #b45309;}
.sig b {font-size: .92rem; color: #0f172a;} .sig div div {font-size: .84rem; color: #64748b;}
.sig-note {font-size: .78rem; color: #94a3b8; margin-top: 8px;}
.article {line-height: 1.75; font-size: .95rem; color: #1e293b; max-height: 420px; overflow-y: auto;
          white-space: pre-wrap;}
.article .hl {border-radius: 4px; padding: 0 2px;}
.legend {display: flex; gap: 16px; font-size: .8rem; color: #64748b; margin-bottom: 10px;}
.legend span::before {content: ""; display: inline-block; width: 12px; height: 12px; border-radius: 3px;
                      margin-right: 6px; vertical-align: -2px;}
.legend .lf::before {background: rgba(239,68,68,.45);} .legend .lr::before {background: rgba(34,197,94,.45);}
.hist {display: flex; align-items: center; gap: 12px; padding: 10px 0; border-bottom: 1px solid #f1f5f9;}
.hist:last-child {border-bottom: none;}
.pill {font-size: .72rem; font-weight: 700; padding: 3px 9px; border-radius: 999px; flex: none;}
.pill.fake {background: #fee2e2; color: #b91c1c;} .pill.real {background: #dcfce7; color: #15803d;}
.hist .t {flex: 1; color: #0f172a; font-size: .9rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;}
.hist .m {color: #94a3b8; font-size: .78rem; white-space: nowrap;}
.empty {color: #94a3b8; font-size: .9rem; padding: 6px 0;}
.disclaimer {font-size: .82rem; color: #64748b; background: #f8fafc; border: 1px solid #e2e8f0;
             border-radius: 12px; padding: 12px 14px; margin-top: 10px;}
@media (max-width: 760px) {.topbar {flex-direction: column; align-items: flex-start;} .badges {justify-content: flex-start;}}
</style>
"""


@st.cache_resource
def get_model():
    metrics_path = config.MODELS_DIR / "metrics.json"
    if not metrics_path.exists():
        return None, None
    key = json.loads(metrics_path.read_text())["best_model"]
    cal = load_calibration()
    return load_model(key), (cal if cal and cal["model"] == key else None)


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def run_check(title: str, body: str, source_url: str = ""):
    model, cal = get_model()
    try:
        result = predict_news(title, body, model, cal)
    except ValueError as e:
        st.session_state.error = str(e)
        st.session_state.current = None
        return
    check = {
        "time": datetime.now().strftime("%d %b %Y, %H:%M"),
        "title": title, "body": body, "url": source_url, "result": result,
        "signals": writing_signals(title, body),
        "explanation": explain(model, title, body),
        "highlights": word_highlights(model, title, body),
    }
    st.session_state.error = None
    st.session_state.current = check
    st.session_state.history = ([check] + [h for h in st.session_state.history
                                           if (h["title"], h["body"]) != (title, body)])[:10]


def verdict_html(check) -> str:
    r = check["result"]
    fake = r["label_name"] == "FAKE"
    meter = conf = ""
    if r["is_probability"]:
        p = r["fake_probability"]
        meter = (f'<div class="meter"><div class="marker" style="left: calc({p * 100:.1f}% - 3px)"></div></div>'
                 '<div class="meter-labels"><span>REAL-like</span><span>uncertain</span><span>FAKE-like</span></div>')
        conf = f'<div class="conf">Confidence: <b>{format_percent(p if fake else 1 - p)}</b></div>'
    words = ""
    ex = check["explanation"]
    if ex:
        if ex["fake"]:
            words += '<div class="wl">Words pointing to FAKE</div>' + "".join(
                f'<span class="w f">{esc(w)}</span>' for w, _ in ex["fake"])
        if ex["real"]:
            words += '<div class="wl">Words pointing to REAL</div>' + "".join(
                f'<span class="w r">{esc(w)}</span>' for w, _ in ex["real"])
    return (f'<div class="verdict-card {"fake" if fake else "real"}">'
            f'<p class="v-title">{"⚠️ Looks like FAKE news" if fake else "✅ Looks like REAL news"}</p>'
            f'<p class="v-sub">The writing resembles {"fake" if fake else "real"} news articles. '
            f'This is a pattern check, not a fact-check.</p>{meter}{conf}{words}</div>')


def signals_html(signals) -> str:
    rows = "".join(
        f'<div class="sig {s["status"]}"><span class="ic">{"!" if s["status"] == "warn" else "✓"}</span>'
        f'<div><b>{esc(s["label"])}</b><div>{esc(s["detail"])}</div></div></div>' for s in signals)
    warn = sum(s["status"] == "warn" for s in signals)
    return (f'<div class="card"><h3>Writing checks · {warn} of {len(signals)} need attention</h3>{rows}'
            '<div class="sig-note">Simple rule-based checks, shown alongside the verdict.</div></div>')


def highlights_html(pieces) -> str:
    peak = max((abs(w) for _, w in pieces), default=0) or 1
    out = []
    for text, w in pieces:
        strength = abs(w) / peak
        if strength >= 0.2:
            rgb = "239,68,68" if w > 0 else "34,197,94"
            out.append(f'<span class="hl" style="background: rgba({rgb},{0.12 + 0.5 * strength:.2f})">{esc(text)}</span>')
        else:
            out.append(esc(text))
    return "".join(out)


# ------------------------------------------------------------------ page
st.markdown(CSS, unsafe_allow_html=True)
model, _ = get_model()
if model is None:
    st.error("No trained model found. Run `python -m src.train` from the project root first.")
    st.stop()

for k, v in {"title": "", "body": "", "url": "", "history": [], "current": None, "error": None,
             "fill": None}.items():
    st.session_state.setdefault(k, v)
# Text boxes can only be filled before they are drawn, so fills are queued and applied here.
if st.session_state.fill is not None:
    st.session_state.title, st.session_state.body = st.session_state.fill
    st.session_state.fill = None

st.markdown(
    """<div class="topbar"><div class="brand"><div class="logo">📰</div><div>
    <h1>Fake News Detector</h1><p>Check whether a news article reads like real reporting or fake news.</p>
    </div></div><div class="badges"><span class="badge">🔒 Runs on your computer</span>
    <span class="badge">💡 Explains every result</span><span class="badge">🔗 Text or link</span></div></div>""",
    unsafe_allow_html=True,
)

left, right = st.columns([1.35, 1], gap="large")

with left:
    tab_text, tab_link = st.tabs(["✍️  Paste article", "🔗  Check a link"])
    with tab_text:
        ex_cols = st.columns([0.7, 1, 1])
        ex_cols[0].markdown("<div style='padding-top:8px;color:#475569;font-size:.9rem'>Try an example:</div>",
                            unsafe_allow_html=True)
        for col, (name, (t, b)) in zip(ex_cols[1:], EXAMPLES.items()):
            if col.button(name, use_container_width=True):
                st.session_state.title, st.session_state.body, st.session_state.url = t, b, ""
        st.text_input("Headline", key="title", placeholder="e.g. Senate passes new budget bill")
        st.text_area("Article text", key="body", height=230, placeholder="Paste the full article here…")
        n_words = len((st.session_state.title + " " + st.session_state.body).split())
        c1, c2 = st.columns([1, 1])
        c1.caption(f"{n_words} words · full articles give the most reliable results")
        if c2.button("🔍  Analyze article", type="primary", use_container_width=True):
            run_check(st.session_state.title, st.session_state.body, st.session_state.url)
    with tab_link:
        st.text_input("Article link", key="url", placeholder="https://www.example.com/news/story")
        st.caption("The page is downloaded and its headline and article text are analyzed. "
                   "Some sites block automated access; if so, paste the text instead.")
        if st.button("🔗  Read & analyze link", type="primary"):
            if not st.session_state.url.strip():
                st.session_state.error = "Please enter a link."
            else:
                with st.spinner("Reading the article…"):
                    try:
                        t, b = fetch_article(st.session_state.url)
                    except ArticleFetchError as e:
                        st.session_state.error = str(e)
                    else:
                        st.session_state.fill = (t, b)
                        run_check(t, b, st.session_state.url.strip())
                        st.rerun()

    if st.session_state.error:
        st.warning(st.session_state.error)

    check = st.session_state.current
    if check and check["highlights"]:
        st.markdown(
            '<div class="card"><h3>Article with highlights</h3><div class="legend">'
            '<span class="lf">pushes toward FAKE</span><span class="lr">pushes toward REAL</span></div>'
            f'<div class="article">{highlights_html(check["highlights"])}</div></div>',
            unsafe_allow_html=True,
        )

with right:
    check = st.session_state.current
    if check:
        st.markdown(verdict_html(check), unsafe_allow_html=True)
        if check["result"]["warnings"]:
            st.info(check["result"]["warnings"][0])
        st.markdown(signals_html(check["signals"]), unsafe_allow_html=True)
        st.download_button(
            "⬇️  Download report", use_container_width=True,
            data=build_report(check["title"], check["body"], check["result"], check["signals"],
                              check["explanation"], check["url"]),
            file_name=f"news-check-{datetime.now().strftime('%Y%m%d-%H%M')}.txt", mime="text/plain",
        )
    else:
        st.markdown(
            '<div class="card"><h3>How to use</h3><div style="color:#475569;font-size:.92rem;line-height:1.7">'
            "1. Paste a headline and article, or a link to it.<br>"
            "2. Click <b>Analyze</b>.<br>"
            "3. See the verdict, the words that drove it, and the writing checks.</div></div>",
            unsafe_allow_html=True,
        )

    hist = st.session_state.history
    rows = "".join(
        f'<div class="hist"><span class="pill {h["result"]["label_name"].lower()}">{h["result"]["label_name"]}</span>'
        f'<span class="t">{esc(h["title"] or h["body"][:80] or "(untitled)")}</span>'
        f'<span class="m">{esc(h["time"].split(", ")[1])}</span></div>' for h in hist)
    st.markdown(f'<div class="card"><h3>Recent checks</h3>{rows or "<div class=empty>No checks yet.</div>"}</div>',
                unsafe_allow_html=True)
    if hist:
        h1, h2 = st.columns([2, 1])
        pick = h1.selectbox("Open a previous check", range(len(hist)), label_visibility="collapsed",
                            format_func=lambda i: (hist[i]["title"] or hist[i]["body"][:60] or "(untitled)")[:60])
        if h2.button("Open", use_container_width=True):
            st.session_state.current = hist[pick]
            st.session_state.fill = (hist[pick]["title"], hist[pick]["body"])
            st.rerun()
        if st.button("Clear history", type="tertiary"):
            st.session_state.history, st.session_state.current = [], None
            st.rerun()

st.write("")
with st.expander("About this tool"):
    st.markdown(
        """
**How it works.** The article text is cleaned and converted into word and two-word-phrase
features. A machine-learning model trained on thousands of labelled news articles decides whether
the writing is closer to real reporting or to fake news, and how confident it is. Highlighted words
show what drove the decision.

**Writing checks** are simple rules: sensational phrases, ALL-CAPS words, exclamation marks, named
sources, speaking directly to the reader, and length. They are shown alongside the verdict to help
you read the article critically.

**Privacy.** Analysis runs on this computer. Text is not stored or sent anywhere; when you check a
link, only that page is downloaded.

**Limitations.** The model learned from US politics and world news from 2015–2017. It judges
writing style, not facts, so it can be wrong, especially on other topics, recent events, satire,
opinion pieces or other languages.
        """
    )
st.markdown(f'<div class="disclaimer">⚠️ {esc(config.DISCLAIMER)}</div>', unsafe_allow_html=True)
