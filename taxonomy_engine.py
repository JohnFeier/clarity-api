import csv
import io
import json
import os
import sqlite3
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
import openai

CSV_LOCAL_PATH = os.path.join(os.path.dirname(__file__), "Google_Sheet_for_Kumu.csv")
TAXONOMY_CSV_URL = os.getenv("TAXONOMY_CSV_URL", "").strip()
SHEETS_WEBHOOK_URL = os.getenv("SHEETS_WEBHOOK_URL", "").strip()
LEDGER_CSV_URL = os.getenv("LEDGER_CSV_URL", "").strip()
DB_PATH = os.path.join(os.path.dirname(__file__), "interactions.db")

VERTICAL_OPERATORS = [
    "FORGE",       # Creation, synthesis, birth of new structure
    "ERODE",       # Decay, dissolution, hollowing out
    "BIND",        # Integration, alignment, trust, stabilization
    "COLLIDE",     # Friction, disruption, acute clash
    "TRANSMIT",    # Diffusion, exchange, amplification across boundaries
    "CONTAIN",     # Constraint, governance, regulation, resistance
    "METABOLIZE",  # Adaptation, reshaping, absorbing shock into evolution
    "ENDURE"       # Continuity, cyclical recurrence, deep inertia
]

_NOUN_TO_GROUPS = defaultdict(set)
_ALL_GROUPS = set()
_LOADED = False


def _post_to_sheets(payload):
    """Mirrors a ledger row or candidate word to Google Sheets if SHEETS_WEBHOOK_URL is configured."""
    if not SHEETS_WEBHOOK_URL:
        return
    try:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            SHEETS_WEBHOOK_URL,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except Exception as e:
        print(f"[Taxonomy] Google Sheets sync warning: {e}")


def _parse_csv_stream(stream):
    global _NOUN_TO_GROUPS, _ALL_GROUPS
    noun_map = defaultdict(set)
    groups = set()
    reader = csv.DictReader(stream)
    for row in reader:
        label = (row.get("Label") or row.get("Id") or "").strip()
        group = (row.get("Group") or "").strip()
        if label and group:
            noun_map[label.lower()].add(group)
            groups.add(group)
    if noun_map:
        _NOUN_TO_GROUPS = noun_map
        _ALL_GROUPS = groups


def load_taxonomy(force_reload=False):
    """Loads the 31-domain Kumu noun taxonomy from a live Google Sheet CSV URL or local CSV."""
    global _LOADED
    if _LOADED and not force_reload:
        return

    loaded_from_url = False
    if TAXONOMY_CSV_URL:
        try:
            with urllib.request.urlopen(TAXONOMY_CSV_URL, timeout=6) as resp:
                text = resp.read().decode("utf-8-sig")
                _parse_csv_stream(io.StringIO(text))
                loaded_from_url = True
        except Exception as e:
            print(f"[Taxonomy] Remote CSV fetch failed ({e}); falling back to local CSV.")

    if not loaded_from_url and os.path.exists(CSV_LOCAL_PATH):
        with open(CSV_LOCAL_PATH, mode="r", encoding="utf-8-sig", newline="") as f:
            _parse_csv_stream(f)

    _LOADED = True
    print(f"[Taxonomy] Loaded {len(_NOUN_TO_GROUPS)} unique nouns across {len(_ALL_GROUPS)} domains.")


def init_db():
    """Creates/migrates the SQLite interaction ledger for horizontal domains, funnel mode, and vertical operators."""
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                funnel_mode TEXT DEFAULT 'triangulation',
                noun_1 TEXT NOT NULL,
                noun_2 TEXT NOT NULL,
                noun_3 TEXT NOT NULL,
                domains_1 TEXT NOT NULL,
                domains_2 TEXT NOT NULL,
                domains_3 TEXT NOT NULL,
                primary_operator TEXT,
                secondary_operator TEXT,
                tier_1 TEXT,
                tier_2 TEXT,
                tier_3 TEXT
            )
        """)
        existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(interactions)").fetchall()}
        if "funnel_mode" not in existing_cols:
            conn.execute("ALTER TABLE interactions ADD COLUMN funnel_mode TEXT DEFAULT 'triangulation'")
        if "primary_operator" not in existing_cols:
            conn.execute("ALTER TABLE interactions ADD COLUMN primary_operator TEXT")
        if "secondary_operator" not in existing_cols:
            conn.execute("ALTER TABLE interactions ADD COLUMN secondary_operator TEXT")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS candidate_nouns (
                noun TEXT PRIMARY KEY,
                assigned_domain TEXT NOT NULL,
                times_seen INTEGER NOT NULL DEFAULT 1,
                first_seen TEXT NOT NULL
            )
        """)
        conn.commit()
    finally:
        conn.close()


def _classify_unknown_noun(noun):
    """Assigns a brand-new user word to the closest of the 31 Kumu domains and queues it as a candidate."""
    if not _ALL_GROUPS:
        return ["General"]

    sorted_groups = sorted(_ALL_GROUPS)
    prompt = (
        f"Classify the concept '{noun}' into the single best-fitting domain from this exact list:\n"
        f"{', '.join(sorted_groups)}\n\n"
        "Respond with ONLY the exact domain name from the list above."
    )
    try:
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a strict taxonomic classifier. Output only one exact category name."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0,
            max_tokens=20
        )
        choice = response.choices[0].message["content"].
