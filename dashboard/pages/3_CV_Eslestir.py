"""CV Eşleştir: CV yükle → en uygun ilanlar, eşleşen ve eksik beceriler."""

import streamlit as st
from filters import JOB_TYPE_LABELS
from match_client import MatchAPIError, match_cv, resolve_api_url
from queries import load_jobs

st.title("CV Eşleştir")
st.markdown(
    "CV'ni yükle; sana en uygun ilanları, **eşleşen** ve **eksik** becerilerinle birlikte "
    "gösterelim. CV'n kaydedilmez, sadece bu istek süresince işlenir."
)

# --- Girdi ----------------------------------------------------------------------
source = st.segmented_control(
    "CV kaynağı", options=["PDF yükle", "Metin yapıştır"], default="PDF yükle"
)
pdf_bytes: bytes | None = None
cv_text = ""
if source == "Metin yapıştır":
    cv_text = st.text_area(
        "CV metni",
        height=180,
        placeholder="Örn. YBS öğrencisiyim; Python, SQL ve Power BI ile veri analizi yaptım…",
    )
else:
    uploaded = st.file_uploader("CV (PDF, en fazla 5 MB)", type=["pdf"])
    if uploaded is not None:
        pdf_bytes = uploaded.getvalue()

try:
    cities = sorted(load_jobs()["city"].dropna().unique())
except Exception:  # veritabanı erişilemezse filtre yine de çalışsın
    cities = []

col1, col2, col3 = st.columns([2, 2, 1])
city = col1.selectbox("Şehir", options=["Tümü", *cities])
job_types = col2.multiselect(
    "İş türü",
    options=list(JOB_TYPE_LABELS),
    format_func=JOB_TYPE_LABELS.get,
    placeholder="Tümü",
)
top_k = col3.number_input("Sonuç", min_value=1, max_value=30, value=10)

ready = bool(pdf_bytes) or len(cv_text.strip()) >= 30
if not st.button("Eşleştir", type="primary", disabled=not ready):
    if not ready:
        st.caption("Başlamak için bir PDF yükle veya en az birkaç cümlelik CV metni yapıştır.")
    st.stop()

# --- Eşleştirme ------------------------------------------------------------------
# API_URL ayarlıysa FastAPI servisi çağrılır; değilse aynı iş mantığı burada çalışır.
request = {
    "pdf_bytes": pdf_bytes,
    "text": cv_text,
    "top_k": int(top_k),
    "city": None if city == "Tümü" else city,
    "job_types": job_types,
}
api_url = resolve_api_url(st.secrets)
with st.spinner("CV'n analiz ediliyor ve ilanlarla karşılaştırılıyor…"):
    try:
        if api_url:
            result = match_cv(api_url, **request)
        else:
            from local_matcher import LocalMatchError, run_local_match

            try:
                result = run_local_match(**request)
            except LocalMatchError as exc:
                raise MatchAPIError(str(exc)) from exc
    except MatchAPIError as exc:
        st.error(str(exc))
        st.stop()

# --- Sonuçlar --------------------------------------------------------------------
cv_skills = result["cv_skills"]
st.subheader("CV'nde bulunan beceriler")
st.markdown(" ".join(f":blue-badge[{s}]" for s in cv_skills) if cv_skills else "—")
if not result["llm_used"]:
    st.caption("Yapay zekâ açıklamaları şu an kullanılamıyor; beceri analizi yine de doğru.")

matches = result["matches"]
st.subheader(f"Sana en uygun {len(matches)} ilan")
if not matches:
    st.info("Bu filtrelerle ilan bulunamadı. Şehir veya iş türü filtresini genişletmeyi dene.")

for i, m in enumerate(matches, 1):
    with st.container(border=True):
        left, right = st.columns([5, 1])
        left.markdown(f"**{i}. [{m['title']}]({m['url']})**")
        left.caption(f"{m['company']} · {m['city']} · {JOB_TYPE_LABELS.get(m['job_type'], '')}")
        right.metric("Uygunluk", f"%{round(m['score'] * 100)}")

        if m["matching_skills"]:
            st.markdown(
                "✅ **Eşleşen:** " + " ".join(f":green-badge[{s}]" for s in m["matching_skills"])
            )
        if m["missing_skills"]:
            st.markdown(
                "📚 **Eksik:** " + " ".join(f":orange-badge[{s}]" for s in m["missing_skills"])
            )
        if m.get("explanation"):
            st.markdown(f"💬 {m['explanation']}")

st.caption(f"Yanıt süresi: {result['elapsed_ms'] / 1000:.1f} sn")
