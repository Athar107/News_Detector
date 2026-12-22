"""Fake News Detector - Streamlit app (single page).

Run from the project root:  streamlit run app.py
The best model (chosen on validation data during training) is used automatically.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import config  # noqa: E402
from src.calibrate import load_calibration  # noqa: E402
from src.predict import available_models, explain, load_model, predict_news  # noqa: E402

st.set_page_config(page_title="Fake News Detector", page_icon="📰", layout="centered",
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
.block-container {padding-top: 2rem; max-width: 820px;}
.hero {background: linear-gradient(135deg, #1e3a8a 0%, #4f46e5 55%, #7c3aed 100%);
       color: #fff; border-radius: 20px; padding: 28px 30px; margin-bottom: 22px;
       box-shadow: 0 10px 30px rgba(79,70,229,.25);}
.hero h1 {color: #fff; font-size: 2.1rem; margin: 0 0 6px 0; padding: 0;}
.hero p {margin: 0; opacity: .92; font-size: 1.02rem;}
.chips {margin-top: 14px; display: flex; gap: 8px; flex-wrap: wrap;}
.chip {background: rgba(255,255,255,.16); border: 1px solid rgba(255,255,255,.28);
       padding: 4px 11px; border-radius: 999px; font-size: .82rem;}
.result {border-radius: 18px; padding: 22px 24px; margin-top: 18px; border: 1px solid;}
.result.fake {background: #fef2f2; border-color: #fecaca;}
.result.real {background: #f0fdf4; border-color: #bbf7d0;}
.verdict {font-size: 1.7rem; font-weight: 800; margin: 0;}
.fake .verdict {color: #b91c1c;} .real .verdict {color: #15803d;}
.sub {color: #475569; margin: 4px 0 16px 0;}
.meter {position: relative; height: 14px; border-radius: 999px;
        background: linear-gradient(90deg, #22c55e 0%, #facc15 50%, #ef4444 100%);}
.marker {position: absolute; top: -5px; width: 6px; height: 24px; border-radius: 3px;
         background: #0f172a; box-shadow: 0 0 0 3px #fff;}
.meter-labels {display: flex; justify-content: space-between; font-size: .8rem;
               color: #64748b; margin-top: 6px;}
.conf {font-size: 1.05rem; margin-top: 14px;}
.words h4 {margin: 18px 0 8px 0; font-size: .95rem; color: #334155;}
.w {display: inline-block; padding: 3px 10px; margin: 0 6px 6px 0; border-radius: 8px;
    font-size: .86rem; font-family: ui-monospace, monospace;}
.w.f {background: #fee2e2; color: #991b1b;} .w.r {background: #dcfce7; color: #166534;}
.disclaimer {font-size: .84rem; color: #64748b; background: #f8fafc; border: 1px solid #e2e8f0;
             border-radius: 12px; padding: 12px 14px; margin-top: 22px;}
</style>
"""


@st.cache_data
def load_metrics():
    path = config.MODELS_DIR / "metrics.json"
    return json.loads(path.read_text()) if path.exists() else None


@st.cache_resource
def get_model(key: str):
    return load_model(key)


def pct(p: float) -> str:
    if p >= 0.999:
        return ">99.9%"
    if p <= 0.001:
        return "<0.1%"
    return f"{p:.1%}"


def word_chips(words, cls) -> str:
    return "".join(f'<span class="w {cls}">{html.escape(w)}</span>' for w, _ in words)


st.markdown(CSS, unsafe_allow_html=True)
metrics = load_metrics()
if metrics is None:
    st.error("No trained model found. Run `python -m src.train` from the project root first.")
    st.stop()

best = metrics["best_model"]
best_info = metrics["models"][best]
st.markdown(
    f"""<div class="hero"><h1>📰 Fake News Detector</h1>
    <p>Paste a news headline and article. The model checks whether the writing looks more like
    the real or the fake news it learned from.</p>
    <div class="chips"><span class="chip">Model: {html.escape(best_info['display_name'])}</span>
    <span class="chip">Test accuracy {best_info['test']['accuracy']:.1%}</span>
    <span class="chip">F1 (fake) {best_info['test']['f1_fake']:.1%}</span>
    <span class="chip">{metrics['dataset']['cleaning_log']['rows_out']:,} training articles</span></div>
    </div>""",
    unsafe_allow_html=True,
)

for key in ("title", "body"):
    st.session_state.setdefault(key, "")

cols = st.columns([0.8] + [1.2] * len(EXAMPLES))
cols[0].markdown("<div style='padding-top:8px;font-weight:600'>Try an example:</div>", unsafe_allow_html=True)
for col, (name, (t, b)) in zip(cols[1:], EXAMPLES.items()):
    if col.button(name, use_container_width=True):
        st.session_state.title, st.session_state.body = t, b

st.text_input("Headline", key="title", placeholder="e.g. Senate passes new budget bill")
st.text_area("Article text", key="body", height=220, placeholder="Paste the article here…")
words = len((st.session_state.title + " " + st.session_state.body).split())
st.caption(f"{words} words · longer articles give more reliable results")

with st.expander("Advanced: compare with another model"):
    others = {k: v for k, v in available_models().items()}
    choice = st.selectbox(
        "Model", list(others), index=list(others).index(best) if best in others else 0,
        format_func=lambda k: others[k] + (" (recommended: best on validation)" if k == best else ""),
    )

analyze = st.button("🔍  Analyze article", type="primary", use_container_width=True)

if analyze:
    title, body = st.session_state.title, st.session_state.body
    try:
        if choice == best:
            model = get_model(best)
            cal = load_calibration()
            r = predict_news(title, body, model, cal if cal and cal["model"] == best else None)
        else:
            model = get_model(choice)
            r = predict_news(title, body, model)
    except ValueError as e:
        st.warning(str(e))
    else:
        fake = r["label"] == config.LABEL_FAKE
        verdict = "Looks like FAKE news" if fake else "Looks like REAL news"
        meter, conf = "", ""
        if r["is_probability"]:
            p = r["fake_probability"]
            left = min(max(p, 0.0), 1.0) * 100
            meter = (f'<div class="meter"><div class="marker" style="left: calc({left:.1f}% - 3px)"></div></div>'
                     '<div class="meter-labels"><span>REAL-like</span><span>uncertain</span><span>FAKE-like</span></div>')
            sure = p if fake else 1 - p
            conf = (f'<div class="conf">Model confidence: <b>{pct(sure)}</b> '
                    f'{"FAKE" if fake else "REAL"}-like</div>')
        elif r["decision_score"] is not None:
            conf = (f'<div class="conf">Decision score: <b>{r["decision_score"]:+.2f}</b> '
                    '(positive = FAKE-like). This model gives no probability.</div>')
        ex = explain(model, title, body)
        words_html = ""
        if ex and (ex["fake"] or ex["real"]):
            words_html = '<div class="words">'
            if ex["fake"]:
                words_html += "<h4>Words pushing toward FAKE</h4>" + word_chips(ex["fake"], "f")
            if ex["real"]:
                words_html += "<h4>Words pushing toward REAL</h4>" + word_chips(ex["real"], "r")
            words_html += "</div>"
        st.markdown(
            f"""<div class="result {'fake' if fake else 'real'}">
            <p class="verdict">{'⚠️' if fake else '✅'} {verdict}</p>
            <p class="sub">The writing resembles {'fake' if fake else 'real'} articles in the training data.
            This is a pattern match, not a fact-check.</p>
            {meter}{conf}{words_html}</div>""",
            unsafe_allow_html=True,
        )
        for w in r["warnings"]:
            st.info(w)

with st.expander("How does this work?"):
    st.markdown(
        f"""
- The text is cleaned, then turned into **TF-IDF** word and two-word-phrase features.
- **{best_info['display_name']}** was picked automatically as the best of
  {len(metrics['models'])} models on validation data, then tested once on
  {metrics['dataset']['split_sizes']['test']:,} unseen articles.
- The confidence percentage is calibrated on validation data, so 90% means the model is right
  about 9 times in 10 *on articles like the training data*.
- Training data: the ISOT dataset of US politics and world news, 2015–2017. REAL articles come
  from Reuters, FAKE ones from sites flagged as unreliable. The model therefore learns writing
  **style**, and it can be wrong on other topics, newer news or other languages.
        """
    )

st.markdown(f'<div class="disclaimer">⚠️ {html.escape(config.DISCLAIMER)}</div>', unsafe_allow_html=True)
