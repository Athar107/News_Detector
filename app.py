"""Fake News Detector - Streamlit web app.

Run from the project root:  streamlit run app.py
"""
from __future__ import annotations

import html
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import config  # noqa: E402
from src.analysis import (  # noqa: E402
    ArticleFetchError, build_report, fetch_article, format_percent, predict_many, reliability,
    sentence_effects, split_sentences, word_highlights, writing_signals,
)
from src.calibrate import load_calibration  # noqa: E402
from src.factcheck import (  # noqa: E402
    KEY_HELP_URL, FactCheckError, default_key, fact_check_query, search_fact_checks,
)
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
.rel {border-radius: 16px; padding: 14px 18px; margin-bottom: 14px; border: 1px solid;}
.rel.good {background: #f0f9ff; border-color: #bae6fd;} .rel.caution {background: #fffbeb; border-color: #fde68a;}
.rel.unsupported {background: #f1f5f9; border-color: #cbd5e1;}
.rel b {font-size: .95rem; color: #0f172a;} .rel ul {margin: 6px 0 0 0; padding-left: 18px;}
.rel li {font-size: .86rem; color: #475569; margin: 2px 0;}
.na-card {background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 16px; padding: 20px 22px; margin-bottom: 14px;}
.na-card .v-title {color: #334155;}
.pill.na {background: #e2e8f0; color: #475569;}
.whatif {border-radius: 12px; padding: 12px 16px; margin-top: 8px; font-size: .95rem; border: 1px solid #e2e8f0;}
.whatif.fake {background: #fef2f2;} .whatif.real {background: #f0fdf4;}
.fc {border: 1px solid #e2e8f0; border-radius: 12px; padding: 10px 12px; margin-top: 8px;}
.fc a {color: #0f172a; font-weight: 600; text-decoration: none;} .fc a:hover {text-decoration: underline;}
.fc .meta {color: #64748b; font-size: .8rem; margin-top: 2px;}
.rt {display: inline-block; font-size: .75rem; font-weight: 700; padding: 2px 9px; border-radius: 999px; margin-bottom: 4px;}
.rt.false {background: #fee2e2; color: #991b1b;} .rt.true {background: #dcfce7; color: #166534;}
.rt.mixed {background: #fef3c7; color: #b45309;} .rt.unknown {background: #e2e8f0; color: #475569;}
.q {background: #f1f5f9; border-radius: 8px; padding: 6px 10px; font-style: italic; font-size: .86rem; color: #334155;}
.hint {color: #64748b; font-size: .86rem; margin: -4px 0 8px 0;}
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
        "id": datetime.now().strftime("%H%M%S%f"),
    }
    check["reliability"] = reliability(model, title, body, result, check["signals"])
    st.session_state.error = None
    st.session_state.current = check
    st.session_state.history = ([check] + [h for h in st.session_state.history
                                           if (h["title"], h["body"]) != (title, body)])[:10]


def verdict_html(check) -> str:
    if check["reliability"]["level"] == "unsupported":
        return ('<div class="na-card"><p class="v-title">🌐 No verdict for this text</p>'
                '<p class="v-sub">The model only understands English news, so it does not guess here. '
                'Paste an English version of the article to check it.</p></div>')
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


def reliability_html(rel) -> str:
    icon = {"good": "🟢", "caution": "🟡", "unsupported": "⚪"}[rel["level"]]
    items = "".join(f"<li>{esc(r)}</li>" for r in rel["reasons"])
    return f'<div class="rel {rel["level"]}"><b>{icon} {esc(rel["title"])}</b><ul>{items}</ul></div>'


def verdict_word(check) -> str:
    return "N/A" if check["reliability"]["level"] == "unsupported" else check["result"]["label_name"]


def factcheck_html(results) -> str:
    if not results:
        return ('<div class="hint" style="margin-top:8px">No published fact-checks found for this headline. '
                'That does not mean it is true or false; many stories are never fact-checked.</div>')
    rows = []
    for f in results[:6]:
        meta = " · ".join(x for x in (f["publisher"], f["date"]) if x)
        rating = f'<span class="rt {f["tone"]}">{esc(f["rating"])}</span><br>' if f["rating"] else ""
        rows.append(f'<div class="fc">{rating}<a href="{esc(f["url"])}" target="_blank" rel="noopener">'
                    f'{esc(f["claim"] or f["title"])}</a><div class="meta">{esc(meta)}</div></div>')
    return "".join(rows)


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
             "fill": None, "fc_key": ""}.items():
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

tab_one, tab_many = st.tabs(["🔍  Check an article", "📄  Check many at once"])

with tab_one:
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
        c1.caption(f"{n_words} words · full English articles give the most reliable results")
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
    supported = check is not None and check["reliability"]["level"] != "unsupported"
    if supported and check["highlights"]:
        st.markdown(
            '<div class="card"><h3>Article with highlights</h3><div class="legend">'
            '<span class="lf">pushes toward FAKE</span><span class="lr">pushes toward REAL</span></div>'
            f'<div class="article">{highlights_html(check["highlights"])}</div></div>',
            unsafe_allow_html=True,
        )

    if supported:
        sentences = split_sentences(check["body"])
        if len(sentences) >= 2:
            with st.container(border=True):
                st.markdown("**🧪 Sentence breakdown: what if?**")
                st.markdown('<p class="hint">How much each sentence pushes the result. Untick sentences '
                            'to see what the verdict would be without them.</p>', unsafe_allow_html=True)
                effects = sentence_effects(model, check["title"], sentences)
                peak = max((abs(e) for e in effects), default=0) or 1
                table = pd.DataFrame({
                    "Keep": True,
                    "Leans": ["⚪ neutral" if abs(e) / peak < 0.1 else ("🔴 FAKE" if e > 0 else "🟢 REAL")
                              for e in effects],
                    "Strength": [round(100 * abs(e) / peak) for e in effects],
                    "Sentence": sentences,
                })
                edited = st.data_editor(
                    table, key=f"whatif_{check['id']}", hide_index=True, use_container_width=True,
                    disabled=["Leans", "Strength", "Sentence"],
                    column_config={
                        "Keep": st.column_config.CheckboxColumn("Keep", width="small"),
                        "Leans": st.column_config.TextColumn("Leans", width="small"),
                        "Strength": st.column_config.ProgressColumn("Strength", min_value=0, max_value=100,
                                                                    format="%d", width="small"),
                        "Sentence": st.column_config.TextColumn("Sentence", width="large"),
                    },
                )
                kept = [s for s, k in zip(sentences, edited["Keep"]) if k]
                if len(kept) < len(sentences):
                    _, cal = get_model()
                    if not kept and not check["title"].strip():
                        st.info("Keep at least one sentence to see a result.")
                    else:
                        new = predict_news(check["title"], " ".join(kept), model, cal)
                        old = check["result"]
                        fake = new["label_name"] == "FAKE"
                        conf = ""
                        if new["is_probability"]:
                            p = new["fake_probability"]
                            conf = f" · confidence <b>{format_percent(p if fake else 1 - p)}</b>"
                        change = ("same verdict as before" if new["label_name"] == old["label_name"]
                                  else f"changed from {old['label_name']}")
                        st.markdown(
                            f'<div class="whatif {"fake" if fake else "real"}">Without the '
                            f'{len(sentences) - len(kept)} unticked sentence(s): '
                            f'<b>{"Looks like FAKE" if fake else "Looks like REAL"}</b>{conf} ({change})</div>',
                            unsafe_allow_html=True,
                        )

with right:
    check = st.session_state.current
    if check:
        st.markdown(verdict_html(check), unsafe_allow_html=True)
        st.markdown(reliability_html(check["reliability"]), unsafe_allow_html=True)
        query = fact_check_query(check["title"], check["body"])
        if query:
            with st.container(border=True):
                st.markdown("**🔎 Published fact-checks**")
                st.markdown('<p class="hint">See what professional fact-checkers found about this headline. '
                            'Only the search text below is sent to Google.</p>'
                            f'<div class="q">“{esc(query)}”</div>', unsafe_allow_html=True)
                if "factchecks" in check:
                    st.markdown(factcheck_html(check["factchecks"]), unsafe_allow_html=True)
                else:
                    if st.button("Search fact-checks", key=f"fc_{check['id']}", use_container_width=True):
                        try:
                            with st.spinner("Searching…"):
                                check["factchecks"] = search_fact_checks(
                                    query, st.session_state.fc_key or default_key())
                            check.pop("fc_error", None)
                        except FactCheckError as e:
                            check["fc_error"] = (str(e), e.needs_key)
                        st.rerun()
                    if check.get("fc_error"):
                        st.warning(check["fc_error"][0])
                if check.get("fc_error", ("", False))[1] or not (st.session_state.fc_key or default_key()):
                    with st.expander("Fact-check settings"):
                        st.caption("Searching uses Google's free Fact Check Tools API. Create an API key in "
                                   f"[Google Cloud Console]({KEY_HELP_URL}), enable the Fact Check Tools API "
                                   "for it, and paste it here. It is kept only for this session; to keep it, "
                                   "set the FACTCHECK_API_KEY environment variable.")
                        st.text_input("Google API key", key="fc_key", type="password")
        if check["reliability"]["level"] != "unsupported":
            st.markdown(signals_html(check["signals"]), unsafe_allow_html=True)
        st.download_button(
            "⬇️  Download report", use_container_width=True,
            data=build_report(check["title"], check["body"], check["result"], check["signals"],
                              check["explanation"], check["url"], check["reliability"]),
            file_name=f"news-check-{datetime.now().strftime('%Y%m%d-%H%M')}.txt", mime="text/plain",
        )
    else:
        st.markdown(
            '<div class="card"><h3>How to use</h3><div style="color:#475569;font-size:.92rem;line-height:1.7">'
            "1. Paste a headline and article, or a link to it.<br>"
            "2. Click <b>Analyze</b>.<br>"
            "3. See the verdict, how far to trust it, the words that drove it, and a sentence-by-sentence "
            "breakdown.</div></div>",
            unsafe_allow_html=True,
        )

    hist = st.session_state.history
    rows = "".join(
        f'<div class="hist"><span class="pill {verdict_word(h).lower().replace("/", "")}">{verdict_word(h)}</span>'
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

# ------------------------------------------------------------------ many articles at once
SAMPLE_CSV = pd.DataFrame({
    "title": [EXAMPLES["Wire-service style"][0], EXAMPLES["Clickbait style"][0],
              "Port workers end strike after agreeing pay deal",
              "Doctors HATE this one simple trick that cures diabetes overnight"],
    "text": [EXAMPLES["Wire-service style"][1], EXAMPLES["Clickbait style"][1],
             "Dock workers returned to work on Thursday after union leaders accepted a revised pay offer, "
             "ending a nine-day strike that had disrupted shipping, the port authority said.",
             "Big Pharma does not want you to know this! A miracle remedy cures diabetes in one night. "
             "Share this before it gets banned!"],
}).to_csv(index=False)
TITLE_NAMES = ("title", "headline", "heading")
TEXT_NAMES = ("text", "article", "content", "body", "news", "description")
MAX_ROWS = 2000


def guess_column(columns, names):
    for c in columns:
        if str(c).strip().lower() in names:
            return c
    return None


with tab_many:
    st.markdown('<p class="hint" style="margin-top:4px">Check a whole list of articles or headlines in one go. '
                'Results can be filtered and downloaded as a spreadsheet.</p>', unsafe_allow_html=True)
    source = st.radio("Input", ["Upload a CSV file", "Paste headlines"], horizontal=True,
                      label_visibility="collapsed")
    titles = texts = None
    if source == "Upload a CSV file":
        u1, u2 = st.columns([3, 1])
        upload = u1.file_uploader("CSV file with a headline column and/or an article text column", type=["csv"])
        u2.write("")
        u2.download_button("⬇️  Sample CSV", SAMPLE_CSV, file_name="sample_news.csv", mime="text/csv",
                           use_container_width=True)
        if upload is not None:
            try:
                data = pd.read_csv(upload, dtype=str, keep_default_na=False)
            except UnicodeDecodeError:
                upload.seek(0)
                data = pd.read_csv(upload, dtype=str, keep_default_na=False, encoding="latin-1")
            except Exception as e:  # noqa: BLE001 - any parse error is shown to the user
                data = None
                st.error(f"Could not read that file as CSV: {e}")
            if data is not None:
                cols = list(data.columns)
                none = "(none)"
                g_title, g_text = guess_column(cols, TITLE_NAMES), guess_column(cols, TEXT_NAMES)
                c1, c2 = st.columns(2)
                tcol = c1.selectbox("Headline column", [none] + cols,
                                    index=(cols.index(g_title) + 1) if g_title else 0)
                xcol = c2.selectbox("Article text column", [none] + cols,
                                    index=(cols.index(g_text) + 1) if g_text else 0)
                if tcol == none and xcol == none:
                    st.info("Choose at least one column to check.")
                else:
                    if len(data) > MAX_ROWS:
                        st.caption(f"The file has {len(data):,} rows; the first {MAX_ROWS:,} are checked.")
                        data = data.head(MAX_ROWS)
                    titles = data[tcol].tolist() if tcol != none else [""] * len(data)
                    texts = data[xcol].tolist() if xcol != none else [""] * len(data)
    else:
        pasted = st.text_area("Headlines, one per line", height=180,
                              placeholder="Senate passes new budget bill\nSHOCKING: what they don't want you to know")
        lines = [ln.strip() for ln in pasted.splitlines() if ln.strip()][:MAX_ROWS]
        if lines:
            titles, texts = lines, [""] * len(lines)
            st.caption("Headlines alone are short, so results are marked *Caution*. Full articles work best.")

    if titles is not None and st.button(f"▶️  Check {len(titles):,} item{'s' if len(titles) != 1 else ''}",
                                        type="primary"):
        _, cal = get_model()
        with st.spinner("Checking…"):
            res = predict_many(model, cal, titles, texts)
        st.session_state.batch = pd.DataFrame({
            "Headline": [t if t else (x[:90] + ("…" if len(x) > 90 else "")) for t, x in zip(titles, texts)],
            "Verdict": [r["label_name"] or "N/A" for r in res],
            "Confidence": ["—" if r["confidence"] is None else format_percent(r["confidence"]) for r in res],
            "FAKE-likeness": [None if r["fake_probability"] is None else round(100 * r["fake_probability"])
                              for r in res],
            "Reliability": [r["reliability"] for r in res],
            "Note": [r["note"] for r in res],
        })

    batch = st.session_state.get("batch")
    if batch is not None:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Checked", f"{len(batch):,}")
        m2.metric("🔴 FAKE-like", f"{(batch['Verdict'] == 'FAKE').sum():,}")
        m3.metric("🟢 REAL-like", f"{(batch['Verdict'] == 'REAL').sum():,}")
        m4.metric("🟡 Use with caution", f"{(batch['Reliability'] != 'Good').sum():,}")
        show = st.segmented_control("Show", ["All", "FAKE-like", "REAL-like", "Needs caution"], default="All",
                                    label_visibility="collapsed")
        view = batch
        if show == "FAKE-like":
            view = batch[batch["Verdict"] == "FAKE"]
        elif show == "REAL-like":
            view = batch[batch["Verdict"] == "REAL"]
        elif show == "Needs caution":
            view = batch[batch["Reliability"] != "Good"]
        st.dataframe(
            view, hide_index=True, use_container_width=True,
            column_config={
                "Headline": st.column_config.TextColumn(width="large"),
                "FAKE-likeness": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%"),
                "Note": st.column_config.TextColumn(width="medium"),
            },
        )
        st.download_button("⬇️  Download results (CSV)", batch.to_csv(index=False),
                           file_name=f"news-check-results-{datetime.now().strftime('%Y%m%d-%H%M')}.csv",
                           mime="text/csv")

st.write("")
with st.expander("About this tool"):
    st.markdown(
        """
**How it works.** The article text is cleaned and converted into word and two-word-phrase
features. A machine-learning model trained on thousands of labelled news articles decides whether
the writing is closer to real reporting or to fake news, and how confident it is. Highlighted words
show what drove the decision.

**Reliability check.** Every result says how far it can be trusted. Text that is not English gets
no verdict, and short texts, unfamiliar topics, unsure results and opinion-style posts are marked
*use with caution*.

**Sentence breakdown.** Shows how much each sentence pushes the result, and lets you untick
sentences to see how the verdict would change without them.

**Published fact-checks.** Searches what professional fact-checkers published about the headline,
using Google's Fact Check Tools API (needs a free API key). Only the headline is sent, and only when
you click Search.

**Writing checks** are simple rules: sensational phrases, ALL-CAPS words, exclamation marks, named
sources, speaking directly to the reader, and length. They are shown alongside the verdict to help
you read the article critically.

**Privacy.** Analysis runs on this computer. Text is not stored or sent anywhere; when you check a
link, only that page is downloaded. Fact-check search sends only the headline to Google, and only
when you click Search.

**Limitations.** The model learned from US politics and world news from 2015–2017. It judges
writing style, not facts, so it can be wrong, especially on other topics, recent events, satire,
opinion pieces or other languages.
        """
    )
st.markdown(f'<div class="disclaimer">⚠️ {esc(config.DISCLAIMER)}</div>', unsafe_allow_html=True)
