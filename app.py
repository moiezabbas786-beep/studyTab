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

SUBJECTS = ["Maths", "English", "Science", "Biology", "Chemistry", "Physics", "Computer Science", "Spanish", "French", "History", "Geography", "Business Studies"]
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
    st.error(f"❌ Focus broken! {row} left the app early.")
    send_alert(row, f"⚠️ StudyTap Alert: {row} skipped focus", f"{row} (Card {url_card}) left their focus timer early.")
    st.query_params.clear()
    st.query_params["card"] = url_card

if not row:
    st.subheader(f"🎉 Activate Card `{url_card}`")
    name = st.text_input("Your Name:")
    p_email = st.text_input("Parent Email:")
    chosen = st.multiselect("Your Subjects:", SUBJECTS)
    if st.button("Link My Account 🚀", type="primary") and name.strip() and "@" in p_email and chosen:
        db.execute("INSERT OR REPLACE INTO card_accounts VALUES (?, ?, ?, ?)", (url_card, name.strip(), p_email.strip(), json.dumps(chosen)))
        db.commit()
        st.rerun()
    st.stop()

clean_name, clean_parent, chosen_subjects = row, row, json.loads(row)
st.success(f"🪪 Card **`{url_card}`** | Welcome back, **{clean_name}**")

tab1, tab2, tab3, tab4 = st.tabs(["⏱️ Focus", "📸 Snap-to-Quiz", "🤖 AI Tutor", "📊 Progress"])

with tab1:
    mins = st.radio("Focus block:", (1, 25, 45), horizontal=True, format_func=lambda x: f"{x} mins")
    components.html(f"""
    <div style="font-family:sans-serif;text-align:center;padding:20px;border-radius:12px;background:#161b22;color:white;">
        <div id="st" style="color:#8b949e;">Ready</div>
        <div id="clk" style="font-size:56px;font-weight:bold;margin:10px 0;">{mins:02d}:00</div>
        <button id="btn" onclick="go()" style="background:#ff4b4b;color:white;border:none;padding:12px 24px;font-size:16px;border-radius:8px;cursor:pointer;">Start ▶️</button>
    </div>
    <script>
        let rem={mins}*60, run=false;
        function go(){{
            if(run)return; run=true; document.getElementById("btn").style.display="none";
            document.getElementById("st").innerText="🔒 STRICT MODE — Do not leave!";
            setInterval(()=>{{ rem--; let m=Math.floor(rem/60),s=rem%60;
                document.getElementById("clk").innerText=String(m).padStart(2,'0')+":"+String(s).padStart(2,'0');
                if(rem<=0){{ run=false; document.getElementById("st").innerText="🎉 DONE!"; }}
            }},1000);
        }}
        document.addEventListener("visibilitychange",()=>{{ if(document.hidden&&run) window.parent.location.search="?card={url_card}&failed=1"; }});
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
                st.session_state["det_subj"] = lines.replace("SUBJECT:", "").strip() if lines and "SUBJECT:" in lines else chosen_subjects
                st.session_state["qs"] = "\n".join(lines[1:]) if "SUBJECT:" in lines else raw

    if "qs" in st.session_state:
        st.info(f"🧠 Detected Subject: **{st.session_state['det_subj']}**")
        st.markdown(st.session_state["qs"])
        ans = st.text_area("Your Answers:")
        if st.button("Mark & Save Score ✅") and ans.strip():
            with st.spinner("Grading..."):
                fb = ask_ai(f"UK {board} examiner. First line MUST be: SCORE: X/5\nGrade these answers:\nQuestions:\n{st.session_state['qs']}\nAnswers:\n{ans}")
                st.markdown(fb)
                sc = next((n for n in range(6) if f"{n}/5" in fb.splitlines()), 0)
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
