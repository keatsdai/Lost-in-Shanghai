import os
import time
from collections import Counter

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from helpers import apology, login_required


# ── App config ───────────────────────────────────────────────
app = Flask(__name__)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

db = SQL("sqlite:///account.db")


# ── Upload config ────────────────────────────────────────────
UPLOAD_FOLDER = "static/uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return "." in filename and \
           filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def safe_int(val, default=0):
    """Cast form string to int, returning default on failure."""
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def save_photo(photo, user_id):
    """Save an uploaded photo with a unique filename; return the filename."""
    filename = secure_filename(f"{user_id}_{int(time.time())}_{photo.filename}")
    photo.save(os.path.join(UPLOAD_FOLDER, filename))
    return filename


# ── Places data ──────────────────────────────────────────────
PLACES = [
    {
        "name": "Found 158",
        "type": "Bar",
        "address": "Julu Road",
        "lat": 31.2205, "lng": 121.4569,
        "vibe": "cocktails, casual, social",
    },
    {
        "name": "Speak Low",
        "type": "Speakeasy",
        "address": "Fuxing Middle Road",
        "lat": 31.2191, "lng": 121.4616,
        "vibe": "hidden, classic, date night",
    },
    {
        "name": "ALL Club",
        "type": "Club",
        "address": "Xiangyang North Road",
        "lat": 31.2227, "lng": 121.4541,
        "vibe": "electronic, late night, high energy",
    },
    {
        "name": "The Bund Walk",
        "type": "Citywalk",
        "address": "Zhongshan East 1st Road",
        "lat": 31.2400, "lng": 121.4900,
        "vibe": "views, photography, skyline",
    },
    {
        "name": "Fuxing Park",
        "type": "Nature",
        "address": "Huangpu",
        "lat": 31.2203, "lng": 121.4695,
        "vibe": "green space, recovery, daytime",
    },
    {
        "name": "M50 Art District",
        "type": "Special Experience",
        "address": "Moganshan Road",
        "lat": 31.2508, "lng": 121.4442,
        "vibe": "art, galleries, creative",
    },
]


# ── Database init ────────────────────────────────────────────
# ✅ Single definition — first duplicate removed
def init_db():
    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id       INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
            username TEXT    NOT NULL UNIQUE,
            hash     TEXT    NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS journal_entries (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id       INTEGER NOT NULL,
            title         TEXT    NOT NULL,
            place         TEXT    NOT NULL,
            activity      TEXT    NOT NULL,
            visit_date    TEXT    NOT NULL,
            rating        INTEGER NOT NULL,
            comment       TEXT,
            photos        TEXT,
            social_solo   INTEGER DEFAULT 50,
            chill_intense INTEGER DEFAULT 50,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # Safely add columns for existing databases that predate them
    for col, default in [("social_solo", 50), ("chill_intense", 50)]:
        try:
            db.execute(
                f"ALTER TABLE journal_entries ADD COLUMN {col} INTEGER DEFAULT {default}"
            )
        except Exception:
            pass  # column already exists — skip


init_db()


# ── No-cache headers ─────────────────────────────────────────
@app.after_request
def after_request(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


# ── Helpers ──────────────────────────────────────────────────
def user_entries():
    """Return all journal entries for the logged-in user."""
    return db.execute(
        """SELECT * FROM journal_entries
           WHERE user_id = ?
           ORDER BY visit_date DESC, id DESC""",
        session["user_id"],
    )


def build_profile(entries):
    total = len(entries)

    # ✅ Return empty recommendations list so {% else %} fires in template
    if total == 0:
        return {
            "total":              0,
            "average":            0,
            "favorite_activity":  "Not enough data yet",
            "identity":           "New explorer",
            "recommendations":    [],
            "activity_counts":    {},
            "social_solo_avg":    50,
            "chill_intense_avg":  50,
        }

    average           = round(sum(int(e["rating"]) for e in entries) / total, 1)
    activities        = Counter(e["activity"] for e in entries)
    favorite_activity = activities.most_common(1)[0][0]

    identity_map = {
        "bar":                "Cocktail cartographer",
        "club":               "Late-night navigator",
        "citywalk":           "Urban drifter",
        "nature":             "Recovery wanderer",
        "food":               "Flavor hunter",
        "art":                "Gallery-minded explorer",
        "special experience": "Experience collector",
    }
    # ✅ .lower() so the dict lookup actually matches stored values
    identity = identity_map.get(favorite_activity.lower(), "Shanghai explorer")

    recommended = [
        p["name"] for p in PLACES
        if favorite_activity.lower() in p["type"].lower()
        or favorite_activity.lower() in p["vibe"].lower()
    ]
    if not recommended:
        recommended = [p["name"] for p in PLACES[:3]]

    social_vals = [
        e["social_solo"] for e in entries if e.get("social_solo") is not None
    ]
    chill_vals = [
        e["chill_intense"] for e in entries if e.get("chill_intense") is not None
    ]

    social_solo_avg   = round(sum(social_vals) / len(social_vals)) \
                        if social_vals else 50
    chill_intense_avg = round(sum(chill_vals)  / len(chill_vals))  \
                        if chill_vals  else 50

    return {
        "total":              total,
        "average":            average,
        "favorite_activity":  favorite_activity.title(),
        "identity":           identity,
        "recommendations":    recommended[:3],
        "activity_counts":    dict(activities),
        "social_solo_avg":    social_solo_avg,
        "chill_intense_avg":  chill_intense_avg,
    }


# ════════════════════════════════════════════════════════════════
#  ROUTES
# ════════════════════════════════════════════════════════════════

# ── Home ─────────────────────────────────────────────────────
@app.route("/")
@login_required
def index():
    entries = user_entries()
    profile = build_profile(entries)
    recent  = entries[:3]
    return render_template("portal.html", profile=profile, recent=recent, places=PLACES)


# ── Journal list ─────────────────────────────────────────────
@app.route("/journal")
@login_required
def journal():
    entries = db.execute(
        "SELECT * FROM journal_entries WHERE user_id = ? ORDER BY visit_date DESC",
        session["user_id"],
    )
    return render_template("journeys.html", entries=entries)


# ── Journal new entry ────────────────────────────────────────
@app.route("/journal/new", methods=["GET", "POST"])
@login_required
def journal_new():
    if request.method == "POST":
        visit_date    = request.form.get("visit_date")
        title         = request.form.get("title")
        places        = request.form.getlist("place[]")
        activities    = request.form.getlist("activity[]")
        rating        = safe_int(request.form.get("rating"),        0)   # ✅ cast
        social_solo   = safe_int(request.form.get("social_solo"),  50)   # ✅ cast
        chill_intense = safe_int(request.form.get("chill_intense"), 50)  # ✅ cast
        comment       = request.form.get("comment", "")

        place_str    = ", ".join(places)
        activity_str = ", ".join(activities)

        # Photo uploads with unique filenames ✅
        photos          = request.files.getlist("photos")
        photo_filenames = []
        for photo in photos:
            if photo and allowed_file(photo.filename):
                photo_filenames.append(save_photo(photo, session["user_id"]))
        photos_str = ", ".join(photo_filenames)

        # ✅ social_solo and chill_intense now included in INSERT
        db.execute(
            """INSERT INTO journal_entries
               (user_id, visit_date, title, place, activity,
                rating, comment, photos, social_solo, chill_intense)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            session["user_id"], visit_date, title,
            place_str, activity_str, rating, comment, photos_str,
            social_solo, chill_intense,
        )

        flash("Entry saved!")
        return redirect("/journal")

    return render_template("newinput.html", places=PLACES)


# ── Entry detail ─────────────────────────────────────────────
@app.route("/entry/<int:entry_id>")
@login_required
def entry_detail(entry_id):
    rows = db.execute(
        "SELECT * FROM journal_entries WHERE id = ? AND user_id = ?",
        entry_id, session["user_id"],
    )
    if not rows:
        flash("Entry not found.")
        return redirect("/journal")
    return render_template("entry.html", entry=rows[0])


# ── Edit entry ────────────────────────────────────────────────
@app.route("/entry/<int:entry_id>/edit", methods=["GET", "POST"])
@login_required
def edit_entry(entry_id):
    rows = db.execute(
        "SELECT * FROM journal_entries WHERE id = ? AND user_id = ?",
        entry_id, session["user_id"],
    )
    if not rows:
        flash("Entry not found.")
        return redirect("/journal")

    entry = rows[0]

    if request.method == "POST":
        visit_date    = request.form.get("visit_date")
        title         = request.form.get("title")
        places        = request.form.getlist("place[]")
        activities    = request.form.getlist("activity[]")
        rating        = safe_int(request.form.get("rating"),        0)   # ✅ cast
        comment       = request.form.get("comment", "")
        social_solo   = safe_int(request.form.get("social_solo"),  50)   # ✅ cast
        chill_intense = safe_int(request.form.get("chill_intense"), 50)  # ✅ cast

        place_str    = ", ".join(places)
        activity_str = ", ".join(activities)

        db.execute(
            """UPDATE journal_entries
               SET visit_date=?, title=?, place=?, activity=?,
                   rating=?, comment=?, social_solo=?, chill_intense=?
               WHERE id=? AND user_id=?""",
            visit_date, title, place_str, activity_str,
            rating, comment, social_solo, chill_intense,
            entry_id, session["user_id"],
        )

        flash("Entry updated!")
        return redirect(f"/entry/{entry_id}")

    return render_template("editentry.html", entry=entry)


# ── Delete entry ──────────────────────────────────────────────
@app.route("/delete-entry/<int:entry_id>", methods=["POST"])
@login_required
def delete_entry(entry_id):
    db.execute(
        "DELETE FROM journal_entries WHERE id = ? AND user_id = ?",
        entry_id, session["user_id"],
    )
    flash("Entry deleted.")
    return redirect("/journal")


# ── Map ───────────────────────────────────────────────────────
@app.route("/map")
@login_required
def map_page():
    rows = db.execute(
        "SELECT place FROM journal_entries WHERE user_id = ?",
        session["user_id"],
    )

    visited_places = list({
        name.strip()
        for row in rows
        for name in row["place"].split(",")
        if row["place"]
    })

    return render_template("map.html", places=PLACES, visited_places=visited_places)


# ── Profile ───────────────────────────────────────────────────
# ✅ Renamed from profile() to profile_page() — avoids shadowing
#    the `profile` template variable inside the function body
@app.route("/profile")
@login_required
def profile_page():
    entries      = user_entries()
    profile_data = build_profile(entries)
    return render_template("profile.html", profile=profile_data, entries=entries)


# ── Login ─────────────────────────────────────────────────────
@app.route("/login", methods=["GET", "POST"])
def login():
    session.clear()
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if not username:
            return apology("must provide username", 403)
        if not password:
            return apology("must provide password", 403)

        rows = db.execute("SELECT * FROM users WHERE username = ?", username)
        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], password):
            return apology("invalid username and/or password", 403)

        session["user_id"] = rows[0]["id"]
        return redirect("/")

    return render_template("login.html")


# ── Logout ────────────────────────────────────────────────────
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


# ── Register ──────────────────────────────────────────────────
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username     = request.form.get("username", "").strip()
        password     = request.form.get("password", "")
        confirmation = request.form.get("confirmation", "")

        if not username:
            return apology("must provide username", 400)
        if not password:
            return apology("must provide password", 400)
        if password != confirmation:
            return apology("passwords do not match", 400)

        try:
            user_id = db.execute(
                "INSERT INTO users (username, hash) VALUES (?, ?)",
                username, generate_password_hash(password),
            )
        except ValueError:
            return apology("username already exists", 400)

        session["user_id"] = user_id
        return redirect("/")

    return render_template("register.html")
