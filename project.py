"""A polished, OOP-first course learning portal built with Streamlit.

Run with: streamlit run project.py
All application data is stored locally as JSON; uploaded learning files are
stored beneath the app's uploads/ directory.
"""
from abc import ABC, abstractmethod
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import json
import html
import os
import re
import hmac

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError


# ------------------------------ App configuration ---------------------------
APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
UPLOAD_DIR = APP_DIR / "uploads"
for folder in (DATA_DIR, UPLOAD_DIR):
    folder.mkdir(parents=True, exist_ok=True)

st.set_page_config(
    page_title="Aurelia Academy | Learning, elevated",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

ADMIN_ACCESS_KEY = os.getenv("AURELIA_ADMIN_KEY", "").strip()
if not ADMIN_ACCESS_KEY:
    try:
        ADMIN_ACCESS_KEY = str(st.secrets["AURELIA_ADMIN_KEY"]).strip()
    except (StreamlitSecretNotFoundError, KeyError):
        ADMIN_ACCESS_KEY = ""


# --------------------------------- OOP models -------------------------------
class Person(ABC):
    """Base user abstraction shared by all portal roles."""

    def __init__(self, user_id, name, email):
        self.user_id = user_id
        self.name = name
        self.email = email

    @abstractmethod
    def dashboard_title(self):
        """Return a role-specific dashboard title."""


class Student(Person):
    def dashboard_title(self):
        return "Your learning studio"


class Administrator(Person):
    def dashboard_title(self):
        return "Academy command centre"


class Course:
    """Course entity with a small set of useful catalog fields."""

    def __init__(self, data):
        self.id = data["id"]
        self.title = data["title"]
        self.category = data.get("category", "General")
        self.level = data.get("level", "All levels")
        self.duration = data.get("duration", "Self-paced")
        self.fee = float(data.get("fee", 0))
        self.instructor = data.get("instructor", "Academy faculty")
        self.description = data.get("description", "")
        self.color = data.get("color", "#b7945a")


class LearningPortal:
    """JSON-backed repository and service layer for the learning portal."""

    FILES = {
        "users": "users.json",
        "courses": "courses.json",
        "enrollments": "enrollments.json",
        "resources": "resources.json",
        "submissions": "submissions.json",
        "reviews": "reviews.json",
    }

    def __init__(self):
        self.data = {key: self._read(filename) for key, filename in self.FILES.items()}
        self._seed_catalog()

    @staticmethod
    def _read(filename):
        path = DATA_DIR / filename
        if not path.exists():
            return []
        try:
            with path.open("r", encoding="utf-8") as source:
                value = json.load(source)
                return value if isinstance(value, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def _save(self, key):
        path = DATA_DIR / self.FILES[key]
        temp_path = path.with_suffix(".tmp")
        with temp_path.open("w", encoding="utf-8") as destination:
            json.dump(self.data[key], destination, indent=2, ensure_ascii=False)
        os.replace(temp_path, path)

    def _seed_catalog(self):
        if self.data["courses"]:
            return
        examples = [
            ("Python & OOP Foundations", "Programming", "Beginner", "8 weeks", 149, "Maya Sharma", "Build a confident foundation in Python, object-oriented design and clean code.", "#b99561"),
            ("Data Science with Python", "Data & AI", "Intermediate", "10 weeks", 229, "Arjun Mehta", "Explore data analysis, visualization and practical machine-learning workflows.", "#648b83"),
            ("Modern Web Development", "Development", "Intermediate", "12 weeks", 279, "Rhea Kapoor", "Design and build responsive web experiences with modern development principles.", "#806c9e"),
            ("Product Design Studio", "Design", "All levels", "6 weeks", 119, "Kabir Singh", "Turn thoughtful research into elegant, accessible digital product experiences.", "#bd806f"),
        ]
        for title, category, level, duration, fee, instructor, description, color in examples:
            self.data["courses"].append({
                "id": self._id("CRS"), "title": title, "category": category,
                "level": level, "duration": duration, "fee": fee,
                "instructor": instructor, "description": description,
                "color": color, "created_at": self.now(),
            })
        self._save("courses")

    @staticmethod
    def now():
        return datetime.now().isoformat(timespec="seconds")

    @staticmethod
    def _id(prefix):
        return f"{prefix}-{uuid4().hex[:8].upper()}"

    @staticmethod
    def hash_password(password):
        return sha256(password.encode("utf-8")).hexdigest()

    def authenticate(self, email, password):
        digest = self.hash_password(password)
        return next((u for u in self.data["users"] if u["email"].lower() == email.strip().lower() and u["password_hash"] == digest), None)

    def register(self, name, email, password, role="student", admin_key=""):
        email = email.strip().lower()
        if any(user["email"].lower() == email for user in self.data["users"]):
            return False, "An account with this email already exists."

        if role == "admin":
            if not ADMIN_ACCESS_KEY:
                return False, "Administrator registration is not configured. Set AURELIA_ADMIN_KEY in Streamlit secrets first."
            if not hmac.compare_digest(admin_key.strip(), ADMIN_ACCESS_KEY):
                return False, "The academy admin key is not valid."

        role = role if role in ("student", "admin") else "student"
        prefix = "ADM" if role == "admin" else "STU"
        user = {
            "id": self._id(prefix),
            "name": name.strip(),
            "email": email,
            "password_hash": self.hash_password(password),
            "role": role,
            "joined_at": self.now(),
        }
        self.data["users"].append(user)
        self._save("users")
        if role == "admin":
            return True, "Administrator account created and verified."
        return True, "Your learning account is ready. Welcome aboard!"

    def add_course(self, values):
        values.update({"id": self._id("CRS"), "created_at": self.now()})
        self.data["courses"].append(values)
        self._save("courses")

    def update_course(self, course_id, values):
        for course in self.data["courses"]:
            if course["id"] == course_id:
                course.update(values)
                self._save("courses")
                return

    def delete_course(self, course_id):
        if any(e["course_id"] == course_id and e["status"] != "Cancelled" for e in self.data["enrollments"]):
            raise ValueError("This course has active enrollments and cannot be removed.")
        self.data["courses"] = [c for c in self.data["courses"] if c["id"] != course_id]
        self._save("courses")

    def course(self, course_id):
        return next((c for c in self.data["courses"] if c["id"] == course_id), None)

    def enroll(self, student_id, course_id):
        active = any(e["student_id"] == student_id and e["course_id"] == course_id and e["status"] != "Cancelled" for e in self.data["enrollments"])
        if active:
            return False, "You already have an active enrollment for this course."
        record = {"id": self._id("ENR"), "student_id": student_id, "course_id": course_id,
                  "status": "Pending", "progress": 0, "created_at": self.now()}
        self.data["enrollments"].append(record)
        self._save("enrollments")
        return True, "Enrollment request sent. The academy team will review it shortly."

    def set_enrollment_status(self, enrollment_id, status):
        for enrollment in self.data["enrollments"]:
            if enrollment["id"] == enrollment_id:
                enrollment["status"] = status
                if status == "Completed":
                    enrollment["progress"] = 100
                self._save("enrollments")
                return

    def add_resource(self, course_id, title, description, filename, content, kind):
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name).strip("._") or "learning-resource"
        stored_name = f"{uuid4().hex[:10]}_{safe_name}"
        course_folder = UPLOAD_DIR / course_id
        course_folder.mkdir(parents=True, exist_ok=True)
        (course_folder / stored_name).write_bytes(content)
        self.data["resources"].append({"id": self._id("RES"), "course_id": course_id,
            "title": title.strip(), "description": description.strip(), "filename": safe_name,
            "stored_path": str(course_folder / stored_name), "kind": kind,
            "created_at": self.now()})
        self._save("resources")

    def add_submission(self, student_id, course_id, title, filename, content):
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name).strip("._") or "assignment"
        course_folder = UPLOAD_DIR / course_id / "submissions"
        course_folder.mkdir(parents=True, exist_ok=True)
        stored_path = course_folder / f"{uuid4().hex[:10]}_{safe_name}"
        stored_path.write_bytes(content)
        self.data["submissions"].append({"id": self._id("SUB"), "student_id": student_id,
            "course_id": course_id, "title": title.strip(), "filename": safe_name,
            "stored_path": str(stored_path), "submitted_at": self.now(), "status": "Submitted"})
        self._save("submissions")

    def review_submission(self, submission_id, status, feedback):
        allowed_statuses = {"Submitted", "Reviewed", "Needs revision", "Accepted"}
        if status not in allowed_statuses:
            raise ValueError("Invalid assignment review status.")
        for submission in self.data["submissions"]:
            if submission["id"] == submission_id:
                submission["status"] = status
                submission["feedback"] = feedback.strip()
                submission["reviewed_at"] = self.now()
                self._save("submissions")
                return

    def add_review(self, student_id, course_id, rating, text):
        if any(r["student_id"] == student_id and r["course_id"] == course_id for r in self.data["reviews"]):
            return False, "You have already shared a review for this course."
        self.data["reviews"].append({"id": self._id("REV"), "student_id": student_id,
            "course_id": course_id, "rating": rating, "text": text.strip(), "created_at": self.now()})
        self._save("reviews")
        return True, "Thank you for sharing your experience!"

    def user_name(self, user_id):
        return next((u["name"] for u in self.data["users"] if u["id"] == user_id), "Learner")


# ------------------------------- Presentation -------------------------------
def apply_theme():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@500;600;700&display=swap');
    :root { --ink:#172b2b; --muted:#75817b; --gold:#bd995f; --paper:#f5f4ef; --line:#e7e5dc; }
    html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
    .stApp { background:#f7f6f1; color:#18251f; }
    [data-testid="stSidebar"] { background:#172b2b; border-right:1px solid #263d3b; }
    [data-testid="stSidebar"] * { color:#f5f4ef !important; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color:#c8d0ca !important; }
    h1,h2,h3 { color:#18251f; letter-spacing:-.035em; }
    h1,h2 { font-family:'Playfair Display',serif; }
    [data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3 { color:#f5f4ef; }
    .eyebrow { color:#9a7442; text-transform:uppercase; font-weight:700; font-size:.72rem; letter-spacing:.18em; margin-bottom:.35rem; }
    .hero { border-radius:24px; padding:2.5rem 2.7rem; color:#f7f5ed; background:linear-gradient(120deg,#172b2b 0%,#25413e 58%,#4e6659 100%); box-shadow:0 20px 50px #17312b20; position:relative; overflow:hidden; }
    .hero:after { content:'✦'; position:absolute; right:7%; top:-45%; font-size:17rem; color:#ffffff0b; }
    .hero h1 { color:#fffaf0; font-size:2.6rem; margin:.25rem 0 .6rem; }
    .hero p { color:#d5ded6; max-width:620px; font-size:1.04rem; }
    .hero-tag { color:#d6bb87; letter-spacing:.16em; font-weight:700; font-size:.7rem; text-transform:uppercase; }
    .metric-card { background:#fffefa; border:1px solid #e8e5da; border-left:3px solid #b48e54; border-radius:16px; padding:1.05rem 1.2rem; min-height:104px; box-shadow:0 8px 24px rgba(26,46,41,.07); }
    .metric-label { color:#78817a; font-size:.77rem; text-transform:uppercase; letter-spacing:.1em; font-weight:700; }
    .metric-value { color:#172b2b; font-family:'Playfair Display',serif; font-size:1.85rem; font-weight:600; margin:.3rem 0 0; }
    .dashboard-banner { display:flex; align-items:center; justify-content:space-between; gap:1.5rem; padding:1.4rem 1.65rem; margin:.7rem 0 1.2rem; border-radius:18px; color:#f7f5ed; background:linear-gradient(112deg,#18312f,#294b43); box-shadow:0 12px 30px rgba(23,49,43,.12); }
    .dashboard-banner-label { color:#d5bb87; font-size:.68rem; font-weight:800; letter-spacing:.16em; text-transform:uppercase; }
    .dashboard-banner-title { color:#fffaf0; font-family:'Playfair Display',serif; font-size:1.45rem; line-height:1.2; margin:.25rem 0; }
    .dashboard-banner-copy { color:#d2ddd5; font-size:.87rem; }
    .dashboard-banner-stat { text-align:right; min-width:105px; padding-left:1rem; border-left:1px solid rgba(255,255,255,.2); }
    .dashboard-banner-stat strong { display:block; font-family:'Playfair Display',serif; color:#fffaf0; font-size:1.8rem; }
    .dashboard-banner-stat span { color:#d2ddd5; font-size:.72rem; }
    .dashboard-section-title { display:flex; align-items:baseline; justify-content:space-between; margin:.5rem 0 .75rem; }
    .dashboard-section-title h3 { margin:0; font-family:'Playfair Display',serif; }
    .dashboard-section-title span { color:#75817b; font-size:.78rem; }
    .dashboard-row { display:flex; align-items:center; justify-content:space-between; gap:1rem; padding:.78rem .9rem; margin:.45rem 0; border:1px solid #e8e5da; border-radius:12px; background:#fffefa; }
    .dashboard-row-title { color:#24352e; font-weight:700; font-size:.88rem; }
    .dashboard-row-meta { color:#78817a; font-size:.76rem; margin-top:.16rem; }
    .status-tag { display:inline-block; padding:.28rem .6rem; border-radius:99px; background:#f2ead8; color:#795b2d; font-size:.7rem; font-weight:800; white-space:nowrap; }
    .status-tag-green { background:#e4eee8; color:#315d48; }
    .status-tag-blue { background:#e6edf2; color:#34566b; }
    .dashboard-empty { padding:1.15rem; border:1px dashed #cfd7ce; border-radius:14px; background:#fbfcf9; color:#65746b; font-size:.87rem; }
    .student-course-card { background:#fffefa; border:1px solid #e8e5da; border-left:4px solid #648b83; border-radius:15px; padding:1.05rem 1.2rem; margin:.45rem 0; }
    .student-course-card h4 { color:#24352e; font-family:'Playfair Display',serif; margin:0 0 .25rem; }
    .student-course-card p { color:#75817b; font-size:.82rem; margin:.15rem 0 .65rem; }
    .dashboard-table { width:100%; border-collapse:collapse; background:#fffefa; border:1px solid #e6e5dc; border-radius:12px; overflow:hidden; font-size:.82rem; }
    .dashboard-table th { padding:.72rem .85rem; background:#edf1eb; color:#40544a; text-align:left; font-size:.7rem; text-transform:uppercase; letter-spacing:.08em; }
    .dashboard-table td { padding:.72rem .85rem; border-top:1px solid #eeede7; color:#3e4c44; }
    .dashboard-table tr:hover td { background:#fafaf6; }
    .course-card { min-height:260px; background:#fffefa; border:1px solid #e8e5da; border-radius:20px; padding:1.3rem; box-shadow:0 10px 30px #152b2410; }
    .course-icon { font-size:1.25rem; }
    .course-card h3 { margin:.6rem 0 .35rem; font-family:'Playfair Display',serif; font-size:1.35rem; }
    .course-meta { color:#78817a; font-size:.84rem; margin:.3rem 0; }
    .course-desc { color:#58655e; font-size:.91rem; line-height:1.55; min-height:56px; }
    .pill { display:inline-block; padding:.3rem .65rem; background:#edf1eb; color:#405c4c; border-radius:99px; font-size:.72rem; font-weight:700; }
    .review-card { background:#fffefa; border:1px solid #e8e5da; border-radius:16px; padding:1.2rem; margin:.55rem 0; }
    .review-stars { color:#b38b4e; letter-spacing:.1em; }
    .section-note { color:#75817b; font-size:.91rem; margin-top:-.6rem; }
    div.stButton > button[kind="primary"] { background:#b48e54 !important; border:1px solid #a7824d !important; color:#ffffff !important; border-radius:10px; min-height:46px; font-weight:700; box-shadow:0 8px 18px rgba(180,142,84,.18); }
    div.stButton > button[kind="primary"] * { color:#ffffff !important; }
    div.stButton > button[kind="secondary"] { background:#ffffff !important; border:1px solid #d8ddd6 !important; color:#1d2a24 !important; border-radius:10px; min-height:44px; font-weight:700; }
    div.stButton > button[kind="secondary"] * { color:#1d2a24 !important; }
    div.stButton > button { border-radius:10px; color:#1d2a24 !important; background:#ffffff !important; }
    div.stButton > button p, div.stButton > button span { color:inherit !important; }
    div[data-testid="stForm"] { background:#ffffff; border:1px solid #e4e6df; padding:1.35rem 1.4rem; border-radius:18px; box-shadow:0 16px 44px rgba(32,45,38,.08); }
    div[data-baseweb="input"] input,
    div[data-baseweb="input"] textarea,
    div[data-baseweb="base-input"] input,
    div[data-baseweb="textarea"] textarea,
    input[type="text"], input[type="password"], input[type="email"], textarea { background:#ffffff !important; color:#17251f !important; -webkit-text-fill-color:#17251f !important; caret-color:#17251f; border-color:#9da7a0 !important; }
    div[data-testid="stTextInput"] label,
    div[data-testid="stTextArea"] label,
    div[data-testid="stSelectbox"] label,
    div[data-testid="stNumberInput"] label,
    div[data-testid="stFileUploader"] label,
    div[data-testid="stRadio"] label,
    div[data-testid="stSlider"] label,
    div[data-testid="stForm"] label { color:#1d2a24 !important; font-weight:700 !important; font-size:.92rem !important; }
    div[data-testid="stTextInput"] input::placeholder,
    div[data-testid="stTextArea"] textarea::placeholder { color:#7f8983 !important; -webkit-text-fill-color:#7f8983 !important; opacity:1; }
    div[data-baseweb="select"] > div { background:#ffffff !important; color:#17251f !important; }
    div[data-baseweb="select"] span { color:#17251f !important; }
    div[data-testid="stRadio"] div[role="radiogroup"] label p { color:#1d2a24 !important; font-weight:600; }
    [data-testid="stForm"] p, [data-testid="stForm"] span { color:#1d2a24; }
    .landing-brand { font-family:'Playfair Display',serif; font-size:1.25rem; font-weight:700; color:#172b2b; }
    .landing-brand span { color:#b48e54; }
    .landing-hero { min-height:410px; border-radius:24px; padding:3.2rem 3.6rem; background:linear-gradient(115deg,rgba(23,43,43,.97),rgba(36,66,61,.88)); color:#f8f5ec; box-shadow:0 20px 48px rgba(23,49,43,.12); overflow:hidden; position:relative; }
    .landing-hero:after { content:'✦'; position:absolute; right:-2rem; bottom:-10rem; font-size:22rem; color:#ffffff08; }
    .landing-hero-grid { display:grid; grid-template-columns:minmax(0,1.55fr) minmax(260px,.68fr); gap:2.4rem; align-items:center; position:relative; z-index:2; }
    .landing-hero h1 { color:#fffaf1; font-size:3.45rem; line-height:1.02; max-width:620px; margin:.5rem 0 1rem; }
    .landing-hero p { color:#d4ddd6; font-size:1.12rem; line-height:1.7; max-width:620px; }
    .hero-feature-panel { background:rgba(255,255,255,.96); border:1px solid rgba(255,255,255,.7); border-radius:22px; padding:1.35rem; color:#172b2b; box-shadow:0 20px 50px rgba(10,28,24,.22); }
    .hero-feature-top { display:flex; align-items:center; justify-content:space-between; margin-bottom:1rem; }
    .hero-feature-label { color:#9a7442; font-size:.68rem; font-weight:800; letter-spacing:.16em; }
    .hero-feature-icon { width:42px;height:42px;border-radius:50%;display:grid;place-items:center;background:#edf1eb;color:#405c4c;font-size:1.15rem; }
    .hero-feature-panel h3 { font-family:'Playfair Display',serif; color:#172b2b; font-size:1.45rem; margin:.2rem 0 .55rem; }
    .hero-feature-panel p { color:#69766f; font-size:.9rem; line-height:1.55; margin:0 0 1rem; }
    .hero-feature-list { border-top:1px solid #e8e5da; padding-top:.8rem; }
    .hero-feature-row { display:flex;justify-content:space-between;gap:1rem;padding:.42rem 0;font-size:.82rem;color:#526159; }
    .hero-feature-row strong { color:#172b2b; }
    .landing-stats { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin:1.2rem 0 3.5rem; }
    .landing-stat { background:#fffefa; border:1px solid #e8e5da; border-radius:16px; padding:1.2rem; }
    .landing-stat strong { display:block; font-family:'Playfair Display',serif; font-size:1.8rem; color:#172b2b; }
    .landing-stat span { color:#78817a; font-size:.82rem; }
    .feature-card { height:210px; background:#fffefa; border:1px solid #e8e5da; border-radius:20px; padding:1.5rem; }
    .feature-card .feature-icon { font-size:1.55rem; color:#b48e54; }
    .feature-card h3 { font-family:'Playfair Display',serif; margin:.8rem 0 .45rem; }
    .feature-card p { color:#69766f; line-height:1.55; }

    [data-testid="stSidebar"] [data-testid="stRadio"] { width:100%; }
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] { width:100%; gap:.35rem; }
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label {
      width:100%; min-height:44px; margin:0; padding:.72rem .85rem;
      display:flex; align-items:center; border-radius:10px;
      background:rgba(255,255,255,.045); border:1px solid rgba(255,255,255,.055);
    }
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label p,
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label span,
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label div {
      color:#f7f5ec !important; opacity:1 !important; visibility:visible !important;
      font-size:.92rem !important; font-weight:600 !important; line-height:1.25;
    }
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) {
      background:#d4b77c !important; border-color:#d4b77c !important;
    }
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) p,
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) span,
    [data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) div {
      color:#172b2b !important;
    }

    [data-testid="block-container"] {
      max-width:1180px;
      margin:0 auto;
      padding-top:1.25rem;
      padding-bottom:3rem;
    }
    [data-testid="stHeader"] { height:0; }

    @media (max-width: 1100px) {
      [data-testid="block-container"] { max-width:980px; }
      .landing-hero { min-height:390px; padding:2.8rem 3rem; }
      .landing-hero-grid { grid-template-columns:minmax(0,1.45fr) minmax(240px,.55fr); gap:1.6rem; }
      .landing-hero h1 { font-size:3rem; }
      .hero-feature-panel { padding:1.1rem; }
    }
    @media (max-width: 900px) {
      [data-testid="block-container"] { max-width:760px; padding-left:1rem; padding-right:1rem; }
      .landing-hero { min-height:auto; padding:2.6rem 2rem; }
      .landing-hero-grid { grid-template-columns:1fr; gap:1.8rem; }
      .landing-hero h1 { font-size:2.65rem; }
      .hero-feature-panel { max-width:520px; }
      .landing-stats { grid-template-columns:repeat(2,1fr); }
    }
    """, unsafe_allow_html=True)


def metric_card(label, value):
    st.markdown(f'<div class="metric-card"><div class="metric-label">{label}</div><div class="metric-value">{value}</div></div>', unsafe_allow_html=True)


def page_heading(kicker, title, subtitle=""):
    st.markdown(f'<div class="eyebrow">{html.escape(kicker)}</div><h1 style="margin-top:0">{html.escape(title)}</h1>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<p class="section-note">{html.escape(subtitle)}</p>', unsafe_allow_html=True)


def course_label(course):
    return f"{course['title']}  ·  {course['category']}"


# --------------------------------- Screens ----------------------------------
def open_auth(mode="Sign in"):
    st.session_state["show_auth"] = True
    st.session_state["auth_mode"] = mode
    st.rerun()


def landing_page(portal):
    """Public-facing overview shown before a visitor signs in."""
    nav_brand, nav_login, nav_join = st.columns([6, 1, 1.35], vertical_alignment="center")
    with nav_brand:
        st.markdown('<div class="landing-brand">✦ Aurelia <span>Academy</span></div>', unsafe_allow_html=True)
    with nav_login:
        if st.button("Sign in", use_container_width=True):
            open_auth("Sign in")
    with nav_join:
        if st.button("Get started", type="primary", use_container_width=True):
            open_auth("Create account")

    featured = portal.data["courses"][0] if portal.data["courses"] else None
    featured_title = html.escape(featured["title"] if featured else "A new learning path")
    featured_category = html.escape(featured.get("category", "Curated course") if featured else "Curated course")
    featured_duration = html.escape(featured.get("duration", "Self-paced") if featured else "Self-paced")
    featured_level = html.escape(featured.get("level", "All levels") if featured else "All levels")
    featured_instructor = html.escape(featured.get("instructor", "Academy faculty") if featured else "Academy faculty")

    st.markdown(f"""
    <div class="landing-hero">
      <div class="landing-hero-grid">
        <div>
          <div class="hero-tag">A considered way to learn</div>
          <h1>Make room for<br>your next chapter.</h1>
          <p>Expert-led courses, thoughtful resources and a learning community designed to help you do meaningful work — at a pace that feels like yours.</p>
          <div style="margin-top:1.6rem;color:#d9c293;font-weight:600;letter-spacing:.04em">Learn with intention &nbsp; · &nbsp; Grow with confidence</div>
        </div>
        <div class="hero-feature-panel">
          <div class="hero-feature-top">
            <div class="hero-feature-label">FEATURED PATH</div>
            <div class="hero-feature-icon">✦</div>
          </div>
          <h3>{featured_title}</h3>
          <p>{featured_category} · Learn through clear lessons and practical, portfolio-ready work.</p>
          <div class="hero-feature-list">
            <div class="hero-feature-row"><span>Duration</span><strong>{featured_duration}</strong></div>
            <div class="hero-feature-row"><span>Level</span><strong>{featured_level}</strong></div>
            <div class="hero-feature-row"><span>Faculty</span><strong>{featured_instructor}</strong></div>
          </div>
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    hero_cta, hero_secondary, _ = st.columns([1.55, 1.45, 5])
    with hero_cta:
        if st.button("Explore your next course  →", key="hero_join", type="primary", use_container_width=True):
            open_auth("Create account")
    with hero_secondary:
        if st.button("I already have an account", key="hero_login", use_container_width=True):
            open_auth("Sign in")

    student_count = sum(u.get("role") == "student" for u in portal.data["users"])
    completion_count = sum(e.get("status") == "Completed" for e in portal.data["enrollments"])
    review_count = len(portal.data["reviews"])
    st.markdown(f'''<div class="landing-stats">
      <div class="landing-stat"><strong>{len(portal.data['courses'])}+</strong><span>Curated courses</span></div>
      <div class="landing-stat"><strong>{student_count}+</strong><span>Registered learners</span></div>
      <div class="landing-stat"><strong>{completion_count}+</strong><span>Learning milestones</span></div>
      <div class="landing-stat"><strong>{review_count}+</strong><span>Community reviews</span></div>
    </div>''', unsafe_allow_html=True)

    st.markdown('<div class="eyebrow">A PLACE TO BEGIN</div><h2>Learning that feels personal.</h2><p class="section-note">Thoughtful course design and the right support, from your first lesson to your final project.</p>', unsafe_allow_html=True)
    features = [
        ("✦", "Learn from practitioners", "Build practical skills with clear course pathways, expert faculty and focused learning milestones."),
        ("▤", "Keep everything close", "Access instructor notes, readings and assignment briefs in one organized course library."),
        ("↗", "Make your progress visible", "Track your learning journey, celebrate completions and share what you learned with future students."),
        ("◈", "A space for every role", "Students focus on learning while administrators manage courses, requests, resources and submissions."),
    ]
    feature_columns = st.columns(4, gap="medium")
    for column, (icon, title, description) in zip(feature_columns, features):
        with column:
            st.markdown(f'<div class="feature-card"><div class="feature-icon">{icon}</div><h3>{title}</h3><p>{description}</p></div>', unsafe_allow_html=True)

    st.markdown('<div style="height:3rem"></div><div class="eyebrow">THE COURSE COLLECTION</div><h2>Find your next spark.</h2><p class="section-note">A first look at the learning experiences available in the academy.</p>', unsafe_allow_html=True)
    courses = portal.data["courses"][:3]
    if courses:
        course_columns = st.columns(3, gap="large")
        for column, course in zip(course_columns, courses):
            with column:
                st.markdown(f'''<div class="course-card" style="border-top:4px solid {html.escape(course.get('color','#b99561'))}">
                  <span class="pill">{html.escape(course.get('category','General'))}</span>
                  <h3>{html.escape(course['title'])}</h3>
                  <div class="course-desc">{html.escape(course.get('description',''))}</div>
                  <div class="course-meta">{html.escape(course.get('level','All levels'))} &nbsp; · &nbsp; {html.escape(course.get('duration','Self-paced'))}</div>
                  <div class="course-meta">Faculty &nbsp; {html.escape(course.get('instructor','Academy faculty'))}</div>
                  <div style="font-weight:700;margin-top:.7rem;color:#172b2b">₹{float(course.get('fee',0)):,.0f}</div>
                </div>''', unsafe_allow_html=True)
    else:
        st.info("New courses are being prepared. Check back soon.")
    browse_col, _ = st.columns([1.6, 5])
    with browse_col:
        if st.button("Join to explore all courses  →", key="browse_courses", use_container_width=True):
            open_auth("Create account")

    st.markdown('<div style="height:3rem"></div><div class="eyebrow">YOUR LEARNING, IN FOUR STEPS</div><h2>From curious to capable.</h2><p class="section-note">A simple path that keeps the focus where it belongs: on your growth.</p>', unsafe_allow_html=True)
    steps = [
        ("01", "Find your course", "Browse the collection and choose a subject that inspires you."),
        ("02", "Request your place", "Create a student account and send an enrollment request."),
        ("03", "Learn and create", "Use instructor notes, complete course work and submit assignments."),
        ("04", "Celebrate progress", "Mark your course complete and leave a review for the community."),
    ]
    step_columns = st.columns(4, gap="medium")
    for column, (number, title, description) in zip(step_columns, steps):
        with column:
            st.markdown(f'<div class="process-card"><div class="process-number">{number}</div><h3>{title}</h3><p style="color:#69766f;line-height:1.55">{description}</p></div>', unsafe_allow_html=True)

    st.markdown('<div style="height:2rem"></div><div class="eyebrow">BUILT FOR THE WHOLE CLASSROOM</div><h2>One academy. Two thoughtful workspaces.</h2>', unsafe_allow_html=True)
    admin_col, student_col = st.columns(2, gap="large")
    with admin_col:
        st.markdown('''<div class="course-card" style="min-height:220px;border-left:4px solid #b99561"><span class="pill">ADMIN WORKSPACE</span><h3>Run the academy with clarity.</h3><p class="course-desc">Publish and refine courses, review enrollment requests, share learning materials, monitor submissions and see enrollment insights in visual dashboards.</p></div>''', unsafe_allow_html=True)
    with student_col:
        st.markdown('''<div class="course-card" style="min-height:220px;border-left:4px solid #648b83"><span class="pill">STUDENT WORKSPACE</span><h3>Keep your learning moving.</h3><p class="course-desc">Discover courses, track requests and completion, download class notes, upload assignments and share a review after completing a course.</p></div>''', unsafe_allow_html=True)

    st.markdown('<div style="height:2rem"></div><div class="eyebrow">FROM OUR LEARNERS</div><h2>Good learning stays with you.</h2>', unsafe_allow_html=True)
    if portal.data["reviews"]:
        show_reviews(portal, limit=3)
    else:
        st.markdown('<div class="review-card"><div class="review-stars">★★★★★</div><div style="margin:.55rem 0;color:#43524b">Your learning story could be the first one shared here. Complete a course and tell the next learner what made a difference.</div><div style="font-size:.8rem;color:#78817a">Aurelia Academy · Learner community</div></div>', unsafe_allow_html=True)

    st.markdown('''<div class="cta-band"><div class="eyebrow">YOUR NEXT CHAPTER STARTS HERE</div><h2>Curiosity looks good on you.</h2><p style="color:#58655e">Find a course, meet a community and make progress you can feel proud of.</p></div>''', unsafe_allow_html=True)
    final_left, final_right, _ = st.columns([1.4, 1.4, 4])
    with final_left:
        if st.button("Create your student account", key="final_signup", type="primary", use_container_width=True):
            open_auth("Create account")
    with final_right:
        if st.button("Sign in to your studio", key="final_signin", use_container_width=True):
            open_auth("Sign in")
    st.markdown('<div style="text-align:center;padding:2.5rem 0 1rem;color:#78817a;font-size:.82rem">✦ Aurelia Academy &nbsp; · &nbsp; Thoughtful learning. Measurable growth.</div>', unsafe_allow_html=True)


def auth_screen(portal):
    back_col, _ = st.columns([1.5, 6])
    with back_col:
        if st.button("← Back to homepage"):
            st.session_state["show_auth"] = False
            st.rerun()
    left, right = st.columns([1.13, .87], gap="large", vertical_alignment="center")
    with left:
        st.markdown("""
        <div class="hero">
          <div class="hero-tag">AURELIA ACCOUNT</div>
          <h1>Learning that feels<br>made for you.</h1>
          <p>Join thoughtful courses, keep every resource close and build a learning journey you can return to.</p>
          <div style="margin-top:1.6rem;padding-top:1.1rem;border-top:1px solid rgba(255,255,255,.13);color:#edf1eb">
            <div style="margin:.45rem 0">✦ &nbsp; Curated faculty-led courses</div>
            <div style="margin:.45rem 0">✦ &nbsp; Notes, assignments and progress</div>
            <div style="margin:.45rem 0">✦ &nbsp; One simple learning workspace</div>
          </div>
        </div>
        """, unsafe_allow_html=True)
        st.write("")
        a, b, c = st.columns(3)
        with a: metric_card("Curated courses", len(portal.data["courses"]))
        with b: metric_card("Learning, your way", "24/7")
        with c: metric_card("Made for progress", "✦")
    with right:
        st.markdown('<div class="eyebrow">AURELIA ACADEMY</div>', unsafe_allow_html=True)
        st.header("Welcome to your studio")
        mode = st.radio("Choose account action", ["Sign in", "Create account"], horizontal=True,
                        key="auth_mode", label_visibility="collapsed")
        if mode == "Sign in":
            with st.form("login_form"):
                email = st.text_input("Email address", placeholder="you@example.com")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Enter your studio", type="primary", use_container_width=True)
            if submitted:
                user = portal.authenticate(email, password)
                if user:
                    st.session_state["user"] = user
                    st.session_state["show_auth"] = False
                    st.rerun()
                st.error("We couldn't match those details. Please try again.")
        else:
            account_type = st.radio("Account type", ["Student", "Administrator"], horizontal=True)
            with st.form("register_form"):
                name = st.text_input("Full name")
                email = st.text_input("Email address", key="register_email")
                password = st.text_input("Create a password", type="password", key="register_password")
                confirm = st.text_input("Confirm password", type="password")
                admin_key = ""
                if account_type == "Administrator":
                    admin_key = st.text_input("Academy admin access key", type="password")
                    st.caption("The admin access key is issued by the academy owner and is required to create an administrator account.")
                submitted = st.form_submit_button("Create my account", type="primary", use_container_width=True)
            if submitted:
                if not name.strip() or "@" not in email or len(password) < 8:
                    st.error("Add your name, a valid email and a password of at least 8 characters.")
                elif password != confirm:
                    st.error("Those passwords don't match yet.")
                else:
                    role = "admin" if account_type == "Administrator" else "student"
                    ok, message = portal.register(name, email, password, role, admin_key)
                    if ok:
                        if role == "admin":
                            st.session_state["user"] = portal.authenticate(email, password)
                            st.session_state["show_auth"] = False
                            st.rerun()
                        st.success(message)
                        st.info("Switch to Sign in above to enter your new account.")
                    else:
                        st.error(message)


def sidebar(user):
    person = Administrator(user["id"], user["name"], user["email"]) if user["role"] == "admin" else Student(user["id"], user["name"], user["email"])
    with st.sidebar:
        st.markdown('<div style="font-size:.7rem;letter-spacing:.2em;color:#d4b77c;font-weight:700">✦ AURELIA ACADEMY</div>', unsafe_allow_html=True)
        st.markdown(f"### {person.dashboard_title()}")
        st.markdown(f"Signed in as **{person.name}**")
        st.divider()
        if user["role"] == "admin":
            page = st.radio("Workspace", ["Overview", "Course management", "Enrollment requests", "Learning materials", "Assignments", "Student reviews"], key="admin_workspace", label_visibility="collapsed")
        else:
            page = st.radio("Workspace", ["My dashboard", "Explore courses", "My learning", "Learning library", "Assignments", "Reviews"], key="student_workspace", label_visibility="collapsed")
        st.divider()
        st.caption("Thoughtful learning. Measurable growth.")
        if st.button("Sign out", use_container_width=True):
            st.session_state.pop("user", None)
            st.rerun()
    return page


def admin_overview(portal):
    page_heading("ADMINISTRATOR DASHBOARD", "Academy operations", "Monitor learner activity, keep requests moving and see how your course catalog is performing.")
    users = portal.data["users"]
    courses = portal.data["courses"]
    enrollments = portal.data["enrollments"]
    submissions = portal.data["submissions"]
    students = [u for u in users if u.get("role") == "student"]
    active_enrollments = [e for e in enrollments if e.get("status") in ("Pending", "Approved", "Completed")]
    pending_enrollments = [e for e in enrollments if e.get("status") == "Pending"]
    pending_submissions = [s for s in submissions if s.get("status", "Submitted") in ("Submitted", "Needs revision")]
    completed_enrollments = [e for e in enrollments if e.get("status") == "Completed"]
    completion_rate = round(100 * len(completed_enrollments) / len(active_enrollments)) if active_enrollments else 0

    st.markdown(f'''<div class="dashboard-banner">
      <div><div class="dashboard-banner-label">ACADEMY SNAPSHOT</div>
      <div class="dashboard-banner-title">Your learning community, at a glance.</div>
      <div class="dashboard-banner-copy">Keep an eye on approvals, assignments and course outcomes.</div></div>
      <div class="dashboard-banner-stat"><strong>{completion_rate}%</strong><span>Course completion</span></div>
    </div>''', unsafe_allow_html=True)

    c1, c2, c3, c4 = st.columns(4)
    with c1: metric_card("Registered learners", len(students))
    with c2: metric_card("Published courses", len(courses))
    with c3: metric_card("Awaiting approval", len(pending_enrollments))
    with c4: metric_card("Assignments to review", len(pending_submissions))
    st.write("")
    left, right = st.columns([1.15, .85], gap="large")
    with left:
        st.markdown('<div class="dashboard-section-title"><h3>Enrollment by course</h3><span>Requests by current status</span></div>', unsafe_allow_html=True)
        course_totals = {}
        for enrollment in enrollments:
            if enrollment.get("status") == "Cancelled":
                continue
            course = portal.course(enrollment["course_id"])
            course_title = course["title"] if course else "Archived course"
            course_totals[course_title] = course_totals.get(course_title, 0) + 1
        if course_totals:
            st.bar_chart({"Course": list(course_totals.keys()), "Enrollments": list(course_totals.values())},
                x="Course", y="Enrollments", color="#537867", height=300)
        else:
            st.info("Enrollment activity will appear here after the first student request.")
    with right:
        st.markdown('<div class="dashboard-section-title"><h3>Learner journey</h3><span>Enrollment status</span></div>', unsafe_allow_html=True)
        statuses = ["Pending", "Approved", "Completed", "Rejected"]
        counts = [sum(e["status"] == status for e in enrollments) for status in statuses]
        if sum(counts):
            st.bar_chart({"Status": statuses, "Learners": counts}, x="Status", y="Learners",
                color="#b48e54", height=300)
        else:
            st.info("Status breakdown will appear after students start enrolling.")

    st.markdown('<div class="dashboard-section-title"><h3>Action queue</h3><span>Items that may need your attention</span></div>', unsafe_allow_html=True)
    action_left, action_right = st.columns(2, gap="large")
    with action_left:
        st.markdown(f'<div class="dashboard-section-title"><h4>Enrollment requests</h4><span>{len(pending_enrollments)} pending</span></div>', unsafe_allow_html=True)
        if pending_enrollments:
            for enrollment in pending_enrollments[:4]:
                learner_name = html.escape(portal.user_name(enrollment["student_id"]))
                course = portal.course(enrollment["course_id"]) or {"title": "Archived course"}
                course_title = html.escape(course["title"])
                st.markdown(f'<div class="dashboard-row"><div><div class="dashboard-row-title">{learner_name}</div><div class="dashboard-row-meta">{course_title}</div></div><span class="status-tag">Needs approval</span></div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="dashboard-empty">All caught up. New enrollment requests will appear here.</div>', unsafe_allow_html=True)
    with action_right:
        st.markdown(f'<div class="dashboard-section-title"><h4>Assignment reviews</h4><span>{len(pending_submissions)} to review</span></div>', unsafe_allow_html=True)
        if pending_submissions:
            for submission in pending_submissions[:4]:
                learner_name = html.escape(portal.user_name(submission["student_id"]))
                title = html.escape(submission["title"])
                st.markdown(f'<div class="dashboard-row"><div><div class="dashboard-row-title">{title}</div><div class="dashboard-row-meta">{learner_name} · {submission.get("submitted_at", "")[:10]}</div></div><span class="status-tag status-tag-blue">{html.escape(submission.get("status", "Submitted"))}</span></div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="dashboard-empty">No assignment reviews are waiting. Student uploads will appear here.</div>', unsafe_allow_html=True)

    if courses:
        category_counts = {}
        for course in courses:
            category = course.get("category", "General")
            category_counts[category] = category_counts.get(category, 0) + 1
        st.markdown('<div class="dashboard-section-title"><h3>Course catalog by discipline</h3><span>Published catalog</span></div>', unsafe_allow_html=True)
        st.bar_chart({"Category": list(category_counts.keys()), "Courses": list(category_counts.values())},
            x="Category", y="Courses", color="#315d48", height=260)

    st.markdown('<div class="dashboard-section-title"><h3>Recently joined learners</h3><span>Latest student accounts</span></div>', unsafe_allow_html=True)
    recent = sorted(students, key=lambda u: u.get("joined_at", ""), reverse=True)[:5]
    if recent:
        table_rows = "".join(
            f'<tr><td>{html.escape(student["name"])}</td><td>{html.escape(student["email"])}</td><td>{html.escape(student.get("joined_at", "")[:10])}</td></tr>'
            for student in recent
        )
        st.markdown(f'<table class="dashboard-table"><thead><tr><th>Learner</th><th>Email</th><th>Joined</th></tr></thead><tbody>{table_rows}</tbody></table>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="dashboard-empty">New student registrations will be listed here.</div>', unsafe_allow_html=True)


def course_studio(portal):
    page_heading("COURSE STUDIO", "Shape the next learning experience", "Create, refine or retire courses from your academy catalog.")
    create_tab, manage_tab = st.tabs(["＋  Create a course", "Manage catalog"])
    with create_tab:
        with st.form("new_course"):
            title = st.text_input("Course title", placeholder="e.g. Python for curious minds")
            description = st.text_area("Course overview", height=90)
            c1, c2, c3 = st.columns(3)
            with c1: category = st.selectbox("Category", ["Programming", "Data & AI", "Development", "Design", "Business", "Creative", "Other"])
            with c2: level = st.selectbox("Level", ["Beginner", "Intermediate", "Advanced", "All levels"])
            with c3: duration = st.text_input("Duration", placeholder="8 weeks")
            c4, c5 = st.columns(2)
            with c4: fee = st.number_input("Course fee (₹)", min_value=0, step=500, value=0)
            with c5: instructor = st.text_input("Instructor / faculty")
            colors = {"Programming":"#b99561", "Data & AI":"#648b83", "Development":"#806c9e", "Design":"#bd806f", "Business":"#7183a0", "Creative":"#b17f91", "Other":"#71877c"}
            submitted = st.form_submit_button("Publish course", type="primary")
        if submitted:
            if not title.strip() or not instructor.strip() or not description.strip():
                st.error("Please add a title, an overview and an instructor.")
            else:
                portal.add_course({"title":title.strip(), "description":description.strip(), "category":category,
                    "level":level, "duration":duration.strip() or "Self-paced", "fee":float(fee),
                    "instructor":instructor.strip(), "color":colors[category]})
                st.success("Your new course is live in the catalog.")
                st.rerun()
    with manage_tab:
        if not portal.data["courses"]:
            st.info("No courses yet. Create your first course in the other tab.")
        for course_data in portal.data["courses"]:
            course = Course(course_data)
            with st.expander(f"{course.title}  ·  {course.category}  ·  ₹{course.fee:,.0f}"):
                with st.form(f"edit_{course.id}"):
                    title = st.text_input("Title", course.title)
                    description = st.text_area("Overview", course.description)
                    c1,c2,c3 = st.columns(3)
                    with c1: category = st.text_input("Category", course.category)
                    with c2: duration = st.text_input("Duration", course.duration)
                    with c3: fee = st.number_input("Fee (₹)", min_value=0.0, value=course.fee, step=500.0)
                    instructor = st.text_input("Instructor", course.instructor)
                    save = st.form_submit_button("Save changes")
                if save:
                    portal.update_course(course.id, {"title":title.strip(), "description":description.strip(), "category":category.strip() or "General", "duration":duration.strip() or "Self-paced", "fee":float(fee), "instructor":instructor.strip()})
                    st.success("Course details updated.")
                    st.rerun()
                if st.button("Remove this course", key=f"delete_{course.id}"):
                    try:
                        portal.delete_course(course.id)
                        st.success("Course removed from the catalog.")
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))


def enrollment_desk(portal):
    page_heading("ENROLLMENT DESK", "Guide each learner into the right room", "Review requests and keep the cohort journey moving.")
    enrollments = portal.data["enrollments"]
    if not enrollments:
        st.info("Enrollment requests will arrive here when students join a course.")
        return
    filters = st.multiselect("Filter by status", ["Pending", "Approved", "Completed", "Rejected", "Cancelled"], default=["Pending", "Approved"])
    shown = [e for e in enrollments if e["status"] in filters]
    for enrollment in shown:
        student = next((u for u in portal.data["users"] if u["id"] == enrollment["student_id"]), {})
        course = portal.course(enrollment["course_id"]) or {"title":"Archived course"}
        with st.container(border=True):
            left, middle, right = st.columns([1.2, 1.2, 1])
            with left:
                st.markdown(f"**{student.get('name','Learner')}**")
                st.caption(student.get("email", ""))
            with middle:
                st.markdown(f"{course['title']}")
                st.caption(f"Requested {enrollment.get('created_at','')[:10]} · {enrollment['id']}")
            with right:
                st.markdown(f"**{enrollment['status']}**")
                if enrollment["status"] == "Pending":
                    approve, reject = st.columns(2)
                    with approve:
                        if st.button("Approve", key=f"approve_{enrollment['id']}", type="primary"):
                            portal.set_enrollment_status(enrollment["id"], "Approved")
                            st.rerun()
                    with reject:
                        if st.button("Decline", key=f"reject_{enrollment['id']}"):
                            portal.set_enrollment_status(enrollment["id"], "Rejected")
                            st.rerun()
                elif enrollment["status"] == "Approved":
                    if st.button("Mark completed", key=f"complete_{enrollment['id']}"):
                        portal.set_enrollment_status(enrollment["id"], "Completed")
                        st.rerun()


def learning_library(portal, user):
    is_admin = user["role"] == "admin"
    page_heading("LEARNING LIBRARY", "A home for the good stuff", "Share class notes and assignment briefs, all organized by course.")
    courses = portal.data["courses"]
    if is_admin:
        with st.expander("＋ Add notes or an assignment brief", expanded=True):
            if not courses:
                st.warning("Create a course before adding course material.")
            else:
                with st.form("upload_resource", clear_on_submit=True):
                    course_id = st.selectbox("Course", [course["id"] for course in courses], format_func=lambda cid: course_label(portal.course(cid)))
                    kind = st.selectbox("Material type", ["Class notes", "Assignment brief", "Reading", "Other"])
                    title = st.text_input("Title", placeholder="Week 1 · Getting started")
                    description = st.text_input("Short description", placeholder="What will students find inside?")
                    uploaded = st.file_uploader("Choose a file", type=["pdf", "doc", "docx", "ppt", "pptx", "txt", "md", "png", "jpg", "zip"])
                    submitted = st.form_submit_button("Add to learning library", type="primary")
                if submitted:
                    if not title.strip() or not uploaded:
                        st.error("Add a title and choose a file to publish this resource.")
                    else:
                        portal.add_resource(course_id, title, description, uploaded.name, uploaded.getvalue(), kind)
                        st.success("Resource added. Enrolled students can now access it.")
                        st.rerun()
    if not portal.data["resources"]:
        st.info("Course notes and assignment briefs will appear here once they are added.")
        return
    allowed = None
    if not is_admin:
        allowed = {e["course_id"] for e in portal.data["enrollments"] if e["student_id"] == user["id"] and e["status"] in ("Approved", "Completed")}
    for resource in sorted(portal.data["resources"], key=lambda r:r.get("created_at", ""), reverse=True):
        if allowed is not None and resource["course_id"] not in allowed:
            continue
        course = portal.course(resource["course_id"]) or {"title":"Archived course"}
        with st.container(border=True):
            left, right = st.columns([4,1])
            with left:
                st.markdown(f"**{resource['title']}**  ·  {resource['kind']}")
                st.caption(f"{course['title']} · {resource.get('description','')}")
                st.caption(f"{resource['filename']} · Added {resource.get('created_at','')[:10]}")
            with right:
                path = Path(resource["stored_path"])
                if path.exists():
                    st.download_button("Download", path.read_bytes(), file_name=resource["filename"], key=f"download_{resource['id']}", use_container_width=True)
                else:
                    st.warning("File unavailable")


def student_dashboard(portal, user):
    first_name = html.escape(user["name"].split()[0])
    mine = [e for e in portal.data["enrollments"] if e["student_id"] == user["id"] and e["status"] != "Cancelled"]
    active = [e for e in mine if e["status"] == "Approved"]
    completed = [e for e in mine if e["status"] == "Completed"]
    pending = [e for e in mine if e["status"] == "Pending"]
    average_progress = round(sum(int(e.get("progress", 0)) for e in active + completed) / len(active + completed)) if active or completed else 0
    st.markdown(f'''<div class="dashboard-banner">
      <div><div class="dashboard-banner-label">STUDENT LEARNING STUDIO</div>
      <div class="dashboard-banner-title">Welcome back, {first_name}.</div>
      <div class="dashboard-banner-copy">Your learning journey is gathered here—courses, progress and next steps.</div></div>
      <div class="dashboard-banner-stat"><strong>{average_progress}%</strong><span>Average progress</span></div>
    </div>''', unsafe_allow_html=True)

    c1,c2,c3,c4 = st.columns(4)
    with c1: metric_card("Active courses", len(active))
    with c2: metric_card("Awaiting approval", len(pending))
    with c3: metric_card("Completed courses", len(completed))
    with c4: metric_card("Reviews shared", sum(r["student_id"] == user["id"] for r in portal.data["reviews"]))
    st.write("")

    if active:
        st.markdown('<div class="dashboard-section-title"><h3>Continue learning</h3><span>Your approved courses</span></div>', unsafe_allow_html=True)
        for enrollment in active:
            course = portal.course(enrollment["course_id"])
            if course:
                left, right = st.columns([4, 1])
                with left:
                    st.markdown(f"**{html.escape(course['title'])}**  ·  {html.escape(course.get('instructor', 'Academy faculty'))}")
                    st.progress(int(enrollment.get("progress", 0)), text=f"{enrollment.get('progress', 0)}% course progress")
                with right:
                    st.write("")
                    if st.button("Mark complete", key=f"student_complete_{enrollment['id']}", type="primary"):
                        portal.set_enrollment_status(enrollment["id"], "Completed")
                        st.rerun()

    if pending:
        st.markdown('<div class="dashboard-section-title"><h3>Enrollment requests</h3><span>Updates from the academy</span></div>', unsafe_allow_html=True)
        for enrollment in pending:
            course = portal.course(enrollment["course_id"]) or {"title": "Course"}
            st.markdown(f'<div class="student-course-card"><h4>{html.escape(course["title"])}</h4><p>Requested {html.escape(enrollment.get("created_at", "")[:10])} · The academy team is reviewing your request.</p><span class="status-tag">Awaiting approval</span></div>', unsafe_allow_html=True)

    if completed:
        st.markdown('<div class="dashboard-section-title"><h3>Recently completed</h3><span>Milestones you have reached</span></div>', unsafe_allow_html=True)
        for enrollment in completed[:3]:
            course = portal.course(enrollment["course_id"]) or {"title": "Completed course"}
            st.markdown(f'<div class="dashboard-row"><div><div class="dashboard-row-title">{html.escape(course["title"])}</div><div class="dashboard-row-meta">Course completed · Ready to review</div></div><span class="status-tag status-tag-green">Completed</span></div>', unsafe_allow_html=True)

    if not active and not pending and not completed:
        st.markdown('<div class="dashboard-empty"><strong>Your learning journey starts with one good course.</strong><br>Browse the academy collection and request a place to get started.</div>', unsafe_allow_html=True)
    if not active:
        st.markdown('<div class="dashboard-section-title"><h3>Recommended for you</h3><span>Explore the academy catalog</span></div>', unsafe_allow_html=True)
        enrolled_course_ids = {e["course_id"] for e in mine}
        recommendations = [c for c in portal.data["courses"] if c["id"] not in enrolled_course_ids][:2]
        if recommendations:
            recommendation_columns = st.columns(2, gap="large")
            for column, course in zip(recommendation_columns, recommendations):
                with column:
                    st.markdown(f'<div class="student-course-card"><span class="pill">{html.escape(course.get("category", "General"))}</span><h4 style="margin-top:.7rem">{html.escape(course["title"])}</h4><p>{html.escape(course.get("description", ""))}</p><div class="dashboard-row-meta">{html.escape(course.get("level", "All levels"))} · {html.escape(course.get("duration", "Self-paced"))} · ₹{float(course.get("fee", 0)):,.0f}</div></div>', unsafe_allow_html=True)
            if st.button("Explore all courses", type="primary", on_click=lambda: st.session_state.update(student_workspace="Explore courses")):
                pass
        else:
            st.markdown('<div class="dashboard-empty">You have explored all available courses. New catalog additions will appear here.</div>', unsafe_allow_html=True)

    st.subheader("Loved by learners")
    show_reviews(portal, limit=3)


def explore_courses(portal, user):
    page_heading("THE COURSE COLLECTION", "Choose what you want to become", "Small cohorts, expert faculty and a clear path from curiosity to capability.")
    courses = portal.data["courses"]
    categories = ["All disciplines"] + sorted({c.get("category", "General") for c in courses})
    chosen = st.selectbox("Browse discipline", categories)
    search = st.text_input("Search the collection", placeholder="Try Python, design, data…")
    selected = [c for c in courses if (chosen == "All disciplines" or c.get("category") == chosen) and search.lower() in (c["title"] + " " + c.get("description", "") + " " + c.get("instructor", "")).lower()]
    mine = {e["course_id"]:e for e in portal.data["enrollments"] if e["student_id"] == user["id"] and e["status"] != "Cancelled"}
    if not selected:
        st.info("No courses match that search. Try another keyword or discipline.")

    for start in range(0, len(selected), 2):
        columns = st.columns(2, gap="large")
        for column, course in zip(columns, selected[start:start+2]):
            with column:
                st.markdown(
                    f'''<div class="course-card" style="border-top:4px solid {html.escape(course.get('color','#b99561'))}">
                  <span class="pill">{html.escape(course.get('category','General'))}</span>
                  <h3>{html.escape(course['title'])}</h3>
                  <div class="course-desc">{html.escape(course.get('description',''))}</div>
                  <div class="course-meta">✦ &nbsp;{html.escape(course.get('level','All levels'))} &nbsp; · &nbsp; {html.escape(course.get('duration','Self-paced'))}</div>
                  <div class="course-meta">Faculty &nbsp; {html.escape(course.get('instructor','Academy faculty'))}</div>
                  <div style="font-weight:700;margin-top:.65rem;color:#172b2b">₹{float(course.get('fee',0)):,.0f} <span style="font-weight:400;color:#78817a;font-size:.8rem">· one-time fee</span></div>
                </div>''',
                    unsafe_allow_html=True,
                )
                existing = mine.get(course["id"])
                if existing:
                    st.button(
                        f"{existing['status']} · request already sent",
                        key=f"enrolled_{course['id']}",
                        disabled=True,
                        use_container_width=True,
                    )
                elif st.button("Request a place", key=f"enroll_{course['id']}", type="primary", use_container_width=True):
                    ok, message = portal.enroll(user["id"], course["id"])
                    (st.success if ok else st.info)(message)
                    st.rerun()
    st.write("")
    st.subheader("Learner stories")
    show_reviews(portal, limit=4)


def my_learning(portal, user):
    page_heading("MY LEARNING", "Your progress, at your pace", "Approved courses unlock the library. Finish a course to share your experience.")
    mine = [e for e in portal.data["enrollments"] if e["student_id"] == user["id"] and e["status"] != "Cancelled"]
    if not mine:
        st.info("You haven't enrolled in a course yet. Visit Explore courses to find your first one.")
        return
    for enrollment in mine:
        course = portal.course(enrollment["course_id"])
        if not course:
            continue
        with st.container(border=True):
            left, middle, right = st.columns([2,1,1])
            with left:
                st.markdown(f"### {course['title']}")
                st.caption(f"{course.get('category','General')} · {course.get('instructor','Academy faculty')}")
                if enrollment["status"] in ("Approved", "Completed"):
                    st.progress(int(enrollment.get("progress", 0)), text=f"{enrollment.get('progress', 0)}% complete")
            with middle:
                st.markdown("**Enrollment**")
                st.write(enrollment["status"])
            with right:
                if enrollment["status"] == "Approved" and st.button("Mark complete", key=f"finish_{enrollment['id']}", type="primary"):
                    portal.set_enrollment_status(enrollment["id"], "Completed")
                    st.rerun()
                elif enrollment["status"] == "Pending":
                    st.caption("The academy team will review your request.")
                elif enrollment["status"] == "Rejected":
                    st.caption("This request was not approved. Contact the academy for help.")
                elif enrollment["status"] == "Completed":
                    st.success("Course completed")


def assignment_submissions(portal, user):
    page_heading("ASSIGNMENTS", "Put your learning into practice", "Upload your work securely, or review the submissions received by the academy.")
    is_admin = user["role"] == "admin"
    if is_admin:
        submissions = sorted(portal.data["submissions"], key=lambda s:s.get("submitted_at", ""), reverse=True)
        if not submissions:
            st.info("Student assignment uploads will appear here.")
        for item in submissions:
            learner = portal.user_name(item["student_id"])
            course = portal.course(item["course_id"]) or {"title":"Archived course"}
            with st.container(border=True):
                left,right=st.columns([4,1])
                with left:
                    st.markdown(f"**{item['title']}**  ·  {learner}")
                    st.caption(f"{course['title']} · {item['filename']} · {item.get('submitted_at','')[:16].replace('T',' ')}")
                with right:
                    path=Path(item["stored_path"])
                    if path.exists(): st.download_button("Download", path.read_bytes(), file_name=item["filename"], key=f"submission_dl_{item['id']}", use_container_width=True)
                with st.form(f"review_submission_{item['id']}"):
                    review_col, feedback_col, save_col = st.columns([1.2, 3, 1])
                    with review_col:
                        status = st.selectbox("Review status", ["Submitted", "Reviewed", "Needs revision", "Accepted"],
                            index=["Submitted", "Reviewed", "Needs revision", "Accepted"].index(item.get("status", "Submitted")),
                            key=f"submission_status_{item['id']}")
                    with feedback_col:
                        feedback = st.text_input("Feedback for student", value=item.get("feedback", ""),
                            key=f"submission_feedback_{item['id']}", placeholder="Add a helpful note…")
                    with save_col:
                        st.write("")
                        save_review = st.form_submit_button("Save review", type="primary", use_container_width=True)
                    if save_review:
                        portal.review_submission(item["id"], status, feedback)
                        st.success("Assignment review saved.")
                        st.rerun()
        return
    approved = [e for e in portal.data["enrollments"] if e["student_id"] == user["id"] and e["status"] in ("Approved", "Completed")]
    course_ids = list(dict.fromkeys(e["course_id"] for e in approved))
    if not course_ids:
        st.info("Approved course enrollment is needed before you can submit assignments.")
        return
    with st.form("assignment_upload", clear_on_submit=True):
        course_id=st.selectbox("Course", course_ids, format_func=lambda cid: course_label(portal.course(cid)))
        title=st.text_input("Assignment name", placeholder="Module 2 · Data model")
        file=st.file_uploader("Your work", type=["pdf","doc","docx","ppt","pptx","txt","py","ipynb","zip","png","jpg"])
        submitted=st.form_submit_button("Submit assignment", type="primary")
    if submitted:
        if not title.strip() or not file:
            st.error("Add an assignment name and choose a file.")
        else:
            portal.add_submission(user["id"], course_id, title, file.name, file.getvalue())
            st.success("Your work has been submitted to the academy.")
            st.rerun()
    own = [s for s in portal.data["submissions"] if s["student_id"] == user["id"]]
    if own:
        st.subheader("Your recent submissions")
        for item in sorted(own, key=lambda x:x.get("submitted_at", ""), reverse=True):
            course=portal.course(item["course_id"]) or {"title":"Archived course"}
            st.markdown(f"• **{item['title']}** — {course['title']} · {item.get('submitted_at','')[:10]} · **{item.get('status','Submitted')}**")
            if item.get("feedback"):
                st.caption(f"Instructor feedback: {item['feedback']}")


def show_reviews(portal, limit=None):
    reviews = sorted(portal.data["reviews"], key=lambda r:r.get("created_at", ""), reverse=True)
    if limit:
        reviews = reviews[:limit]
    if not reviews:
        st.caption("Learner reflections will appear here as courses are completed.")
        return
    for review in reviews:
        course = portal.course(review["course_id"]) or {"title": "Aurelia course"}
        stars = "★" * int(review["rating"]) + "☆" * (5 - int(review["rating"]))
        st.markdown(
            f'''<div class="review-card"><div class="review-stars">{stars}</div>
          <div style="margin:.55rem 0;color:#43524b">“{html.escape(review['text'])}”</div>
          <div style="font-size:.8rem;color:#78817a">{html.escape(portal.user_name(review['student_id']))} · {html.escape(course['title'])} · {review.get('created_at','')[:10]}</div></div>''',
            unsafe_allow_html=True,
        )


def reviews_page(portal, user):
    page_heading("LEARNER VOICES", "Every perspective helps us grow", "Reviews are shared by students who have completed their course.")
    if user["role"] == "admin":
        show_reviews(portal)
        return
    completed = [e for e in portal.data["enrollments"] if e["student_id"] == user["id"] and e["status"] == "Completed"]
    review_course_ids = {r["course_id"] for r in portal.data["reviews"] if r["student_id"] == user["id"]}
    eligible = [e for e in completed if e["course_id"] not in review_course_ids]
    if eligible:
        with st.expander("＋ Share a course review", expanded=True):
            with st.form("review_form"):
                course_id=st.selectbox("Completed course", [e["course_id"] for e in eligible], format_func=lambda cid: course_label(portal.course(cid)))
                rating=st.select_slider("Your rating", options=[1,2,3,4,5], value=5, format_func=lambda value:"★"*value)
                text=st.text_area("What stood out for you?", placeholder="Share a few words to help the next learner…", max_chars=800)
                submitted=st.form_submit_button("Publish my review", type="primary")
            if submitted:
                if len(text.strip()) < 12:
                    st.error("Please share a little more (at least 12 characters).")
                else:
                    ok,message=portal.add_review(user["id"], course_id, rating, text)
                    (st.success if ok else st.info)(message)
                    st.rerun()
    elif not completed:
        st.info("Complete a course to unlock the review form and share your experience.")
    else:
        st.success("You've reviewed all of your completed courses. Thank you!")
    st.subheader("From the learning community")
    show_reviews(portal)


def main():
    apply_theme()
    portal=LearningPortal()
    user=st.session_state.get("user")
    if not user:
        if st.session_state.get("show_auth", False):
            auth_screen(portal)
        else:
            landing_page(portal)
        return
    page=sidebar(user)
    if user["role"] == "admin":
        if page == "Overview": admin_overview(portal)
        elif page == "Course management": course_studio(portal)
        elif page == "Enrollment requests": enrollment_desk(portal)
        elif page == "Learning materials": learning_library(portal, user)
        elif page == "Assignments": assignment_submissions(portal, user)
        elif page == "Student reviews":
            page_heading("STUDENT REVIEWS", "Listen to the learning community", "Reviews from completed courses appear here and on the public landing page.")
            show_reviews(portal)
    else:
        if page == "My dashboard": student_dashboard(portal, user)
        elif page == "Explore courses": explore_courses(portal, user)
        elif page == "My learning": my_learning(portal, user)
        elif page == "Learning library": learning_library(portal, user)
        elif page == "Assignments": assignment_submissions(portal, user)
        elif page == "Reviews": reviews_page(portal, user)


if __name__ == "__main__":
    main()
