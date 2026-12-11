"""The Stu-Vis analytics API.

Serves read-only analytics over the `students` table in MySQL.
Run locally with `python app.py`; in the container it runs under gunicorn.
"""
import logging
import os
import random
import time

from flask import Flask, jsonify, request
from mysql.connector import Error, pooling

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("stuvis-api")

app = Flask(__name__)

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "appuser"),
    "password": os.environ.get("DB_PASS", ""),
    "database": os.environ.get("DB_NAME", "appdb"),
    "connection_timeout": 5,
}
POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "5"))
MAX_LIMIT = 100

_pool = None


def get_pool(attempts=6, base_delay=0.5):
    """Create the connection pool on first use, retrying with exponential backoff.

    The pool is created lazily (not at import time) so the app starts even if
    MySQL is still booting, and each gunicorn worker builds its own pool.
    """
    global _pool
    if _pool is not None:
        return _pool
    for attempt in range(1, attempts + 1):
        try:
            _pool = pooling.MySQLConnectionPool(
                pool_name="stuvis", pool_size=POOL_SIZE, **DB_CONFIG
            )
            log.info("DB pool ready (%s connections to %s)", POOL_SIZE, DB_CONFIG["host"])
            return _pool
        except Error as e:
            if attempt == attempts:
                raise
            delay = base_delay * 2 ** (attempt - 1) + random.uniform(0, 0.2)
            log.warning("DB not ready (attempt %s/%s): %s; retrying in %.1fs",
                        attempt, attempts, e, delay)
            time.sleep(delay)


def query(sql, params=(), one=False):
    """Run a read-only query using a pooled connection and return dict rows."""
    conn = get_pool().get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        try:
            cur.execute(sql, params)
            return cur.fetchone() if one else cur.fetchall()
        finally:
            cur.close()
    finally:
        conn.close()  # returns the connection to the pool


def student_rows(rows):
    return [{"id": r["id"], "name": r["name"], "major": r["major"], "gpa": float(r["gpa"])}
            for r in rows]


@app.errorhandler(Error)
def db_error(e):
    log.error("Database error: %s", e)
    return jsonify({"error": "database unavailable"}), 503


@app.get("/health")
def health():
    """Liveness: the process is up. Does not touch the database."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Readiness: the API can reach MySQL."""
    query("SELECT 1 AS ok", one=True)
    return {"status": "ready"}


@app.get("/students")
def students():
    major = request.args.get("major")
    if major:
        rows = query("SELECT id, name, major, gpa FROM students WHERE major = %s "
                     "ORDER BY gpa DESC", (major,))
    else:
        rows = query("SELECT id, name, major, gpa FROM students ORDER BY name")
    return jsonify(student_rows(rows))


@app.get("/students/top")
def top_students():
    limit = request.args.get("limit", 10, type=int)
    limit = max(1, min(limit, MAX_LIMIT))
    rows = query("SELECT id, name, major, gpa FROM students ORDER BY gpa DESC LIMIT %s",
                 (limit,))
    return jsonify(student_rows(rows))


@app.get("/analytics/gpa-by-major")
def gpa_by_major():
    rows = query("""
        SELECT major, ROUND(AVG(gpa), 3) AS avg_gpa, COUNT(*) AS student_count
        FROM students
        GROUP BY major
        ORDER BY avg_gpa DESC
    """)
    return jsonify([{"major": r["major"], "avg_gpa": float(r["avg_gpa"]),
                     "student_count": r["student_count"]} for r in rows])


@app.get("/analytics/gpa-distribution")
def gpa_distribution():
    rows = query("""
        SELECT
            CASE
                WHEN gpa < 2.5  THEN 'Below 2.5'
                WHEN gpa < 3.0  THEN '2.5 - 2.99'
                WHEN gpa < 3.25 THEN '3.0 - 3.24'
                WHEN gpa < 3.5  THEN '3.25 - 3.49'
                WHEN gpa < 3.75 THEN '3.5 - 3.74'
                ELSE '3.75 - 4.0'
            END AS bucket,
            COUNT(*) AS cnt
        FROM students
        GROUP BY bucket
        ORDER BY MIN(gpa)
    """)
    return jsonify([{"bucket": r["bucket"], "count": r["cnt"]} for r in rows])


@app.get("/analytics/summary")
def summary():
    r = query("""
        SELECT COUNT(*) AS total, ROUND(AVG(gpa), 3) AS avg_gpa,
               MAX(gpa) AS highest_gpa, MIN(gpa) AS lowest_gpa,
               COUNT(DISTINCT major) AS major_count
        FROM students
    """, one=True)
    if not r or r["total"] == 0:
        return jsonify({"total_students": 0, "avg_gpa": None, "highest_gpa": None,
                        "lowest_gpa": None, "major_count": 0})
    return jsonify({
        "total_students": r["total"],
        "avg_gpa": float(r["avg_gpa"]),
        "highest_gpa": float(r["highest_gpa"]),
        "lowest_gpa": float(r["lowest_gpa"]),
        "major_count": r["major_count"],
    })


@app.get("/analytics/students-per-major")
def students_per_major():
    rows = query("SELECT major, COUNT(*) AS count FROM students "
                 "GROUP BY major ORDER BY count DESC")
    return jsonify(rows)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
