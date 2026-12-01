import io
import time
import smtplib
from email.message import EmailMessage
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from PIL import Image

st.set_page_config(page_title="StudyTap AI", page_icon="⚡", layout="centered")
st.title("⚡ StudyTap AI Revision Coach")

api_key = st.secrets.get("GEMINI_API_KEY", "").strip()
alert_email = st.secrets.get("ALERT_EMAIL", "").strip()
alert_pass = st.secrets.get("ALERT_APP_PASSWORD", "").strip()

def send_parent_alert(parent_to, subject_line, body_text):
    if not (parent_to and alert_email and alert_pass):
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject_line
        msg["From"] = f"StudyTap Revision Coach <{alert_email}>"
        msg["To"] = parent_to
        msg.set_content(body_text)
        with smtplib.SMTP_SSL("://gmail.com", 465) as smtp:
            smtp.login(alert_email, alert_pass)
            smtp.send_message(msg)
        return True
    except Exception:
        return False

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

with st.expander("👨‍👩‍👦 Parent Accountability Alerts (Optional)"):
    student_name = st.text_input("Student Name:", value="Student")
    parent_email = st.text_input("Parent Email (notified if focus session is skipped or quiz score <= 2/5):")

if st.query_params.get("failed") == "1":
    st.error("❌ Focus session broken! You left the app early.")
    if parent_email and "sent_fail_alert" not in st.session_state:
        sent = send_parent_alert(
            parent_email,
            f"⚠️ StudyTap Alert: {student_name} skipped their focus session",
            f"Hi,\n\n{student_name} started a Strict Focus revision session on StudyTap AI but left the app early before finishing.\n\n- StudyTap AI Revision Coach"
        )
        if sent:
            st.warning(f"📩 Accountability email sent to {parent_email}!")
            st.session_state["sent_fail_alert"] = True
    st.query_params.clear()

tab1, tab2, tab3 = st.tabs(["⏱️ Focus Timer", "📸 Snap-to-Quiz", "🤖 AI Exam Tutor"])

with tab1:
    st.subheader("Phone-Free Strict Focus Mode")
    st.write("Start your timer and keep this screen open. **If you switch apps early, your session resets and notifies your parent!**")
    options = (1, 25, 45)
    mins = st.radio("Choose session length:", options, horizontal=True, format_func=lambda x: f"{x} mins")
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
                window.parent.location.search = "?failed=1";
            }}
        }});
    </script>
    """
    components.html(timer_html, height=260)

with tab2:
    st.subheader("Turn Your Notes Into an Exam Quiz")
    board = st.selectbox("Select your UK Exam Board:", ["AQA", "Edexcel", "OCR", "WJEC"], key="quiz_board")
    photo = st.file_uploader("📸 Tap to Take Photo (with Zoom) or Upload Notes", type=["jpg", "png", "jpeg"])

    if photo:
        img = prepare_image(photo)
        st.image(img, caption="Notes Captured", use_container_width=True)
        if st.button("Generate 5 Exam Questions 🚀", type="primary"):
            with st.spinner(f"Creating {board}-style questions..."):
                try:
                    prompt = f"You are a strict UK {board} GCSE/A-Level examiner. Look at this photo of a student's textbook or revision notes. Write 5 numbered active-recall exam questions based ONLY on this photo using official {board} command words. Do NOT include the answers yet so the student can try answering them first!"
                    st.session_state["quiz_questions"] = ask_ai(prompt, img=img)
                except Exception as e:
                    st.error(f"API Error: {e}")

    if "quiz_questions" in st.session_state:
        st.markdown("### 📝 Your Exam Questions")
        st.markdown(st.session_state["quiz_questions"])
        user_answers = st.text_area("Type your answers below (e.g., 1. ... 2. ...) and let the AI Examiner grade you:")
        if st.button("Mark My Answers ✅"):
            if user_answers.strip():
                with st.spinner("AI Examiner is grading your work..."):
                    try:
                        grade_prompt = f"You are a UK {board} examiner. Here were the 5 questions:\n{st.session_state['quiz_questions']}\n\nHere are the student's answers:\n{user_answers}\n\nStart your response on the VERY FIRST LINE with: SCORE: X/5\nThen grade each answer (Correct / Partially Correct / Incorrect) and show the official {board} mark-scheme answer."
                        feedback = ask_ai(grade_prompt)
                        st.markdown("### 🏆 Examiner Feedback")
                        st.markdown(feedback)
                        lines = feedback.splitlines()
                        first_line = lines if lines else ""
                        if any(low in first_line for low in ["0/5", "1/5", "2/5"]) and parent_email:
                            sent = send_parent_alert(
                                parent_email,
                                f"📚 StudyTap Progress Update: {student_name} needs extra revision help",
                                f"Hi,\n\n{student_name} just completed a {board} practice quiz on StudyTap AI and scored {first_line}.\n\nFeedback summary:\n{feedback}\n\n- StudyTap AI Revision Coach"
                            )
                            if sent:
                                st.warning(f"📩 Low-score support summary sent to {parent_email}!")
                    except Exception as e:
                        st.error(f"API Error: {e}")

with tab3:
    st.subheader("🤖 Ask Your AI GCSE/A-Level Tutor")
    tutor_board = st.selectbox("Exam Board:", ["AQA", "Edexcel", "OCR", "WJEC"], key="tutor_board")
    subject = st.text_input("Subject (e.g. GCSE Biology, Computer Science, History):", value="GCSE Computer Science")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input("Ask anything or ask for a practice exam question..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    tutor_prompt = f"You are a friendly, sharp UK {tutor_board} {subject} tutor helping a secondary school student revise. Keep explanations clear, concise, and focused on UK exam mark schemes. Student says: {prompt}"
                    reply = ask_ai(tutor_prompt)
                    st.markdown(reply)
                    st.session_state.messages.append({"role": "assistant", "content": reply})
                except Exception as e:
                    st.error(f"API Error: {e}")

pass
