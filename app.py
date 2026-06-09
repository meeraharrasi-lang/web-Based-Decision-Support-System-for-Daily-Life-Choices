from flask import Flask, render_template, request, redirect, url_for, session, flash, g
import sqlite3
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "dss_system.db"

app = Flask(__name__)
app.secret_key = "dss-system-secret-key"


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


def column_exists(db, table, column):
    cols = db.execute(f"PRAGMA table_info({table})").fetchall()
    return any(c[1] == column for c in cols)


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        date_of_birth TEXT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'User',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS decisions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        question TEXT NOT NULL,
        option1 TEXT NOT NULL,
        option2 TEXT NOT NULL,
        percent1 INTEGER NOT NULL,
        percent2 INTEGER NOT NULL,
        reason1 TEXT NOT NULL,
        reason2 TEXT NOT NULL,
        recommendation TEXT NOT NULL,
        regret_chance INTEGER NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    """)

    # Upgrade old database if it was created before DOB was added
    if not column_exists(db, "users", "date_of_birth"):
        db.execute("ALTER TABLE users ADD COLUMN date_of_birth TEXT")

    user_count = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count == 0:
        db.executemany(
            "INSERT INTO users(full_name,email,date_of_birth,username,password,role) VALUES(?,?,?,?,?,?)",
            [
                ("System Admin", "admin@gmail.com", "2000-01-01", "admin", "1234", "Admin"),
                ("Demo User", "user@gmail.com", "2004-05-12", "user", "1234", "User"),
            ],
        )

    db.commit()
    db.close()


def is_valid_email(email):
    return "@" in email and "." in email.split("@")[-1]


def generate_answer(question):
    q = question.lower()
    option1, option2 = "Think Clearly", "Ignore Decision"
    p1, p2 = 60, 40
    reason1 = "Thinking clearly helps the user make a better decision with less stress."
    reason2 = "Ignoring the decision may increase confusion and overthinking."

    if any(word in q for word in ["study", "exam", "اختبار", "اذاكر"]):
        option1, option2 = "Study Now", "Rest First"
        p1, p2 = 82, 18
        reason1 = "Studying now improves preparation and reduces stress before exams."
        reason2 = "Rest is useful only if the user is very tired."
    elif any(word in q for word in ["message", "text", "email", "اكلمه", "رسل"]):
        option1, option2 = "Send The Message", "Wait"
        p1, p2 = 72, 28
        reason1 = "Communication removes uncertainty and helps avoid misunderstandings."
        reason2 = "Waiting may increase overthinking and delay the solution."
    elif any(word in q for word in ["buy", "purchase", "اشتري", "shopping"]):
        option1, option2 = "Save Money", "Buy It"
        p1, p2 = 65, 35
        reason1 = "Saving money is safer unless the item is really necessary."
        reason2 = "Buying may be useful, but it can create unnecessary expenses."
    elif any(word in q for word in ["job", "وظيفة", "opportunity"]):
        option1, option2 = "Apply", "Wait"
        p1, p2 = 76, 24
        reason1 = "Applying creates opportunities and useful experience."
        reason2 = "Waiting may cause missed chances."
    elif any(word in q for word in ["project", "business", "مشروع"]):
        option1, option2 = "Start Now", "Wait"
        p1, p2 = 78, 22
        reason1 = "Starting now helps the user gain experience and momentum."
        reason2 = "Waiting can delay progress and learning."
    elif any(word in q for word in ["gym", "exercise", "run", "رياضة"]):
        option1, option2 = "Exercise Today", "Skip Today"
        p1, p2 = 80, 20
        reason1 = "Exercise improves physical health and mood."
        reason2 = "Skipping should be occasional because it can reduce consistency."
    elif any(word in q for word in ["instagram", "tiktok", "youtube"]):
        option1, option2 = "Stay Offline", "Open App"
        p1, p2 = 70, 30
        reason1 = "Staying offline improves focus and saves time."
        reason2 = "Social media is entertaining but can waste time."

    recommendation = option1 if p1 >= p2 else option2
    regret = max(100 - max(p1, p2), 15)
    return {
        "option1": option1,
        "option2": option2,
        "p1": p1,
        "p2": p2,
        "reason1": reason1,
        "reason2": reason2,
        "recommendation": recommendation,
        "regret": regret,
    }


@app.before_request
def before_request():
    init_db()


def login_required():
    if "user_id" not in session:
        flash("Please login first.", "danger")
        return False
    return True


def admin_required():
    if not login_required():
        return False
    if session.get("role") != "Admin":
        flash("Admin access only.", "danger")
        return False
    return True


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "").strip()

        if not email or not password:
            flash("Please enter email and password.", "danger")
            return render_template("login.html")

        if not is_valid_email(email):
            flash("Incorrect email address format. Please enter a valid email like name@example.com.", "danger")
            return render_template("login.html")

        user = query("SELECT * FROM users WHERE email=? AND password=?", (email, password), one=True)
        if user:
            session["user_id"] = user["id"]
            session["full_name"] = user["full_name"]
            session["email"] = user["email"]
            session["role"] = user["role"]
            if user["role"] == "Admin":
                return redirect(url_for("admin"))
            return redirect(url_for("dashboard"))

        flash("Incorrect email or password. Access denied.", "danger")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        dob = request.form.get("date_of_birth", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        confirm = request.form.get("confirm_password", "").strip()

        if not all([full_name, email, dob, username, password, confirm]):
            flash("Please fill in all fields.", "danger")
            return render_template("register.html")

        if not is_valid_email(email):
            flash("Incorrect email address. Please enter a valid email address.", "danger")
            return render_template("register.html")

        if password != confirm:
            flash("Passwords do not match.", "danger")
            return render_template("register.html")

        try:
            execute(
                "INSERT INTO users(full_name,email,date_of_birth,username,password,role) VALUES(?,?,?,?,?,?)",
                (full_name, email, dob, username, password, "User"),
            )
            flash("Account created successfully. You can login now.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Email or username already exists.", "danger")

    return render_template("register.html")


@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if not login_required():
        return redirect(url_for("login"))

    result = None
    if request.method == "POST":
        question = request.form.get("question", "").strip()
        if not question:
            flash("Please write your question first.", "danger")
        else:
            result = generate_answer(question)
            execute(
                """INSERT INTO decisions(user_id,question,option1,option2,percent1,percent2,reason1,reason2,recommendation,regret_chance)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    session["user_id"], question, result["option1"], result["option2"], result["p1"], result["p2"],
                    result["reason1"], result["reason2"], result["recommendation"], result["regret"]
                ),
            )
            flash("Decision saved permanently in SQLite database.", "success")

    history = query("SELECT * FROM decisions WHERE user_id=? ORDER BY id DESC LIMIT 10", (session["user_id"],))
    return render_template("dashboard.html", result=result, history=history)


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if not admin_required():
        return redirect(url_for("login"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        dob = request.form.get("date_of_birth", "").strip()
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        role = request.form.get("role", "User").strip()

        if not all([full_name, email, dob, username, password, role]):
            flash("Please fill all Add User fields.", "danger")
        elif not is_valid_email(email):
            flash("Incorrect email address for new user.", "danger")
        else:
            try:
                execute(
                    "INSERT INTO users(full_name,email,date_of_birth,username,password,role) VALUES(?,?,?,?,?,?)",
                    (full_name, email, dob, username, password, role),
                )
                flash("User added successfully.", "success")
                return redirect(url_for("admin"))
            except sqlite3.IntegrityError:
                flash("Email or username already exists.", "danger")

    stats = {
        "users": query("SELECT COUNT(*) c FROM users", one=True)["c"],
        "decisions": query("SELECT COUNT(*) c FROM decisions", one=True)["c"],
        "recommendations": query("SELECT COUNT(*) c FROM decisions WHERE recommendation IS NOT NULL", one=True)["c"],
        "recent_users": query("SELECT COUNT(*) c FROM users WHERE date(created_at) >= date('now','-7 day')", one=True)["c"],
    }
    users = query("SELECT id, full_name, email, date_of_birth, username, role, created_at FROM users ORDER BY id DESC")
    recent_users = query("SELECT full_name, email, username, created_at FROM users ORDER BY id DESC LIMIT 5")
    decisions = query("SELECT d.*, u.full_name FROM decisions d LEFT JOIN users u ON u.id=d.user_id ORDER BY d.id DESC LIMIT 30")
    most_active = query("""SELECT u.full_name, COUNT(d.id) total
                           FROM decisions d LEFT JOIN users u ON u.id=d.user_id
                           GROUP BY u.id ORDER BY total DESC LIMIT 1""", one=True)
    reports = {
        "total_users": stats["users"],
        "total_decisions": stats["decisions"],
        "total_recommendations": stats["recommendations"],
        "most_active_user": most_active["full_name"] if most_active else "No activity yet",
        "last_activity": query("SELECT created_at FROM decisions ORDER BY id DESC LIMIT 1", one=True),
    }
    return render_template("admin.html", stats=stats, users=users, recent_users=recent_users,
                           decisions=decisions, reports=reports)


@app.route("/delete-user/<int:user_id>")
def delete_user(user_id):
    if not admin_required():
        return redirect(url_for("login"))
    if user_id == session.get("user_id"):
        flash("You cannot delete the currently logged-in admin account.", "danger")
        return redirect(url_for("admin"))
    execute("DELETE FROM decisions WHERE user_id=?", (user_id,))
    execute("DELETE FROM users WHERE id=?", (user_id,))
    flash("User deleted successfully.", "success")
    return redirect(url_for("admin"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for("login"))


if __name__ == "__main__":
    print("=" * 60)
    print("STARTING WEB-BASED DECISION SUPPORT SYSTEM")
    print("Open: http://127.0.0.1:5000")
    print("Admin Login: admin@gmail.com / 1234")
    print("User Login: user@gmail.com / 1234")
    print("=" * 60)
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False)
