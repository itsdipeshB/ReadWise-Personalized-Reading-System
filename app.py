import os
import re
import csv
from math import fabs
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from PyPDF2 import PdfReader

from db import get_db, close_db, init_db

APP_NAME = "ReadWise"
UPLOAD_PDF_DIR = os.path.join("static", "uploads", "pdfs")
UPLOAD_COVER_DIR = os.path.join("static", "uploads", "covers")

MODEL_PATH = os.path.join("ml", "reading_time_model.txt")
DATASET_PATH = os.path.join("ml", "dataset.csv")

ALLOWED_PDF = {"pdf"}
ALLOWED_IMG = {"png", "jpg", "jpeg", "webp"}

MIN_VALID_WORDS_FOR_PERSONALIZATION = 800
MIN_VALID_MINUTES_FOR_PERSONALIZATION = 1
MIN_REALISTIC_WPM = 100
MAX_REALISTIC_WPM = 600


def create_app():
    app = Flask(__name__)
    app.secret_key = "dev_secret_change_later"

    os.makedirs(UPLOAD_PDF_DIR, exist_ok=True)
    os.makedirs(UPLOAD_COVER_DIR, exist_ok=True)

    app.teardown_appcontext(close_db)
    init_db(app)

    # Auth helpers
   
    def current_user():
        uid = session.get("user_id")
        if not uid:
            return None
        db = get_db()
        return db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()

    def login_required():
        def decorator(fn):
            from functools import wraps

            @wraps(fn)
            def wrapper(*args, **kwargs):
                u = current_user()
                if not u or u["role"] != "user":
                    return redirect(url_for("login"))
                return fn(*args, **kwargs)
            return wrapper
        return decorator

    def admin_required():
        def decorator(fn):
            from functools import wraps

            @wraps(fn)
            def wrapper(*args, **kwargs):
                u = current_user()
                if not u or u["role"] != "admin":
                    return redirect(url_for("admin_login"))
                return fn(*args, **kwargs)
            return wrapper
        return decorator

    def allowed_file(filename, allowed_set):
        return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_set

    # ML helpers
 
    def load_model():
        if not os.path.exists(MODEL_PATH):
            return None
        with open(MODEL_PATH, "r", encoding="utf-8") as f:
            values = list(map(float, f.read().split(",")))
        w0, w1, w2, w3, max_x1, max_x2, max_x3 = values
        return {
            "w0": w0,
            "w1": w1,
            "w2": w2,
            "w3": w3,
            "max_x1": max_x1,
            "max_x2": max_x2,
            "max_x3": max_x3
        }

    def dataset_defaults():
        if not os.path.exists(DATASET_PATH):
            return {
                "avg_wpm": 220.0,
                "completion_rate": 1.0
            }

        total_wpm = 0.0
        total_completion = 0.0
        count = 0

        with open(DATASET_PATH, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                total_wpm += float(row["prev_avg_wpm"])
                total_completion += float(row["prev_completion_rate"])
                count += 1

        if count == 0:
            return {
                "avg_wpm": 220.0,
                "completion_rate": 1.0
            }

        avg_wpm = total_wpm / count
        completion_rate = total_completion / count

        avg_wpm = max(MIN_REALISTIC_WPM, min(MAX_REALISTIC_WPM, avg_wpm))
        completion_rate = max(0.5, min(1.0, completion_rate))

        return {
            "avg_wpm": round(avg_wpm, 2),
            "completion_rate": round(completion_rate, 2)
        }

    def ml_predict_time(word_count, prev_avg_wpm, prev_completion_rate):
        model = load_model()

        prev_avg_wpm = max(MIN_REALISTIC_WPM, min(MAX_REALISTIC_WPM, prev_avg_wpm))
        prev_completion_rate = max(0.5, min(1.0, prev_completion_rate))

        if not model:
            return round(max(1, word_count / prev_avg_wpm), 2)

        x1 = word_count / model["max_x1"]
        x2 = prev_avg_wpm / model["max_x2"]
        x3 = prev_completion_rate / model["max_x3"]

        prediction = (
            model["w0"]
            + model["w1"] * x1
            + model["w2"] * x2
            + model["w3"] * x3
        )

        if prediction < 1:
            prediction = 1

        return round(prediction, 2)

    def get_user_behavior(user_id):
        db = get_db()

        completed_all = db.execute("""
            SELECT rp.*, b.word_count
            FROM reading_progress rp
            JOIN books b ON b.id = rp.book_id
            WHERE rp.user_id=?
              AND rp.status='completed'
              AND rp.seconds_spent > 0
        """, (user_id,)).fetchall()

        started_count = db.execute("""
            SELECT COUNT(*) AS n
            FROM reading_progress
            WHERE user_id=?
        """, (user_id,)).fetchone()["n"]

        defaults = dataset_defaults()

        valid_sessions = []
        for row in completed_all:
            word_count = row["word_count"] or 0
            minutes = (row["seconds_spent"] or 0) / 60.0

            if word_count < MIN_VALID_WORDS_FOR_PERSONALIZATION:
                continue
            if minutes < MIN_VALID_MINUTES_FOR_PERSONALIZATION:
                continue

            session_wpm = word_count / minutes if minutes > 0 else 0
            if session_wpm < MIN_REALISTIC_WPM or session_wpm > MAX_REALISTIC_WPM:
                continue

            valid_sessions.append(row)

        if not valid_sessions:
            return {
                "avg_wpm": defaults["avg_wpm"],
                "completion_rate": defaults["completion_rate"],
                "history_count": 0,
                "valid_history_count": 0
            }

        total_words = 0
        total_minutes = 0.0

        for row in valid_sessions:
            total_words += row["word_count"] or 0
            total_minutes += (row["seconds_spent"] or 0) / 60.0

        if total_minutes <= 0:
            avg_wpm = defaults["avg_wpm"]
        else:
            avg_wpm = total_words / total_minutes

        avg_wpm = max(MIN_REALISTIC_WPM, min(MAX_REALISTIC_WPM, avg_wpm))

        completion_rate = len(completed_all) / started_count if started_count > 0 else 1.0
        completion_rate = max(0.5, min(1.0, completion_rate))

        return {
            "avg_wpm": round(avg_wpm, 2),
            "completion_rate": round(completion_rate, 2),
            "history_count": len(completed_all),
            "valid_history_count": len(valid_sessions)
        }

    def personalized_formula_prediction(word_count, avg_wpm):
        avg_wpm = max(MIN_REALISTIC_WPM, min(MAX_REALISTIC_WPM, avg_wpm))
        pred = word_count / avg_wpm
        if pred < 1:
            pred = 1
        return round(pred, 2)

    def blended_prediction(word_count, user_id=None):
        defaults = dataset_defaults()
        base_pred = ml_predict_time(
            word_count,
            defaults["avg_wpm"],
            defaults["completion_rate"]
        )

        if not user_id:
            return round(base_pred, 2)

        behavior = get_user_behavior(user_id)

        personalized_pred = personalized_formula_prediction(
            word_count,
            behavior["avg_wpm"]
        )

        valid_count = behavior["valid_history_count"]

        if valid_count == 0:
            final_pred = base_pred
        elif valid_count == 1:
            final_pred = (0.60 * base_pred) + (0.40 * personalized_pred)
        elif valid_count == 2:
            final_pred = (0.40 * base_pred) + (0.60 * personalized_pred)
        else:
            final_pred = (0.20 * base_pred) + (0.80 * personalized_pred)

        if final_pred < 1:
            final_pred = 1

        return round(final_pred, 2)

    def enrich_book(book_row, user_id=None):
        book = dict(book_row)
        book["est_minutes"] = blended_prediction(book["word_count"] or 0, user_id)
        return book

    # Recommendation helpers
 
    def get_category_completion_stats(user_id):
        db = get_db()

        started_rows = db.execute("""
            SELECT b.category_id, COUNT(*) AS n
            FROM reading_progress rp
            JOIN books b ON b.id = rp.book_id
            WHERE rp.user_id=?
            GROUP BY b.category_id
        """, (user_id,)).fetchall()

        completed_rows = db.execute("""
            SELECT b.category_id, COUNT(*) AS n
            FROM reading_progress rp
            JOIN books b ON b.id = rp.book_id
            WHERE rp.user_id=? AND rp.status='completed'
            GROUP BY b.category_id
        """, (user_id,)).fetchall()

        stats = {}

        for row in started_rows:
            stats[row["category_id"]] = {
                "started": row["n"],
                "completed": 0,
                "completion_ratio": 0.0
            }

        for row in completed_rows:
            if row["category_id"] not in stats:
                stats[row["category_id"]] = {
                    "started": 0,
                    "completed": row["n"],
                    "completion_ratio": 0.0
                }
            else:
                stats[row["category_id"]]["completed"] = row["n"]

        for cid, item in stats.items():
            if item["started"] > 0:
                item["completion_ratio"] = item["completed"] / item["started"]
            else:
                item["completion_ratio"] = 0.0

        return stats

    def get_favorite_categories(user_id):
        db = get_db()
        rows = db.execute("""
            SELECT b.category_id, COUNT(*) AS n
            FROM reading_progress rp
            JOIN books b ON b.id = rp.book_id
            WHERE rp.user_id=? AND rp.status='completed'
            GROUP BY b.category_id
            ORDER BY n DESC
        """, (user_id,)).fetchall()

        return [row["category_id"] for row in rows]

    def get_preferred_authors(user_id):
        db = get_db()
        rows = db.execute("""
            SELECT b.author, COUNT(*) AS n
            FROM reading_progress rp
            JOIN books b ON b.id = rp.book_id
            WHERE rp.user_id=? AND rp.status='completed' AND b.author IS NOT NULL AND TRIM(b.author) != ''
            GROUP BY b.author
            ORDER BY n DESC
        """, (user_id,)).fetchall()

        return [row["author"] for row in rows]

    def get_length_target_for_user(avg_wpm):
        if avg_wpm < 180:
            return 12000
        elif avg_wpm < 240:
            return 30000
        return 55000

    def word_length_fit_score(word_count, target_words):
        diff = fabs((word_count or 0) - target_words)

        if diff <= 5000:
            return 25
        elif diff <= 12000:
            return 15
        elif diff <= 25000:
            return 5
        return -15

    def get_recommendation_groups(user_id):
        db = get_db()
        behavior = get_user_behavior(user_id)
        avg_wpm = behavior["avg_wpm"]
        target_words = get_length_target_for_user(avg_wpm)

        favorite_categories = get_favorite_categories(user_id)
        preferred_authors = get_preferred_authors(user_id)
        category_stats = get_category_completion_stats(user_id)

        completed_ids = db.execute("""
            SELECT book_id
            FROM reading_progress
            WHERE user_id=? AND status='completed'
        """, (user_id,)).fetchall()
        completed_ids = {r["book_id"] for r in completed_ids}

        in_progress_rows = db.execute("""
            SELECT b.*, c.name AS category_name
            FROM reading_progress rp
            JOIN books b ON b.id = rp.book_id
            JOIN categories c ON c.id = b.category_id
            WHERE rp.user_id=? AND rp.status='in_progress'
            ORDER BY rp.updated_at DESC
        """, (user_id,)).fetchall()

        all_books_rows = db.execute("""
            SELECT b.*, c.name AS category_name
            FROM books b
            JOIN categories c ON c.id=b.category_id
            ORDER BY b.created_at DESC
        """).fetchall()

        # Continue Reading

        continue_books = []
        for row in in_progress_rows:
            continue_books.append(enrich_book(row, user_id=user_id))

        # Build TF-IDF similarity map if user has highly rated books
        similarity_scores = {}
        high_rated_progress = db.execute("""
            SELECT book_id FROM reading_progress
            WHERE user_id=? AND rating >= 4
        """, (user_id,)).fetchall()
        high_rated_ids = {r["book_id"] for r in high_rated_progress}

        if high_rated_ids and len(all_books_rows) > 0:
            try:
                from sklearn.feature_extraction.text import TfidfVectorizer
                from sklearn.metrics.pairwise import cosine_similarity
                
                summaries = [b["summary"] or "" for b in all_books_rows]
                vectorizer = TfidfVectorizer(stop_words='english')
                tfidf_matrix = vectorizer.fit_transform(summaries)
                cosine_sim = cosine_similarity(tfidf_matrix, tfidf_matrix)
                
                for idx, b_row in enumerate(all_books_rows):
                    book_id = b_row["id"]
                    if book_id in completed_ids: continue
                    
                    max_sim = 0
                    for rated_idx, rated_row in enumerate(all_books_rows):
                        if rated_row["id"] in high_rated_ids:
                            sim = cosine_sim[idx][rated_idx]
                            if sim > max_sim:
                                max_sim = sim
                    
                    similarity_scores[book_id] = max_sim
            except Exception as e:
                print(f"Skipping TF-IDF due to error: {e}")

        # Build scored "For You" list

        scored = []
        for row in all_books_rows:
            if row["id"] in completed_ids:
                continue

            score = 0

            progress = db.execute("""
                SELECT *
                FROM reading_progress
                WHERE user_id=? AND book_id=?
            """, (user_id, row["id"])).fetchone()

            # unfinished books strong boost

            if progress and progress["status"] == "in_progress":
                score += 50

            # favorite category boost

            if row["category_id"] in favorite_categories:
                rank = favorite_categories.index(row["category_id"])
                if rank == 0:
                    score += 30
                elif rank == 1:
                    score += 20
                elif rank == 2:
                    score += 10

            # category completion success

            stats = category_stats.get(row["category_id"])
            if stats:
                ratio = stats["completion_ratio"]
                if ratio >= 0.75:
                    score += 15
                elif ratio >= 0.50:
                    score += 8
                elif stats["started"] >= 2 and ratio < 0.25:
                    score -= 10

            # author boost

            if row["author"] and row["author"] in preferred_authors:
                a_rank = preferred_authors.index(row["author"])
                if a_rank == 0:
                    score += 25
                elif a_rank == 1:
                    score += 18
                else:
                    score += 10

            # reading speed / word length fit

            score += word_length_fit_score(row["word_count"] or 0, target_words)

            # semantic similarity boost (NLP)
            if row["id"] in similarity_scores:
                sim_score = similarity_scores[row["id"]]
                if sim_score > 0.1:
                    score += int(sim_score * 100)

            # tiny freshness boost

            score += 3

            book = enrich_book(row, user_id=user_id)
            scored.append({
                "score": score,
                "book": book,
                "category_id": row["category_id"]
            })

        scored.sort(key=lambda x: x["score"], reverse=True)

        # Diversity controlled "For You"

        for_you = []
        used_categories = {}

        for item in scored:
            cid = item["category_id"]
            used_categories.setdefault(cid, 0)

            if used_categories[cid] >= 3 and len(for_you) < 6:
                continue

            for_you.append(item["book"])
            used_categories[cid] += 1

            if len(for_you) == 8:
                break

        if len(for_you) < 8:
            selected_ids = {b["id"] for b in for_you}
            for item in scored:
                if item["book"]["id"] in selected_ids:
                    continue
                for_you.append(item["book"])
                if len(for_you) == 8:
                    break

        # Short Reads
        short_reads = []
        for row in all_books_rows:
            if row["id"] in completed_ids:
                continue
            if (row["word_count"] or 0) < 12000:
                short_reads.append(enrich_book(row, user_id=user_id))

        # Long Reads
        long_reads = []
        for row in all_books_rows:
            if row["id"] in completed_ids:
                continue
            if (row["word_count"] or 0) > 40000:
                long_reads.append(enrich_book(row, user_id=user_id))

        # By Author
        by_author = []
        seen_ids = set()
        if preferred_authors:
            for author in preferred_authors[:3]:
                author_rows = db.execute("""
                    SELECT b.*, c.name AS category_name
                    FROM books b
                    JOIN categories c ON c.id=b.category_id
                    WHERE b.author=? 
                    ORDER BY b.created_at DESC
                """, (author,)).fetchall()

                for row in author_rows:
                    if row["id"] in completed_ids or row["id"] in seen_ids:
                        continue
                    by_author.append(enrich_book(row, user_id=user_id))
                    seen_ids.add(row["id"])
        else:
            # fallback: authors with multiple books in system

            author_rows = db.execute("""
                SELECT author
                FROM books
                WHERE author IS NOT NULL AND TRIM(author) != ''
                GROUP BY author
                HAVING COUNT(*) >= 2
                ORDER BY author
            """).fetchall()

            for a_row in author_rows[:3]:
                rows = db.execute("""
                    SELECT b.*, c.name AS category_name
                    FROM books b
                    JOIN categories c ON c.id=b.category_id
                    WHERE b.author=?
                    ORDER BY b.created_at DESC
                """, (a_row["author"],)).fetchall()

                for row in rows:
                    if row["id"] in completed_ids or row["id"] in seen_ids:
                        continue
                    by_author.append(enrich_book(row, user_id=user_id))
                    seen_ids.add(row["id"])

        # Explore New

        read_category_ids = set(favorite_categories)
        explore_new = []
        for row in all_books_rows:
            if row["id"] in completed_ids:
                continue
            if row["category_id"] not in read_category_ids:
                explore_new.append(enrich_book(row, user_id=user_id))

        # All = combine intelligently

        all_list = []
        all_seen = set()

        def add_books(source, limit=None):
            count = 0
            for book in source:
                if book["id"] not in all_seen:
                    all_list.append(book)
                    all_seen.add(book["id"])
                    count += 1
                    if limit and count >= limit:
                        break

        add_books(continue_books, 3)
        add_books(for_you, 8)
        add_books(short_reads, 3)
        add_books(long_reads, 3)
        add_books(by_author, 3)
        add_books(explore_new, 3)

        return {
            "all": all_list,
            "continue": continue_books,
            "for_you": for_you,
            "short": short_reads,
            "long": long_reads,
            "author": by_author,
            "explore": explore_new
        }

    def extract_pdf_stats(pdf_path):
        try:
            reader = PdfReader(pdf_path)
            page_count = len(reader.pages)

            text_parts = []
            for page in reader.pages:
                text_parts.append(page.extract_text() or "")

            text = "\n".join(text_parts)
            words = re.findall(r"[A-Za-z0-9']+", text)
            word_count = len(words)

            return word_count, page_count
        except Exception:
            return 0, 0

    @app.context_processor
    def inject_user():
        return dict(app_name=APP_NAME, user=current_user())

    # -----------------------------------
    # Public routes
    # -----------------------------------
    @app.route("/")
    def landing():
        db = get_db()
        rows = db.execute("""
            SELECT b.*, c.name AS category_name
            FROM books b
            JOIN categories c ON c.id = b.category_id
            ORDER BY b.created_at DESC
            LIMIT 12
        """).fetchall()

        books = [enrich_book(r, None) for r in rows]
        categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
        return render_template("landing.html", books=books, categories=categories)

    @app.route("/category/<int:category_id>")
    def category_page(category_id):
        db = get_db()
        category = db.execute("SELECT * FROM categories WHERE id=?", (category_id,)).fetchone()
        if not category:
            return redirect(url_for("landing"))

        rows = db.execute("""
            SELECT * FROM books
            WHERE category_id=?
            ORDER BY created_at DESC
        """, (category_id,)).fetchall()

        u = current_user()
        books = [enrich_book(r, u["id"] if u and u["role"] == "user" else None) for r in rows]
        return render_template("category.html", category=category, books=books)

    @app.route("/book/<int:book_id>")
    def book_detail(book_id):
        db = get_db()
        row = db.execute("""
            SELECT b.*, c.name AS category_name
            FROM books b
            JOIN categories c ON c.id = b.category_id
            WHERE b.id=?
        """, (book_id,)).fetchone()

        if not row:
            return redirect(url_for("landing"))

        u = current_user()
        progress = None
        if u and u["role"] == "user":
            progress = db.execute("""
                SELECT * FROM reading_progress
                WHERE user_id=? AND book_id=?
            """, (u["id"], book_id)).fetchone()

        book = enrich_book(row, u["id"] if u and u["role"] == "user" else None)
        return render_template("book_detail.html", book=book, progress=progress)

    # Auth routes
   
    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            if not name or not email or not password:
                flash("All fields are required.", "error")
                return render_template("signup.html")

            db = get_db()
            exists = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
            if exists:
                flash("Email already exists. Please login.", "error")
                return redirect(url_for("login"))

            db.execute(
                "INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?)",
                (name, email, generate_password_hash(password), "user")
            )
            db.commit()
            flash("Account created. Please login.", "success")
            return redirect(url_for("login"))

        return render_template("signup.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            db = get_db()
            user = db.execute("SELECT * FROM users WHERE email=? AND role='user'", (email,)).fetchone()
            if not user or not check_password_hash(user["password_hash"], password):
                flash("Invalid email or password.", "error")
                return render_template("login.html", role="user")

            session.clear()
            session["user_id"] = user["id"]
            flash("Welcome back!", "success")
            return redirect(url_for("user_home"))

        return render_template("login.html", role="user")

    @app.route("/login/admin", methods=["GET", "POST"])
    def admin_login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            db = get_db()
            admin = db.execute("SELECT * FROM users WHERE email=? AND role='admin'", (email,)).fetchone()
            if not admin or not check_password_hash(admin["password_hash"], password):
                flash("Invalid admin credentials.", "error")
                return render_template("login.html", role="admin")

            session.clear()
            session["user_id"] = admin["id"]
            flash("Admin logged in.", "success")
            return redirect(url_for("admin_dashboard"))

        return render_template("login.html", role="admin")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("Logged out.", "success")
        return redirect(url_for("landing"))

    # User routes
   
    @app.route("/home")
    @login_required()
    def user_home():
        db = get_db()
        categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()

        rows = db.execute("""
            SELECT b.*, c.name AS category_name
            FROM books b
            JOIN categories c ON c.id = b.category_id
            ORDER BY b.created_at DESC
            LIMIT 12
        """).fetchall()

        u = current_user()
        books = [enrich_book(r, u["id"]) for r in rows]
        return render_template("user_home.html", categories=categories, books=books)

    @app.route("/recommend")
    @login_required()
    def recommend():
        u = current_user()
        active_filter = request.args.get("filter", "all").strip().lower()

        groups = get_recommendation_groups(u["id"])

        if active_filter not in groups:
            active_filter = "all"

        books = groups[active_filter]

        filter_labels = {
            "all": "All",
            "continue": "Continue Reading",
            "for_you": "For You",
            "short": "Short Reads",
            "long": "Long Reads",
            "author": "By Author",
            "explore": "Explore New"
        }

        return render_template(
            "recommend.html",
            books=books,
            active_filter=active_filter,
            filter_labels=filter_labels
        )

    @app.route("/profile")
    @login_required()
    def profile():
        u = current_user()
        db = get_db()

        rows = db.execute("""
            SELECT rp.*, b.title, b.cover_filename, b.category_id
            FROM reading_progress rp
            JOIN books b ON b.id = rp.book_id
            WHERE rp.user_id=?
            ORDER BY rp.updated_at DESC
        """, (u["id"],)).fetchall()

        completed = [r for r in rows if r["status"] == "completed"]
        inprog = [r for r in rows if r["status"] == "in_progress"]
        behavior = get_user_behavior(u["id"])

        return render_template(
            "profile.html",
            rows=rows,
            completed=completed,
            inprog=inprog,
            behavior=behavior
        )

    @app.route("/history")
    @login_required()
    def history():
        u = current_user()
        db = get_db()

        rows = db.execute("""
            SELECT rp.*, b.title, b.cover_filename, b.category_id
            FROM reading_progress rp
            JOIN books b ON b.id = rp.book_id
            WHERE rp.user_id=?
            ORDER BY rp.updated_at DESC
        """, (u["id"],)).fetchall()

        return render_template("history.html", rows=rows)

    @app.route("/reader/<int:book_id>")
    @login_required()
    def reader(book_id):
        u = current_user()
        db = get_db()

        row = db.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
        if not row:
            return redirect(url_for("user_home"))

        progress = db.execute("""
            SELECT * FROM reading_progress
            WHERE user_id=? AND book_id=?
        """, (u["id"], book_id)).fetchone()

        book = enrich_book(row, u["id"])
        return render_template("reader.html", book=book, progress=progress)

    @app.route("/api/progress/update", methods=["POST"])
    @login_required()
    def api_progress_update():
        u = current_user()
        data = request.get_json(force=True)

        book_id = int(data.get("book_id", 0))
        last_page = int(data.get("last_page", 1))
        total_pages = int(data.get("total_pages", 1))
        seconds_spent = int(data.get("seconds_spent", 0))
        status = data.get("status", "in_progress")
        rating = int(data.get("rating", 0))

        if status not in ("in_progress", "completed"):
            status = "in_progress"

        db = get_db()
        exists = db.execute("""
            SELECT id
            FROM reading_progress
            WHERE user_id=? AND book_id=?
        """, (u["id"], book_id)).fetchone()

        if exists:
            db.execute("""
                UPDATE reading_progress
                SET last_page=?, total_pages=?, seconds_spent=?, status=?, rating=?, updated_at=datetime('now')
                WHERE user_id=? AND book_id=?
            """, (last_page, total_pages, seconds_spent, status, rating, u["id"], book_id))
        else:
            db.execute("""
                INSERT INTO reading_progress (user_id, book_id, last_page, total_pages, seconds_spent, status, rating)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (u["id"], book_id, last_page, total_pages, seconds_spent, status, rating))

        db.commit()
        return jsonify({"ok": True})

    # -----------------------------------
    # Admin routes
    # -----------------------------------
    @app.route("/admin/dashboard")
    @admin_required()
    def admin_dashboard():
        db = get_db()
        total_users = db.execute("SELECT COUNT(*) AS n FROM users WHERE role='user'").fetchone()["n"]
        total_cats = db.execute("SELECT COUNT(*) AS n FROM categories").fetchone()["n"]
        total_books = db.execute("SELECT COUNT(*) AS n FROM books").fetchone()["n"]
        return render_template(
            "admin/dashboard.html",
            total_users=total_users,
            total_cats=total_cats,
            total_books=total_books
        )

    @app.route("/admin/categories", methods=["GET", "POST"])
    @admin_required()
    def admin_categories():
        db = get_db()
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            desc = request.form.get("description", "").strip()
            if not name:
                flash("Category name required.", "error")
            else:
                try:
                    db.execute("INSERT INTO categories (name, description) VALUES (?,?)", (name, desc))
                    db.commit()
                    flash("Category added.", "success")
                except Exception:
                    flash("Category already exists.", "error")
            return redirect(url_for("admin_categories"))

        categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
        return render_template("admin/categories.html", categories=categories)

    @app.route("/admin/categories/delete/<int:category_id>", methods=["POST"])
    @admin_required()
    def admin_delete_category(category_id):
        db = get_db()
        db.execute("DELETE FROM categories WHERE id=?", (category_id,))
        db.commit()
        flash("Category deleted.", "success")
        return redirect(url_for("admin_categories"))

    @app.route("/admin/books", methods=["GET", "POST"])
    @admin_required()
    def admin_books():
        db = get_db()

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            author = request.form.get("author", "").strip()
            summary = request.form.get("summary", "").strip()
            category_id = int(request.form.get("category_id", "0"))

            pdf = request.files.get("pdf")
            cover = request.files.get("cover")

            if not title or category_id == 0 or not pdf:
                flash("Title, category, and PDF are required.", "error")
                return redirect(url_for("admin_books"))

            if not allowed_file(pdf.filename, ALLOWED_PDF):
                flash("PDF file required.", "error")
                return redirect(url_for("admin_books"))

            pdf_name = secure_filename(pdf.filename)
            pdf_path = os.path.join(UPLOAD_PDF_DIR, pdf_name)

            base, ext = os.path.splitext(pdf_name)
            i = 1
            while os.path.exists(pdf_path):
                pdf_name = f"{base}_{i}{ext}"
                pdf_path = os.path.join(UPLOAD_PDF_DIR, pdf_name)
                i += 1

            pdf.save(pdf_path)

            cover_name = ""
            if cover and cover.filename:
                if allowed_file(cover.filename, ALLOWED_IMG):
                    cover_name = secure_filename(cover.filename)
                    cover_path = os.path.join(UPLOAD_COVER_DIR, cover_name)

                    b2, e2 = os.path.splitext(cover_name)
                    j = 1
                    while os.path.exists(cover_path):
                        cover_name = f"{b2}_{j}{e2}"
                        cover_path = os.path.join(UPLOAD_COVER_DIR, cover_name)
                        j += 1

                    cover.save(cover_path)

            word_count, page_count = extract_pdf_stats(pdf_path)

            defaults = dataset_defaults()
            est_minutes = ml_predict_time(
                word_count,
                defaults["avg_wpm"],
                defaults["completion_rate"]
            )

            db.execute("""
                INSERT INTO books (
                    category_id, title, author, summary,
                    pdf_filename, cover_filename,
                    word_count, page_count, est_minutes
                )
                VALUES (?,?,?,?,?,?,?,?,?)
            """, (
                category_id, title, author, summary,
                pdf_name, cover_name,
                word_count, page_count, est_minutes
            ))
            db.commit()

            if word_count == 0:
                flash("Book uploaded, but text extraction failed. Prediction may be weak.", "error")
            else:
                flash(f"Book uploaded. Base estimate: {est_minutes} minutes.", "success")

            return redirect(url_for("admin_books"))

        categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
        rows = db.execute("""
            SELECT b.*, c.name AS category_name
            FROM books b
            JOIN categories c ON c.id=b.category_id
            ORDER BY b.created_at DESC
        """).fetchall()

        books = [enrich_book(r, None) for r in rows]
        return render_template("admin/books.html", categories=categories, books=books)

    @app.route("/admin/books/delete/<int:book_id>", methods=["POST"])
    @admin_required()
    def admin_delete_book(book_id):
        db = get_db()
        book = db.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()

        if book:
            pdf_path = os.path.join(UPLOAD_PDF_DIR, book["pdf_filename"])
            if os.path.exists(pdf_path):
                os.remove(pdf_path)

            if book["cover_filename"]:
                cover_path = os.path.join(UPLOAD_COVER_DIR, book["cover_filename"])
                if os.path.exists(cover_path):
                    os.remove(cover_path)

            db.execute("DELETE FROM books WHERE id=?", (book_id,))
            db.commit()
            flash("Book deleted.", "success")

        return redirect(url_for("admin_books"))

    @app.route("/admin/users")
    @admin_required()
    def admin_users():
        db = get_db()
        users = db.execute("""
            SELECT *
            FROM users
            WHERE role='user'
            ORDER BY created_at DESC
        """).fetchall()
        return render_template("admin/users.html", users=users)

    @app.route("/admin/users/delete/<int:user_id>", methods=["POST"])
    @admin_required()
    def admin_delete_user(user_id):
        db = get_db()
        db.execute("DELETE FROM users WHERE id=? AND role='user'", (user_id,))
        db.commit()
        flash("User deleted.", "success")
        return redirect(url_for("admin_users"))

    @app.route("/admin/users/history/<int:user_id>")
    @admin_required()
    def admin_user_history(user_id):
        db = get_db()
        target = db.execute("""
            SELECT *
            FROM users
            WHERE id=? AND role='user'
        """, (user_id,)).fetchone()

        if not target:
            return redirect(url_for("admin_users"))

        rows = db.execute("""
            SELECT rp.*, b.title
            FROM reading_progress rp
            JOIN books b ON b.id=rp.book_id
            WHERE rp.user_id=?
            ORDER BY rp.updated_at DESC
        """, (user_id,)).fetchall()

        return render_template("admin/user_history.html", target=target, rows=rows)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)