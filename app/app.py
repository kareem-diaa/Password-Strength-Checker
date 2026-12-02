"""Password Strength Checker — Flask web layer.

Privacy rules enforced here:
- The password arrives only in a POST body, lives in a local variable for the
  duration of one request, and is passed to `checker.evaluate` and
  `db.is_breached` (which sends only a 5-character hash prefix). It is never
  written to disk, a database, a cookie, the session, or a log line, and it is
  never rendered back into the page (the form input has no `value`).
- Only anonymous metadata is stored: length, score, label, breached flag.
- Error responses are generic and never include request data.
- Responses are marked `no-store` so browsers and proxies don't cache them.

Reliability rule: if the database is down, scoring still works (graceful
degradation); the page simply says history is unavailable.
"""

import dataclasses

from flask import Flask, render_template, request

import db
from checker import MAX_LENGTH, TOO_LONG_MESSAGE, PasswordTooLongError, evaluate

app = Flask(__name__)

# Hard cap on the request body (128 characters is at most ~1.6 KB once
# UTF-8 and URL-encoded). Larger bodies are refused before parsing.
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024

GENERIC_ERROR = "Something went wrong. Please try again."
BREACHED_TIP = (
    "This exact password appears in a public list of leaked passwords. "
    "Attackers try these first, so never use it."
)


@app.context_processor
def deployment_info():
    # Shown in the footer of every page: proves which VM / container / Pod answered.
    return {"served_by": db.SERVED_BY, "deploy_mode": db.DEPLOY_MODE, "max_length": MAX_LENGTH}


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/")
def check():
    password = request.form.get("password", "")
    try:
        result = evaluate(password)
        breached = db.is_breached(password) if password else False
        length = len(password)
    except PasswordTooLongError:
        return _error(TOO_LONG_MESSAGE, 400)
    finally:
        del password  # drop our reference; nothing else holds it

    if breached:
        result = dataclasses.replace(
            result,
            score=min(result.score, 5),
            label="Very Weak",
            suggestions=(BREACHED_TIP,) + tuple(s for s in result.suggestions if s != BREACHED_TIP),
        )
    stored = db.record_result(length, result.score, result.label, bool(breached))
    return render_template(
        "index.html", result=result, breached=breached, history_available=stored
    )


@app.get("/stats")
def stats():
    return render_template("stats.html", stats=db.get_stats())


@app.get("/health")
def health():
    # Liveness: the process is up. Never touches the database.
    return {"status": "ok"}


@app.get("/ready")
def ready():
    # Readiness: can this copy serve real traffic (database reachable)?
    if db.ping():
        return {"status": "ready"}
    return {"status": "database unavailable"}, 503


@app.errorhandler(413)
def too_large(_err):
    return _error(TOO_LONG_MESSAGE, 413)


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(500)
def generic_error(err):
    # Never pass the exception text to the page: it could include request data.
    return _error(GENERIC_ERROR, getattr(err, "code", 500))


def _error(message, status):
    return render_template("index.html", error=message), status


@app.after_request
def security_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
        "base-uri 'none'; frame-ancestors 'none'"
    )
    # Ignored by browsers over plain HTTP; takes effect once served over HTTPS.
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


if __name__ == "__main__":
    # Local development only. Debug mode stays off: its error pages show request data.
    app.run(host="127.0.0.1", port=5000, debug=False)