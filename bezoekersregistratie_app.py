# bezoekersregistratie_app.py
# Eenvoudige MVP voor bezoekersregistratie met check-in/uit, BHV-overzicht en badge-print.
# Vereisten: Python 3.9+, Flask (pip install flask)

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from flask import Flask, g, redirect, render_template_string, request, url_for, abort

APP_DIR = Path(__file__).parent
DB_PATH = APP_DIR / "bezoekers.db"

app = Flask(__name__)

# -------------------- Database helpers --------------------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS visitors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name  TEXT NOT NULL,
            company    TEXT NOT NULL,
            phone      TEXT,
            status     TEXT NOT NULL CHECK (status IN ('in','out')) DEFAULT 'in',
            checkin_at TEXT NOT NULL,
            checkout_at TEXT
        );
        """
    )
    db.commit()

# -------------------- Templates --------------------

BASE = """
<!doctype html>
<html lang="nl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{{ title or 'Bezoekersregistratie' }}</title>
  <style>
    :root { --bg:#0b1020; --card:#141a32; --muted:#8fa2c2; --accent:#6db7ff; --ok:#33d17a; --warn:#ffcc00; }
    *{box-sizing:border-box} body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,Ubuntu,'Helvetica Neue',Arial;color:#e6ecfb;background:var(--bg)}
    .container{max-width:1100px;margin:40px auto;padding:0 16px}
    .grid{display:grid;gap:18px;grid-template-columns:1.2fr 1fr}
    .card{background:var(--card);border-radius:18px;padding:18px;box-shadow:0 10px 30px rgba(0,0,0,.25)}
    h1,h2{margin:.2rem 0 .8rem}
    a{color:var(--accent);text-decoration:none}
    label{display:block;margin:.5rem 0 .25rem;color:var(--muted)}
    input{width:100%;padding:12px 14px;border-radius:12px;border:1px solid #2a335c;background:#0f1430;color:#e6ecfb}
    .row{display:grid;grid-template-columns:1fr 1fr;gap:12px}
    .btn{display:inline-block;padding:10px 14px;border-radius:12px;border:none;background:var(--accent);color:#071023;font-weight:600;cursor:pointer}
    .btn.secondary{background:#2a335c;color:#e6ecfb}
    table{width:100%;border-collapse:collapse;margin-top:6px}
    th,td{padding:10px;border-bottom:1px solid #2a335c;text-align:left}
    .status-in{color:var(--ok);font-weight:700}
    .status-out{color:#ff6b6b;font-weight:700}
    .pill{display:inline-block;padding:4px 8px;border-radius:999px;background:#10173a;color:#bcd;}
    .topbar{display:flex;gap:10px;align-items:center;justify-content:space-between;margin-bottom:12px}
    .small{font-size:.9rem;color:var(--muted)}
    .danger{background:#ff6b6b;color:#1a0f0f}
  </style>
</head>
<body>
  <div class="container">
    <div class="topbar">
      <h1>Bezoekersregistratie</h1>
      <div>
        <a class="btn secondary" href="{{ url_for('dashboard') }}">BHV-overzicht</a>
        <a class="btn secondary" href="{{ url_for('index') }}">Nieuwe check-in</a>
      </div>
    </div>
    {{ body|safe }}
    <p class="small">Tijdzone server: {{ now.strftime('%Y-%m-%d %H:%M') }}</p>
  </div>
</body>
</html>
"""

INDEX_BODY = """
<div class="grid">
  <div class="card">
    <h2>Bezoeker inchecken</h2>
    <form method="post" action="{{ url_for('checkin') }}">
      <div class="row">
        <div>
          <label>Voornaam</label>
          <input name="first_name" required />
        </div>
        <div>
          <label>Achternaam</label>
          <input name="last_name" required />
        </div>
      </div>
      <label>Bedrijf</label>
      <input name="company" required />
      <label>Telefoonnummer</label>
      <input name="phone" />
      <div style="margin-top:14px">
        <button class="btn" type="submit">Inchecken</button>
      </div>
    </form>
  </div>
  <div class="card">
    <h2>Laatst ingecheckt</h2>
    <table>
      <thead><tr><th>Naam</th><th>Bedrijf</th><th>Tijd</th><th></th></tr></thead>
      <tbody>
        {% for v in recent %}
          <tr>
            <td>{{ v['first_name'] }} {{ v['last_name'] }}</td>
            <td>{{ v['company'] }}</td>
            <td>{{ v['checkin_at'][-5:] }}</td>
            <td><a class="pill" href="{{ url_for('badge', visitor_id=v['id']) }}" target="_blank">Badge</a></td>
          </tr>
        {% else %}
          <tr><td colspan="4" class="small">Nog geen bezoekers.</td></tr>
        {% endfor %}
      </tbody>
    </table>
  </div>
</div>
"""

DASHBOARD_BODY = """
<div class="card">
  <h2>BHV-overzicht</h2>
  <p class="small">Wie is er momenteel binnen?</p>
  <table>
    <thead>
      <tr><th>Naam</th><th>Bedrijf</th><th>Telefoon</th><th>Check-in</th><th>Status</th><th>Actie</th><th>Badge</th></tr>
    </thead>
    <tbody>
      {% for v in inside %}
        <tr>
          <td>{{ v['first_name'] }} {{ v['last_name'] }}</td>
          <td>{{ v['company'] }}</td>
          <td>{{ v['phone'] or '-' }}</td>
          <td>{{ v['checkin_at'].replace('T',' ')[:16] }}</td>
          <td class="status-in">IN</td>
          <td>
            <form method="post" action="{{ url_for('checkout', visitor_id=v['id']) }}" style="display:inline">
              <button class="btn danger" type="submit">Uitchecken</button>
            </form>
          </td>
          <td><a class="pill" href="{{ url_for('badge', visitor_id=v['id']) }}" target="_blank">Print badge</a></td>
        </tr>
      {% else %}
        <tr><td colspan="7" class="small">Niemand binnen.</td></tr>
      {% endfor %}
    </tbody>
  </table>

  <h2 style="margin-top:26px">Vandaag uitgecheckt</h2>
  <table>
    <thead>
      <tr><th>Naam</th><th>Bedrijf</th><th>Check-in</th><th>Uitcheck</th><th>Status</th></tr>
    </thead>
    <tbody>
      {% for v in outside %}
        <tr>
          <td>{{ v['first_name'] }} {{ v['last_name'] }}</td>
          <td>{{ v['company'] }}</td>
          <td>{{ v['checkin_at'].replace('T',' ')[:16] }}</td>
          <td>{{ (v['checkout_at'] or '').replace('T',' ')[:16] }}</td>
          <td class="status-out">OUT</td>
        </tr>
      {% else %}
        <tr><td colspan="5" class="small">Nog niemand uitgecheckt.</td></tr>
      {% endfor %}
    </tbody>
  </table>
</div>
"""

BADGE_HTML = """
<!doctype html>
<html lang="nl">
<head>
  <meta charset="utf-8" />
  <title>Badge – {{ v['first_name'] }} {{ v['last_name'] }}</title>
  <style>
    /* Stel de paginagrootte in op een gangbare labelmaat (bijv. 90x54 mm voor DYMO 99014). */
    @page { size: 152mm 101mm; margin: 0; }
    @media print { body { -webkit-print-color-adjust: exact; print-color-adjust: exact; } }
    body { margin:0; font-family: system-ui, Arial, sans-serif; }
    .badge { width:90mm; height:54mm; padding:6mm 8mm; display:flex; flex-direction:column; justify-content:center; border:2px solid #000; }
    .name { font-size: 20pt; font-weight: 800; line-height: 1.1; }
    .company { font-size: 14pt; margin-top:4mm; }
    .meta { position:absolute; bottom:4mm; right:8mm; font-size:9pt; }
  </style>
</head>
<body>
  <div class="badge">
    <div class="name">{{ v['first_name'] }} {{ v['last_name'] }}</div>
    <div class="company">{{ v['company'] }}</div>
    <div class="meta">{{ v['checkin_at'][:10] }}</div>
  </div>
  <script>
    // Automatisch printdialoog openen
    window.onload = () => window.print();
  </script>
</body>
</html>
"""

# -------------------- Routes --------------------

@app.before_request
def _ensure_db():
    init_db()

@app.route("/")
def index():
    db = get_db()
    cur = db.execute(
        "SELECT * FROM visitors ORDER BY id DESC LIMIT 10"
    )
    recent = cur.fetchall()
    html = render_template_string(
        BASE,
        title="Check-in",
        body=render_template_string(INDEX_BODY, recent=recent),
        now=datetime.now(),
    )
    return html

@app.route("/checkin", methods=["POST"])
def checkin():
    first = request.form.get("first_name", "").strip()
    last = request.form.get("last_name", "").strip()
    company = request.form.get("company", "").strip()
    phone = request.form.get("phone", "")
    if not (first and last and company):
        abort(400, "Voornaam, achternaam en bedrijf zijn verplicht.")

    db = get_db()
    now = datetime.now().isoformat(timespec="minutes")
    db.execute(
        "INSERT INTO visitors(first_name,last_name,company,phone,status,checkin_at) VALUES (?,?,?,?, 'in', ?)",
        (first, last, company, phone, now),
    )
    db.commit()
    return redirect(url_for("dashboard"))

@app.route("/dashboard")
def dashboard():
    db = get_db()
    today = datetime.now().date().isoformat()
    inside = db.execute(
        "SELECT * FROM visitors WHERE status='in' ORDER BY checkin_at DESC"
    ).fetchall()
    outside = db.execute(
        "SELECT * FROM visitors WHERE status='out' AND substr(checkout_at,1,10)=? ORDER BY checkout_at DESC",
        (today,),
    ).fetchall()

    html = render_template_string(
        BASE,
        title="BHV-overzicht",
        body=render_template_string(DASHBOARD_BODY, inside=inside, outside=outside),
        now=datetime.now(),
    )
    return html

@app.route("/checkout/<int:visitor_id>", methods=["POST"])
def checkout(visitor_id: int):
    db = get_db()
    now = datetime.now().isoformat(timespec="minutes")
    db.execute(
        "UPDATE visitors SET status='out', checkout_at=? WHERE id=?",
        (now, visitor_id),
    )
    db.commit()
    return redirect(url_for("dashboard"))

@app.route("/badge/<int:visitor_id>")
def badge(visitor_id: int):
    db = get_db()
    v = db.execute("SELECT * FROM visitors WHERE id=?", (visitor_id,)).fetchone()
    if not v:
        abort(404)
    return render_template_string(BADGE_HTML, v=v)

# -------------------- Entry point --------------------

if __name__ == "__main__":
    print("\nBezoekersregistratie start op http://127.0.0.1:5000 …")
    app.run(debug=True)
