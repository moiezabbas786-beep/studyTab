import io
import time
import sqlite3
import urllib.parse
import smtplib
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

# --- DATABASE FOR STUDENT SUBJECTS & QUIZ SCORES ---
def init_db():
    conn = sqlite3.connect("studytap_progress.db", check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS quiz_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT,
            subject TEXT,
            score INTEGER,
            total INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn

db = init_db()

def save_result(s_name, subj, score, total=5):
    db.execute(
        "INSERT INTO quiz_results (student_name, subject, score, total) VALUES (?, ?, ?, ?)",
        (s_name.lower(), subj, score, total)
    )
    db.commit()

def get_student_results(s_name):
    return pd.read_sql_query(
        "SELECT subject, score, total, created_at FROM quiz_results WHERE student_name = ? ORDER BY created_at DESC",
        db,
        params=(s_name.lower(),)
    )

def send_parent_alert(parent_to, subject_line, body_text):
    if not alert_email or not alert_pass:
        return False, "Missing ALERT_EMAIL or ALERT_APP_PASSWORD in Streamlit Secrets."
    try:
        msg = EmailMessage()
        msg["Subject"] = subject_line
        msg["From"] = f"StudyTap Revision Coach <{alert_email}>"
        msg["To"] = parent_to
        msg.set_content(body_text)
        with smtplib.SMTP_SSL("://gmail.com", 465) as smtp:
            smtp.login(alert_email, alert_pass)
            smtp.send_message(msg)
        return True, "Sent"
    except Exception as e:
        return False, str(e)

def prepare_image(uploaded_file):
    img = Image.open(uploaded_file).convert("RGB")
    img.thumbnail((1024, 1024))
    return img

def ask_ai(prompt, img=None):
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY in Streamlit Secrets.")
    client = genai.Client(api_key=api_key)
    contents = [img, prompt] if img is not None else prompt
    models = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"]
    last_error = None
    for model_name in models:
        try:
            res = client.models.generate_content(model=model_name, contents=contents)
            return res.text
        except Exception as e:
            last_error = e
            time.sleep(0.5)
    raise last_error

# --- HANDLE FOCUS FAILURE ALERT BEFORE LOCK GATE ---
if st.query_params.get("failed") == "1":
    f_name = st.query_params.get("name", "Student")
    f_parent = st.query_params.get("parent", "")
    st.error(f"❌ Focus session broken! {f_name} left the app early.")
    if f_parent and "sent_fail_alert" not in st.session_state:
        ok, info = send_parent_alert(
            f_parent,
            f"⚠️ StudyTap Alert: {f_name} skipped their focus session",
            f"Hi,\n\n{f_name} started a Strict Focus revision session on StudyTap AI but left the app early before finishing.\n\n- StudyTap AI Revision Coach"
        )
        if ok:
            st.warning(f"📩 Accountability email sent to {f_parent}!")
            st.session_state["sent_fail_alert"] = True
        else:
            st.error(f"Email failed: {info}")
    st.query_params.clear()

# --- MANDATORY ONBOARDING: NAME, PARENT EMAIL & SUBJECTS ---
st.subheader("👨‍👩‍👦 Student & Parent Setup (Required)")
ALL_SUBJECTS = [
    "Maths", "English", "Science", "Biology", "Chemistry", "Physics",
    "Computer Science", "Spanish", "French", "German", "History",
    "Geography", "Business Studies", "Religious Studies", "Art & Design"
]

student_name = st.text_input("Student Full Name:", placeholder="e.g. Alex Smith")
parent_email = st.text_input("Parent / Guardian Email:", placeholder="parent@example.com")
chosen_subjects = st.multiselect("Which subjects are you studying?", ALL_SUBJECTS)

if not student_name.strip() or "@" not in parent_email or "." not in parent_email or not chosen_subjects:
    st.warning("🔒 Please enter your **Name**, a valid **Parent Email**, and pick **at least 1 subject** to unlock StudyTap AI.")
    st.stop()

clean_name = student_name.strip()
clean_parent = parent_email.strip()
st.success(f"✅ Active for **{clean_name}** ({len(chosen_subjects)} subjects tracked) — Alerts linked to `{clean_parent}`")

tab1, tab2, tab3, tab4 = st.tabs(["⏱️ Focus Timer", "📸 Snap-to-Quiz", "🤖 AI Tutor", "📊 My Progress"])

# --- TAB 1: STRICT FOCUS TIMER ---
with tab1:
    st.subheader("Phone-Free Strict Focus Mode")
    st.write("Start your timer and keep this screen open. **If you switch apps early, your session resets and notifies your parent!**")
    options = (1, 25, 45)
    mins = st.radio("Choose session length:", options, horizontal=True, format_func=lambda x: f"{x} mins")
    encoded_name = urllib.parse.quote(clean_name)
    encoded_parent = urllib.parse.quote(clean_parent)
    timer_html = f"""
    <div id="box" style="font-family: sans-serif; text-align: center; padding: 24px; border-radius: 16px; background: #161b22; color: white; border: 2px solid #30363d;">
        <div id="status" style="font-size: 16px; color: #8b949e; margin-bottom: 8px;">Ready to lock in</div>
        <div id="clock" style="font-size: 64px; font-weight: bold; letter-spacing: 2px; margin: 10px 0;">{mins:02d}:00</div>
        <button id="startBtn" onclick="startTimer()" style="background: #ff4b4b; color: white; border: none; padding: 14px 28px; font-size: 18px; font-weight: bold; border-radius: 10px; cursor: pointer; margin-top: 10px;">
            Lock In & Start ▶️
        </button>
    </div>
    <script>
        let totalSeconds = {mins} * 60;
        let remaining = totalSeconds;
        let running = false;
        let interval = null;

        function updateDisplay() {{
            let m = Math.floor(remaining / 60);
            let s = remaining % 60;
            document.getElementById("clock").innerText = String(m).padStart(2, '0') + ":" + String(s).padStart(2, '0');
        }}

        function startTimer() {{
            if (running) return;
            running = true;
            remaining = totalSeconds;
            updateDisplay();
            document.getElementById("box").style.borderColor = "#1f6feb";
            document.getElementById("status").innerText = "🔒 STRICT MODE ACTIVE — Do not leave this screen!";
            document.getElementById("status").style.color = "#58a6ff";
            document.getElementById("startBtn").style.display = "none";

            interval = setInterval(() => {{
                remaining--;
                updateDisplay();
                if (remaining <= 0) {{
                    clearInterval(interval);
                    running = false;
                    document.getElementById("box").style.borderColor = "#2ea043";
                    document.getElementById("status").innerText = "🎉 COMPLETE! Tap '📸 Snap-to-Quiz' above!";
                    document.getElementById("status").style.color = "#3fb950";
                    document.getElementById("startBtn").innerText = "Start Another Session 🔄";
                    document.getElementById("startBtn").style.display = "inline-block";
                }}
            }}, 1000);
        }}

        document.addEventListener("visibilitychange", () => {{
            if (document.hidden && running) {{
                clearInterval(interval);
                running = false;
                window.parent.location.search = "?failed=1&name={encoded_name}&parent={encoded_parent}";
            }}
        }});
    </script>
    """
    components.html(timer_html, height=260)

# --- TAB 2: AUTO-DETECT SUBJECT + QUIZ + STORE SCORE ---
with tab2:
    st.subheader("Snap Your Notes (AI Auto-Detects Your Subject)")
    board = st.selectbox("Select your UK Exam Board:", ["AQA", "Edexcel", "OCR", "WJEC"], key="quiz_board")
    photo = st.file_uploader("📸 Tap to Take Photo (with Zoom) or Upload Notes", type=["jpg", "png", "jpeg"])

    if photo:
        img = prepare_image(photo)
        st.image(img, caption="Notes Captured", use_container_width=True)
        if st.button("Scan Notes & Generate 5 Questions 🚀", type="primary"):
            with st.spinner("AI is detecting your subject and writing exam questions..."):
                try:
                    subj_list_str = ", ".join(chosen_subjects)
                    prompt = f"""
                    You are a strict UK {board} GCSE/A-Level examiner. Look at this photo of a student's notes or textbook.
                    First, automatically identify which subject these notes belong to, matching one of the student's subjects if possible: [{subj_list_str}].
                    On the VERY FIRST LINE of your reply, write strictly: DETECTED_SUBJECT: <Subject Name>
                    Then leave a blank line and write 5 numbered active-recall exam questions based ONLY on this photo using official {board} command words. Do NOT include the answers yet!
                    """
                    raw_text = ask_ai(prompt, img=img)
                    lines = raw_text.strip().splitlines()
                    detected = "General"
                    if lines and lines.startswith("DETECTED_SUBJECT:"):
                        detected = lines.replace("DETECTED_SUBJECT:", "").strip()
                        questions_only = "\n".join(lines[1:]).strip()
                    else:
                        questions_only = raw_text

                    st.session_state["detected_subject"] = detected
