import sqlite3
from flask import g

DB_PATH = "app.db"

def get_db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db

def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db(app):
    import os
    from werkzeug.security import generate_password_hash

    with app.app_context():
        db = get_db()
        with open("schema.sql", "r", encoding="utf-8") as f:
            db.executescript(f.read())
        db.commit()

        # Seed admin if not exists
        admin_email = "admin@example.com"
        admin = db.execute("SELECT id FROM users WHERE email=? AND role='admin'", (admin_email,)).fetchone()
        if not admin:
            db.execute(
                "INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?)",
                ("Admin", admin_email, generate_password_hash("admin123"), "admin")
            )
            db.commit()

        # Seed 8 categories if empty
        c = db.execute("SELECT COUNT(*) AS n FROM categories").fetchone()["n"]
        if c == 0:
            seed = [
                ("Fiction", "Stories and novels for general reading."),
                ("History", "Historical events, biographies, and timelines."),
                ("Self-Help", "Personal growth, habits, mindset."),
                ("Science", "Popular science and general knowledge."),
                ("Poetry", "Poems and short poetic literature."),
                ("Philosophy", "Ideas, thinking, ethics, and life."),
                ("Mystery", "Crime, detective, suspense reading."),
                ("Love & Romance", "Romance stories and relationships.")
            ]
            db.executemany("INSERT INTO categories (name, description) VALUES (?,?)", seed)
            db.commit()