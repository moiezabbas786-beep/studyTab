import io, time, json, sqlite3, smtplib
from email.message import EmailMessage
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from PIL import Image

st.set_page_config(page_title="StudyTap AI", page_icon="⚡", layout="centered")
st.title("⚡ StudyTap AI Revision Coach")

api_key = st.secrets.get("GEMINI_API_KEY", "").strip()
alert_email = st.secrets.get("ALERT_EMAIL", "").strip()
alert_pass = st.secrets.get("ALERT_APP_PASSWORD", "").strip()

db = sqlite3.connect("studytap_progress.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS card_accounts (card_id TEXT PRIMARY KEY, student_name TEXT, parent_email TEXT, subjects_json TEXT)")
db.execute("CREATE TABLE IF NOT EXISTS quiz_results (id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, subject TEXT, score INTEGER, total INTEGER, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
db.commit()

def send_alert(to_email, subj, body):
    if not (alert_email and alert_pass and to_email):
        return
    try:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subj, alert_email, to_email
        msg.set_content(body)
        with smtplib.SMTP_SSL("://gmail.com", 465) as s:
            s.login(alert_email, alert_pass)
            s.send_message(msg)
    except Exception:
        pass

def ask_ai(prompt, img=None):
    client = genai.Client(api_key=api_key)
    contents = [img, prompt] if img is not None else prompt
    for m in ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]:
        try:
            return client.models.generate_content(model=m, contents=contents).text
        except Exception as e:
            err = e
            time.sleep(0.4)
    raise err

SUBJECTS = sorted([
    "Maths", "Further Maths", "Statistics",
    "English Language", "English Literature",
    "Combined Science", "Biology", "Chemistry", "Physics", "Computer Science", "IT / Digital Media",
    "Spanish", "French", "German", "Arabic", "Urdu", "Mandarin Chinese", "Italian", "Polish", "Portuguese", "Japanese", "Latin", "Classical Greek",
    "History", "Geography", "Religious Studies", "Citizenship",
    "Business Studies", "Economics", "Accounting", "Law", "Politics", "Psychology", "Sociology", "Health & Social Care",
    "Art & Design", "Design & Technology", "Food Preparation & Nutrition", "Drama", "Music", "Media Studies", "Film Studies", "Physical Education (PE)"
])

url_card = st.query_params.get("card", "").strip().upper()

if not url_card:
    st.info("📲 Tap your **StudyTap wooden NFC card** to sign in—or type your Card ID below.")
    cid = st.text_input("Card ID (e.g. ST-001):").strip().upper()
    if st.button("Open Card 🔑", type="primary") and cid:
        st.query_params["card"] = cid
        st.rerun()
    st.stop()

row = db.execute("SELECT student_name, parent_email, subjects_json FROM card_accounts WHERE card_id = ?", (url_card,)).fetchone()

if st.query_params.get("failed") == "1" and row:
    f_name, f_parent, _ = row
    st.error(f"❌ Focus broken! {f_name} left the app early.")
    send_alert(f_parent, f"⚠️ StudyTap Alert: {f_name} skipped focus", f"{f_name} (Card {url_card}) left their focus timer early.")
    st.query_params.clear()
    st.query_params["card"] = url_card

if not row:
    st.subheader(f"🎉 Activate Card `{url_card}`")
    name = st.text_input("Your Name:")
    p_email = st.text_input("Parent Email:")
    chosen = st.multiselect("Pick Your Subjects:", SUBJECTS)
    extra = st.text_input("Any other subject not listed? (Optional, separate with commas):")
    if st.button("Link My Account 🚀", type="primary") and name.strip() and "@" in p_email:
        custom_list = [x.strip() for x in extra.split(",") if x.strip()]
        all_chosen = list(dict.fromkeys(chosen + custom_list))
        if all_chosen:
            db.execute("INSERT OR REPLACE INTO card_accounts VALUES (?, ?, ?, ?)", (url_card, name.strip(), p_email.strip(), json.dumps(all_chosen)))
            db.commit()
            st.rerun()
    st.stop()

clean_name, clean_parent, subj_str = row
chosen_subjects = json.loads(subj_str)
st.success(f"🪪 Card **`{url_card}`** | Welcome back, **{clean_name}** ({len(chosen_subjects)} subjects)")

with st.expander("⚙️ Add or Edit My Subjects"):
    preset_defaults = [s for s in chosen_subjects if s in SUBJECTS]
    custom_defaults = ", ".join([s for s in chosen_subjects if s not in SUBJECTS])
    upd_chosen = st.multiselect("Select Subjects:", SUBJECTS, default=preset_defaults)
    upd_extra = st.text_input("Custom Subjects (comma-separated):", value=custom_defaults)
    if st.button("Save Updated Subjects ✅"):
        extra_list = [x.strip() for x in upd_extra.split(",") if x.strip()]
        merged = list(dict.fromkeys(upd_chosen + extra_list))
        if merged:
            db.execute("UPDATE card_accounts SET subjects_json = ? WHERE card_id = ?", (json.dumps(merged), url_card))
            db.commit()
            st.rerun()

tab1, tab2, tab3, tab4, tab5 = st.tabs(["⏱️ Focus", "📸 Snap-to-Quiz", "🤖 AI Tutor", "📊 Progress", "📅 Exams"])
with tab1:
    mins = st.radio("Focus block:", (1, 25, 45), horizontal=True, format_func=lambda x: f"{x} mins")
    components.html(f"""
    <div id="box" style="font-family:sans-serif;text-align:center;padding:20px;border-radius:12px;background:#161b22;color:white;border:2px solid #30363d;">
        <div id="st" style="color:#8b949e;">Ready</div>
        <div id="clk" style="font-size:56px;font-weight:bold;margin:10px 0;">{mins:02d}:00</div>
        <button id="btn" onclick="go()" style="background:#ff4b4b;color:white;border:none;padding:12px 24px;font-size:16px;border-radius:8px;cursor:pointer;">Start ▶️</button>
    </div>
    <script>
        let rem={mins}*60, run=false, timerInt=null;
        function failSession(){{
            if(!run) return;
            run=false;
            clearInterval(timerInt);
            document.getElementById("box").style.borderColor="#da3633";
            document.getElementById("st").innerText="❌ FOCUS BROKEN! Notifying parent...";
            document.getElementById("st").style.color="#f85149";
            document.getElementById("btn").style.display="inline-block";
            document.getElementById("btn").innerText="Restart ▶️";
            const failUrl = window.location.origin + "/?card={url_card}&failed=1";
            try {{ window.open(failUrl, "_top"); }} catch(e) {{ window.top.location.href = failUrl; }}
        }}
        function go(){{
            if(run)return; run=true; rem={mins}*60;
            document.getElementById("btn").style.display="none";
            document.getElementById("box").style.borderColor="#1f6feb";
            document.getElementById("st").innerText="🔒 STRICT MODE — Do not leave!";
            document.getElementById("st").style.color="#58a6ff";
            timerInt=setInterval(()=>{{
                rem--;
                let m=Math.floor(rem/60), s=rem%60;
                document.getElementById("clk").innerText=String(m).padStart(2,'0')+":"+String(s).padStart(2,'0');
                if(rem<=0){{
                    clearInterval(timerInt);
                    run=false;
                    document.getElementById("box").style.borderColor="#2ea043";
                    document.getElementById("st").innerText="🎉 DONE!";
                    document.getElementById("st").style.color="#3fb950";
                }}
            }},1000);
        }}
        document.addEventListener("visibilitychange",()=>{{ if(document.hidden) failSession(); }});
        window.addEventListener("pagehide", failSession);
    </script>""", height=220)

with tab2:
    board = st.selectbox("Exam Board:", ["AQA", "Edexcel", "OCR", "WJEC"])
    photo = st.file_uploader("📸 Take or Upload Photo of Notes", type=["jpg", "png", "jpeg"])
    if photo:
        img = Image.open(photo).convert("RGB")
        img.thumbnail((1024, 1024))
        st.image(img, use_container_width=True)
        if st.button("Generate 5 Questions 🚀", type="primary"):
            with st.spinner("Scanning notes..."):
                raw = ask_ai(f"UK {board} examiner. First line MUST be: SUBJECT: <one of {chosen_subjects}>\nThen write 5 numbered exam questions from this photo without answers.", img=img)
                lines = raw.strip().splitlines()
                first_line = lines.pop(0) if lines else ""
                if "SUBJECT:" in first_line:
                    st.session_state["det_subj"] = first_line.replace("SUBJECT:", "").strip()
                    st.session_state["qs"] = "\n".join(lines)
                else:
                    first_subj, *_ = chosen_subjects
                    st.session_state["det_subj"] = first_subj
                    st.session_state["qs"] = raw

    if "qs" in st.session_state:
        st.info(f"🧠 Detected Subject: **{st.session_state['det_subj']}**")
        st.markdown(st.session_state["qs"])
        ans = st.text_area("Your Answers:")
        if st.button("Mark & Save Score ✅") and ans.strip():
            with st.spinner("Grading..."):
                fb = ask_ai(f"UK {board} examiner. First line MUST be: SCORE: X/5\nGrade these answers:\nQuestions:\n{st.session_state['qs']}\nAnswers:\n{ans}")
                st.markdown(fb)
                fb_lines = fb.strip().splitlines()
                first_fb = fb_lines.pop(0) if fb_lines else ""
                sc = next((n for n in range(6) if f"{n}/5" in first_fb), 0)
                db.execute("INSERT INTO quiz_results (card_id, subject, score, total) VALUES (?, ?, ?, 5)", (url_card, st.session_state["det_subj"], sc))
                db.commit()
                st.success(f"💾 Saved {sc}/5 to {st.session_state['det_subj']}!")
                if sc <= 2:
                    send_alert(clean_parent, f"📚 StudyTap: {clean_name} scored {sc}/5 in {st.session_state['det_subj']}", fb)

with tab3:
    if "msgs" not in st.session_state: st.session_state.msgs = []
    for m in st.session_state.msgs: st.chat_message(m["role"]).markdown(m["content"])
    if p := st.chat_input("Ask any question on any subject..."):
        st.session_state.msgs.append({"role": "user", "content": p})
        st.chat_message("user").markdown(p)
        rep = ask_ai(f"Clear GCSE/A-Level tutor for {chosen_subjects}. Answer: {p}")
        st.chat_message("assistant").markdown(rep)
        st.session_state.msgs.append({"role": "assistant", "content": rep})

with tab4:
    st.subheader(f"📊 {clean_name}'s Progress (`{url_card}`)")
    df = pd.read_sql_query("SELECT subject, score, total, created_at FROM quiz_results WHERE card_id = ?", db, params=(url_card,))
    rows = []
    for s in chosen_subjects:
        sub = df[df["subject"].str.lower() == s.lower()] if not df.empty else pd.DataFrame()
        pct = round((sub["score"].sum() / sub["total"].sum()) * 100) if not sub.empty else 0
        rows.append({"Subject": s, "Quizzes": len(sub), "Average %": pct})
    sdf = pd.DataFrame(rows)
    st.dataframe(sdf, use_container_width=True, hide_index=True)
    st.bar_chart(sdf.set_index("Subject")[["Average %"]])
with tab5:
    st.subheader("📅 Exam Countdown")
    db.execute("CREATE TABLE IF NOT EXISTS exams (id INTEGER PRIMARY KEY AUTOINCREMENT, card_id TEXT, subject TEXT, exam_date TEXT)")
    ex_sub = st.selectbox("Subject:", chosen_subjects, key="ex_s")
    ex_dt = st.date_input("Exam Date:")
    if st.button("Add Exam Date ➕"):
        db.execute("INSERT INTO exams (card_id, subject, exam_date) VALUES (?, ?, ?)", (url_card, ex_sub, str(ex_dt)))
        db.commit()
        st.rerun()
    ex_df = pd.read_sql_query("SELECT subject, exam_date FROM exams WHERE card_id = ? ORDER BY exam_date ASC", db, params=(url_card,))
    if not ex_df.empty:
        ex_df["Days Left"] = (pd.to_datetime(ex_df["exam_date"]) - pd.Timestamp.today().normalize()).dt.days
        st.dataframe(ex_df, use_container_width=True, hide_index=True)
