import warnings
warnings.filterwarnings("ignore")
import streamlit as st
import pandas as pd
import numpy as np
from io import BytesIO
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

st.set_page_config(page_title="Investment Analyzer",page_icon="📉", layout="wide")
if "authenticated" not in st.session_state:
    st.session_state.authenticated=False
if "attempts" not in st.session_state:
    st.session_state.attempts=0
if "lockout_until" not in st.session_state:
    st.session_state.lockout_until=None

# 2 arabic
try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    ARABIC_SUPPORT=True
except ImportError:
    ARABIC_SUPPORT=False

load_dotenv()
#st.sidebar.write("DEBUG ACCESS_CODE:", ACCESS_CODE)

ACCESS_CODE=os.getenv("ACCESS_CODE", "INVFLTR-2026-SECSYS")
MAX_ATTEMPTS=int(os.getenv("MAX_ATTEMPTS","5"))
LOCKOUT_MINUTES=int(os.getenv("LOCKOUT_MINUTES","5"))

#st.set_page_config(page_title="Investment Analyzer",page_icon="📉", layout="wide")

def shape_arabic(text):
    if not ARABIC_SUPPORT:
        return str(text)
    try:
        reshaped=arabic_reshaper.reshape(str(text))
        return get_display(reshaped)
    except Exception:
        return str(text)

def is_locked():
    if st.session_state.lockout_until:
        if datetime.now() < st.session_state.lockout_until:
            return True, st.session_state.lockout_until
        else:
            st.session_state.lockout_until=None
            st.session_state.attempts=0
        return False, None

    if not st.session_state.authenticated:
        st.title("منصة التحليل الاستثماري")
        st.markdown("أدخل رمز الوصول للدخول إلى المنصة")

        locked, until = is_locked()
        if locked:
            remaining = int((until - datetime.now()).total_seconds())
            st.error(f"تم قفل الدخول مؤقتاً. حاول بعد {remaining} ثانية.")
            st.stop()

        code = st.text_input("Password 🔑 :", type="password", placeholder="XXXX-XXXX-XXXX")
    if st.button("Enter", use_container_width=True):
        if code==ACCESS_CODE:
            st.session_state.authenticated=True
            st.session_state.attempts=0
            st.success(" تم التحقق! جـاري الـدخــول ✅")
            st.rerun()
        else:
            st.session_state.attempts+=1
            remaining=MAX_ATTEMPTS-st.session_state.attempts
            if remaining <=0:
                st.session_state.lockout_until=datetime.now() + timedelta(minutes=LOCKOUT_MINUTES)
                st.error(f"تجاوزت عدد المحاولات! تم القفل لمدة   {LOCKOUT_MINUTES}  دقيقة")
            else:
                st.error(f"رمز غير صحيح! المحاولات المتبقية: {remaining}")
    st.markdown("---")
    st.caption("هذه المنصة محمية، جميع الجلسات تسجل...")
    st.stop()

st.title("محلل الاستثمار في الشركات 📈 ")
st.markdown(f"hello in | {datetime.now().strftime('%Y-%m-%d %H:%M')}")

if st.sidebar.button("تسجيل الخروج "):
    st.session_state.authenticated=False
    st.rerun()

uploaded=st.file_uploader("ارفع ملف الأكسل", type=["xlsx", "xls"])
if not uploaded:
    st.info("ارفع ملف الأكسل لبدء التحليل")
    st.stop()

try:
    df_original=pd.read_excel(uploaded)
except Exception as e:
    st.error(f" خطأ في القراءة :  {e}")
    st.stop()

st.success(f"تم تحميل"
           f"{len(df_original)} شركة × "
           f"{len(df_original.columns)} عمود ")

tap1, tap2, tap3 = st.tabs(["📋 معاينة", "🎯 الفلترة الاستثمارية", "📊 النتائج والتصدير"])

with tap1:
    st.subheader("البيانات الأصلية")
    st.dataframe(df_original, use_container_width=True, height=400)

with tap2:
    st.subheader("فلترة حسب الأفضلية الاسثمارية 🎯")
    df_working=df_original.copy()

    numeric_cols=df_working.select_dtypes(include=[np.number]).columns.tolist()
    text_cols=df_working.select_dtypes(include=["object"]).columns.tolist()

    if "Priority" in df_working.columns:
        priorities=st.multiselect("الأولوية الاستثمارية 🏆", ["High", "Medium", "Low"], default=["High"])
        if priorities:
            df_working=df_working[df_working["Priority"].isin(priorities)]
    if "Sector" in df_working.columns:
        sectors=st.multiselect("القطاع", sorted(df_working["Sector"].dropna().unique().tolist()))
        if sectors:
            df_working=df_working[df_working["Sector"].isin(sectors)]
    st.markdown("الفلاتر الرقمية 🔢")
    numeric_filters={}
    for col in numeric_cols:
        if col == "ID":
            continue
        with st.expander(f"{col}"):
            if st.checkbox("تفعيل", key=f"num_{col}"):
                mn, mx=float(df_working[col].min()), float(df_working[col].max())
                if mn < mx:
                    lo, hi=st.slider("النطاق", mn, mx, (mn, mx), key=f"slider_{col}")
                    numeric_filters[col]=(lo, hi)
    st.markdown("#### 🔤 الفلاتر النصية")
    text_filters = {}
    skip_text = ["Sector", "Priority"]

    for col in [c for c in text_cols if c not in skip_text]:
        with st.expander(f"{col}"):
            if st.checkbox("تفعيل", key=f"txt_{col}"):
                mode = st.selectbox("نوع الفلترة", ["يحتوي", "يساوي", "يبدأ بـ"], key=f"mode_{col}")
                val = st.text_input("اكتب القيمة", key=f"val_{col}", placeholder="مثال: Almarai")
                if val.strip():
                    text_filters[col] = (mode, val.strip())
    # تطبيق الفلاتر الرقمية
    df_filtered = df_working.copy()

    for col, (lo, hi) in numeric_filters.items():
        df_filtered = df_filtered[(df_filtered[col] >= lo) & (df_filtered[col] <= hi)]

    # تطبيق الفلاتر النصية (محسّنة)
    for col, (mode, val) in text_filters.items():
        if col not in df_filtered.columns:
            continue
        series = df_filtered[col].fillna("").astype(str).str.strip()
        val_clean = val.strip()
        if mode == "يحتوي":
            mask = series.str.contains(val_clean, case=False, na=False, regex=False)
        elif mode == "يساوي":
            mask = series.str.lower() == val_clean.lower()
        elif mode == "يبدأ بـ":
            mask = series.str.lower().str.startswith(val_clean.lower(), na=False)
        df_filtered = df_filtered[mask]
    if "Investment_Score" in df_filtered.columns:
        df_filtered=df_filtered.sort_values("Investment_Score", ascending=False)

    st.markdown("---")
    m1, m2, m3, m4=st.columns(4)
    m1.metric("شركات بعد الفلترة", f"{len(df_filtered):,}")
    m2.metric("من أصل ", f"{len(df_original):,}")
    if "Investment Score" in df_filtered.columns and len(df_filtered):
        m3.metric("متوسط المؤشر", f"{df_filtered['Investment_Score'].mean():.1f}")
        m3.metric("أعلى المؤشر", f"{df_filtered['Investment_Score'].max():.1f}")
with tap3:
    st.subheader("النتائج النهائية 📈")
    if 'df_filtered' not in locals() or len(df_filtered) == 0:
        st.warning("لا توجد نتائج، عدل الفلاتر")
        st.stop()

    st.dataframe(df_filtered, use_container_width=True, height=400)

    def to_excel(dataframe):
        output=BytesIO()
        with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
            dataframe.to_excel(writer, sheet_name="Result", index=False)
            ws=writer.sheets["Results"]
            for i, col in enumerate(dataframe.columns):
                ws.set_column(i, i, max(len(str(col)) + 4, 15))
            header_fmt=writer.book.add_format({
                "bold": True, "bg_color": "#1B5E20",
                "font_color": "white", "align": "center"
            })
            for i, col in enumerate(dataframe.columns):
                ws.write(0, i, col, header_fmt)
            ws.freeze_panes(1,0)
        return output.getvalue()
    def to_pdf(dataframe, title="نتائج الاستثمار"):
        output=BytesIO()
        doc=SimpleDocTemplate(
            output, pagesize=landscape(A4),
            rightMargin=20, leftMargin=20,
            topMargin=20, bottomMargin=20
        )
        styles=getSampleStyleSheet()
        elements=[]
        title_style=ParagraphStyle(
            "TitleStyle", parent=styles["Title"],
            fontSize=16, textColor=colors.HexColor("#1B5E20"),
            alignment=0
        )
        elements.append(Paragraph(shape_arabic(title), title_style))
        elements.append(Spacer(1, 12))
        info=f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} | Rows: {len(dataframe)}"
        elements.append(Paragraph(info, styles["Normal"]))
        elements.append(Spacer(1, 12))

        header=[shape_arabic(c) for c in dataframe.columns]
        rows=[
            [shape_arabic(v) for v in r] for r in
            dataframe.astype(str).values.tolist()
        ]
        data=[header]+rows
        if len(data[0]) > 12:
            data=[r[:12] for r in data]

        table=Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B5E20")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F5F5")])
        ]))
        elements.append(table)
        doc.build(elements)
        return output.getvalue()

    c1, c2= st.columns(2)
    with c1:
        st.download_button(
            "تحميل  PDF ⬇️", to_pdf(df_filtered),
            f"results_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
            "application/pdf",
            use_container_width=True
        )