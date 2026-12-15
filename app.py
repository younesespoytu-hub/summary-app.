import io
import os
import re

import anthropic
import streamlit as st
from fpdf import FPDF
from pypdf import PdfReader

MODEL = "claude-sonnet-5-5"
# الخط يمكن وضعه بجانب app.py أو داخل مجلد fonts
FONT_PATH = next(
    (p for p in ["Amiri-Regular.ttf", "fonts/Amiri-Regular.ttf"] if os.path.exists(p)),
    "Amiri-Regular.ttf",
)
MAX_CHARS = 60000

LANGS = {"بدون ترجمة": None, "العربية": "Arabic", "English": "English", "Français": "French"}
LENGTHS = {
    "قصير": "about 5 sentences",
    "متوسط": "2 to 3 short paragraphs",
    "مفصّل": "5 to 6 paragraphs",
}


def get_client():
    key = None
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY")
    except Exception:
        pass
    key = key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        st.error("مفتاح ANTHROPIC_API_KEY غير موجود. راجع خطوات الإعداد.")
        st.stop()
    return anthropic.Anthropic(api_key=key)


def ask(client, prompt):
    resp = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )
    text = resp.content[0].text
    return re.sub(r"[*#`]", "", text).strip()


def is_arabic(text):
    return bool(re.search(r"[\u0600-\u06FF]", text))


def read_source(uploaded, pasted):
    if uploaded is not None:
        if uploaded.name.lower().endswith(".pdf"):
            reader = PdfReader(uploaded)
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        return uploaded.getvalue().decode("utf-8", errors="ignore")
    return pasted


def build_pdf(title, sections, images):
    pdf = FPDF()
    pdf.set_auto_page_break(True, 15)
    pdf.add_font("Main", "", FONT_PATH)
    pdf.add_page()

    def write(text, size):
        rtl = is_arabic(text)
        pdf.set_text_shaping(True, direction="rtl" if rtl else "ltr")
        pdf.set_font("Main", size=size)
        pdf.multi_cell(
            0, size * 0.55, text,
            align="R" if rtl else "L",
            new_x="LMARGIN", new_y="NEXT",
        )

    write(title, 20)
    pdf.ln(4)
    for heading, body in sections:
        write(heading, 16)
        pdf.ln(2)
        for para in body.split("\n"):
            if para.strip():
                write(para.strip(), 13)
                pdf.ln(1)
        pdf.ln(4)

    for img in images:
        pdf.image(io.BytesIO(img.getvalue()), x=45, w=120)
        pdf.ln(5)

    return bytes(pdf.output())


st.set_page_config(page_title="مُلخِّص PDF", page_icon="📝")
st.title("📝 مُلخِّص ← PDF")

title = st.text_input("عنوان الملخص", "الملخص")
src = st.file_uploader("ارفع ملفاً (PDF أو TXT)", type=["pdf", "txt"])
pasted = st.text_area("أو الصق النص هنا", height=180)
length = st.radio("طول الملخص", list(LENGTHS), index=1, horizontal=True)
lang = st.selectbox("الترجمة (اختيارية)", list(LANGS))
images = st.file_uploader(
    "صور مرفقة (اختياري)", type=["png", "jpg", "jpeg"], accept_multiple_files=True
)

if st.button("لخّص وأنشئ PDF", type="primary"):
    text = (read_source(src, pasted) or "").strip()
    if not text:
        st.warning("لا يوجد نص. (إذا كان الـ PDF ممسوحاً ضوئياً فلا يحتوي نصاً قابلاً للقراءة.)")
    else:
        try:
            client = get_client()
            with st.spinner("جارٍ التلخيص..."):
                summary = ask(
                    client,
                    "Summarize the following text in the same language as the text. "
                    f"Length: {LENGTHS[length]}. Output plain text only, no markdown. "
                    "Use short paragraphs; lines starting with '- ' are allowed for key points.\n\n"
                    + text[:MAX_CHARS],
                )
            sections = [("الملخص", summary)]
            target = LANGS[lang]
            if target:
                with st.spinner("جارٍ الترجمة..."):
                    translated = ask(
                        client,
                        f"Translate the following summary into {target}. "
                        "Output only the translation, plain text, same structure.\n\n" + summary,
                    )
                sections.append((f"الترجمة ({lang})", translated))
            st.session_state["pdf"] = build_pdf(title, sections, images or [])
            st.session_state["sections"] = sections
        except Exception as e:
            st.error(f"حدث خطأ: {e}")

if "pdf" in st.session_state:
    for heading, body in st.session_state["sections"]:
        st.subheader(heading)
        st.write(body)
    st.download_button(
        "⬇️ تحميل PDF", st.session_state["pdf"], "summary.pdf", "application/pdf"
    )
