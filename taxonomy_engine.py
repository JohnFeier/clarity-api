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
    """Assigns a brand-new user word to the closest of the 31 Kumu domains and queues English words as candidates."""
    if not _ALL_GROUPS:
        return ["General"]

    sorted_groups = sorted(_ALL_GROUPS)
    prompt = (
        f"Classify the concept '{noun}' (in whatever language it is written) into the single best-fitting domain "
        f"from this exact list:\n{', '.join(sorted_groups)}\n\n"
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
        choice = response.choices[0].message["content"].strip()
        matched = next((g for g in sorted_groups if g.lower() == choice.lower()), "General")
    except Exception as e:
        print(f"[Taxonomy] Dynamic classification fallback for '{noun}': {e}")
        matched = "General"

    # Only queue English/ASCII words into the Kumu candidate taxonomy
    if noun.isascii():
        try:
            init_db()
            conn = sqlite3.connect(DB_PATH)
            now = datetime.now(timezone.utc).isoformat()
            conn.execute("""
                INSERT INTO candidate_nouns (noun, assigned_domain, times_seen, first_seen)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(noun) DO UPDATE SET times_seen = times_seen + 1
            """, (noun.lower(), matched, now))
            conn.commit()
            conn.close()

            _post_to_sheets({
                "table": "candidates",
                "noun": noun.lower(),
                "assigned_domain": matched,
                "first_seen": now
            })
        except Exception as db_err:
            print(f"[Taxonomy] Candidate noun log skipped: {db_err}")

    return [matched]

def lookup_nouns(nouns):
    """Returns structural metadata for each input word from Google_Sheet_for_Kumu.csv."""
    load_taxonomy()
    results = []
    for raw in nouns:
        clean = raw.strip()
        key = clean.lower()
        if key in _NOUN_TO_GROUPS:
            domains = sorted(_NOUN_TO_GROUPS[key])
            source = "kumu_taxonomy"
        else:
            domains = _classify_unknown_noun(clean)
            source = "dynamic_candidate"

        results.append({
            "noun": clean,
            "domains": domains,
            "is_bridge": len(domains) > 1,
            "source": source
        })
    return results


def log_interaction(
    noun_profiles,
    tier_1,
    tier_2,
    tier_3,
    primary_operator="FORGE",
    secondary_operator="",
    funnel_mode="triangulation"
):
    """Records the triad, funnel mode, horizontal domain coordinates, vertical verb operators, and synthesis."""
    try:
        init_db()
        conn = sqlite3.connect(DB_PATH)
        now = datetime.now(timezone.utc).isoformat()
        cur = conn.execute("""
            INSERT INTO interactions (
                created_at, funnel_mode, noun_1, noun_2, noun_3,
                domains_1, domains_2, domains_3,
                primary_operator, secondary_operator,
                tier_1, tier_2, tier_3
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            now,
            funnel_mode,
            noun_profiles[0]["noun"],
            noun_profiles[1]["noun"],
            noun_profiles[2]["noun"],
            json.dumps(noun_profiles[0]["domains"]),
            json.dumps(noun_profiles[1]["domains"]),
            json.dumps(noun_profiles[2]["domains"]),
            primary_operator,
            secondary_operator,
            tier_1,
            tier_2,
            tier_3
        ))
        row_id = cur.lastrowid
        conn.commit()
        conn.close()

        _post_to_sheets({
            "table": "interactions",
            "id": row_id,
            "created_at": now,
            "funnel_mode": funnel_mode,
            "word_1": noun_profiles[0]["noun"],
            "word_2": noun_profiles[1]["noun"],
            "word_3": noun_profiles[2]["noun"],
            "domains_1": ", ".join(noun_profiles[0]["domains"]),
            "domains_2": ", ".join(noun_profiles[1]["domains"]),
            "domains_3": ", ".join(noun_profiles[2]["domains"]),
            "primary_operator": primary_operator,
            "secondary_operator": secondary_operator,
            "tier_1": tier_1,
            "tier_2": tier_2,
            "tier_3": tier_3
        })
    except Exception as e:
        print(f"[Taxonomy] Interaction log warning: {e}")


def _split_domains(val):
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if not val:
        return []
    return [p.strip() for p in str(val).split(",") if p.strip()]


def _fetch_remote_sheet_ledger():
    """Fetches persistent ledger rows from SHEETS_WEBHOOK_URL (doGet JSON) or LEDGER_CSV_URL."""
    remote_runs = []
    remote_cands = []

    if SHEETS_WEBHOOK_URL:
        try:
            req = urllib.request.Request(SHEETS_WEBHOOK_URL, method="GET")
            with urllib.request.urlopen(req, timeout=7) as resp:
                raw = resp.read().decode("utf-8")
                data = json.loads(raw)
                for idx, r in enumerate(data.get("interactions", []), start=1):
                    w1 = str(r.get("word_1") or r.get("noun_1") or "").strip()
                    w2 = str(r.get("word_2") or r.get("noun_2") or "").strip()
                    w3 = str(r.get("word_3") or r.get("noun_3") or "").strip()
                    if not (w1 and w2 and w3):
                        continue
                    remote_runs.append({
                        "id": int(r.get("id") or idx),
                        "created_at": str(r.get("created_at") or ""),
                        "funnel_mode": str(r.get("funnel_mode") or "triangulation"),
                        "noun_1": w1,
                        "noun_2": w2,
                        "noun_3": w3,
                        "domains_1": _split_domains(r.get("domains_1")),
                        "domains_2": _split_domains(r.get("domains_2")),
                        "domains_3": _split_domains(r.get("domains_3")),
                        "primary_operator": str(r.get("primary_operator") or "FORGE").upper(),
                        "secondary_operator": str(r.get("secondary_operator") or "").upper(),
                        "tier_1": str(r.get("tier_1") or ""),
                        "tier_2": str(r.get("tier_2") or ""),
                        "tier_3": str(r.get("tier_3") or ""),
                        "radiance_url": str(r.get("radiance_url") or ""),
                        "radiance_lens": str(r.get("radiance_lens") or "")
                    })
                for c in data.get("candidates", []):
                    noun = str(c.get("noun") or "").strip()
                    if noun:
                        remote_cands.append({
                            "noun": noun,
                            "assigned_domain": str(c.get("assigned_domain") or "General"),
                            "times_seen": int(c.get("times_seen") or 1),
                            "first_seen": str(c.get("first_seen") or "")
                        })
                return remote_runs, remote_cands
        except Exception as e:
            print(f"[Taxonomy] Sheets doGet fetch skipped ({e}); checking CSV/SQLite fallback.")

    if LEDGER_CSV_URL:
        try:
            with urllib.request.urlopen(LEDGER_CSV_URL, timeout=7) as resp:
                text = resp.read().decode("utf-8-sig")
                reader = csv.DictReader(io.StringIO(text))
                for idx, r in enumerate(reader, start=1):
                    w1 = str(r.get("word_1") or r.get("noun_1") or "").strip()
                    w2 = str(r.get("word_2") or r.get("noun_2") or "").strip()
                    w3 = str(r.get("word_3") or r.get("noun_3") or "").strip()
                    if not (w1 and w2 and w3):
                        continue
                    remote_runs.append({
                        "id": int(r.get("id") or idx),
                        "created_at": str(r.get("created_at") or ""),
                        "funnel_mode": str(r.get("funnel_mode") or "triangulation"),
                        "noun_1": w1,
                        "noun_2": w2,
                        "noun_3": w3,
                        "domains_1": _split_domains(r.get("domains_1")),
                        "domains_2": _split_domains(r.get("domains_2")),
                        "domains_3": _split_domains(r.get("domains_3")),
                        "primary_operator": str(r.get("primary_operator") or "FORGE").upper(),
                        "secondary_operator": str(r.get("secondary_operator") or "").upper(),
                        "tier_1": str(r.get("tier_1") or ""),
                        "tier_2": str(r.get("tier_2") or ""),
                        "tier_3": str(r.get("tier_3") or ""),
                        "radiance_url": str(r.get("radiance_url") or ""),
                        "radiance_lens": str(r.get("radiance_lens") or "")
                    })
        except Exception as e:
            print(f"[Taxonomy] Remote ledger CSV fetch warning: {e}")

    return remote_runs, remote_cands


def get_ledger_data(limit=250):
    """Returns persistent Google Sheets + local SQLite interactions, candidate nouns, and summary stats."""
    init_db()
    remote_runs, remote_cands = _fetch_remote_sheet_ledger()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("""
            SELECT
                id, created_at, funnel_mode,
                noun_1, noun_2, noun_3,
                domains_1, domains_2, domains_3,
                primary_operator, secondary_operator,
                tier_1, tier_2, tier_3
            FROM interactions
            ORDER BY id DESC
            LIMIT ?
        """, (limit,)).fetchall()

        local_runs = []
        for r in rows:
            local_runs.append({
                "id": r["id"],
                "created_at": r["created_at"],
                "funnel_mode": r["funnel_mode"] or "triangulation",
                "noun_1": r["noun_1"],
                "noun_2": r["noun_2"],
                "noun_3": r["noun_3"],
                "domains_1": json.loads(r["domains_1"]) if r["domains_1"] else [],
                "domains_2": json.loads(r["domains_2"]) if r["domains_2"] else [],
                "domains_3": json.loads(r["domains_3"]) if r["domains_3"] else [],
                "primary_operator": (r["primary_operator"] or "FORGE").upper(),
                "secondary_operator": (r["secondary_operator"] or "").upper(),
                "tier_1": r["tier_1"] or "",
                "tier_2": r["tier_2"] or "",
                "tier_3": r["tier_3"] or "",
                "radiance_url": "",
                "radiance_lens": ""
            })

        cand_rows = conn.execute("""
            SELECT noun, assigned_domain, times_seen, first_seen
            FROM candidate_nouns
            ORDER BY times_seen DESC, first_seen DESC
            LIMIT ?
        """, (limit,)).fetchall()
        local_cands = [
            {
                "noun": c["noun"],
                "assigned_domain": c["assigned_domain"],
                "times_seen": c["times_seen"],
                "first_seen": c["first_seen"]
            }
            for c in cand_rows
        ]
    finally:
        conn.close()

    # Merge remote Google Sheets rows with local SQLite rows, preserving Radiance artwork metadata
    seen_map = {}
    merged_runs = []
    for item in (remote_runs + local_runs):
        key = (
            item["created_at"][:19],
            item["noun_1"].lower(),
            item["noun_2"].lower(),
            item["noun_3"].lower()
        )
        if key not in seen_map:
            seen_map[key] = item
            merged_runs.append(item)
        else:
            existing = seen_map[key]
            if not existing.get("radiance_url") and item.get("radiance_url"):
                existing["radiance_url"] = item["radiance_url"]
                existing["radiance_lens"] = item.get("radiance_lens", "")

    merged_runs.sort(key=lambda x: x["created_at"], reverse=True)
    for idx, item in enumerate(merged_runs, start=1):
        item["display_id"] = len(merged_runs) - idx + 1

    operator_counts = defaultdict(int)
    for item in merged_runs:
        operator_counts[item["primary_operator"]] += 1

    cand_map = {}
    for c in (remote_cands + local_cands):
        k = c["noun"].lower()
        if k not in cand_map:
            cand_map[k] = dict(c)
        else:
            cand_map[k]["times_seen"] = max(cand_map[k]["times_seen"], c["times_seen"])
    merged_cands = sorted(cand_map.values(), key=lambda x: (-x["times_seen"], x["noun"]))

    return {
        "total_interactions": len(merged_runs),
        "source": "google_sheets+sqlite" if remote_runs else "sqlite",
        "operator_counts": dict(operator_counts),
        "interactions": merged_runs[:limit],
        "candidates": merged_cands[:limit]
    }


def export_ledger_csv(table="interactions"):
    """Exports the persistent interactions ledger or candidate_nouns table as a clean CSV string."""
    ledger = get_ledger_data(limit=5000)
    output = io.StringIO()
    writer = csv.writer(output)

    if table == "candidates":
        writer.writerow(["noun", "assigned_domain", "times_seen", "first_seen"])
        for c in ledger["candidates"]:
            writer.writerow([c["noun"], c["assigned_domain"], c["times_seen"], c["first_seen"]])
    else:
        writer.writerow([
            "id", "created_at", "funnel_mode",
            "word_1", "word_2", "word_3",
            "domains_1", "domains_2", "domains_3",
            "primary_operator", "secondary_operator",
            "tier_1", "tier_2", "tier_3"
        ])
        for r in ledger["interactions"]:
            writer.writerow([
                r.get("display_id", r["id"]), r["created_at"], r["funnel_mode"],
                r["noun_1"], r["noun_2"], r["noun_3"],
                ", ".join(r["domains_1"]), ", ".join(r["domains_2"]), ", ".join(r["domains_3"]),
                r["primary_operator"], r["secondary_operator"],
                r["tier_1"], r["tier_2"], r["tier_3"]
            ])

    return output.getvalue()
def suggest_triad_neighbors(target_word, triad_words=None, limit=4):
    """
    Finds semantic neighbors from the 31-domain Kumu map for single-node triad swapping:
    - 'allies': concepts sharing at least one domain with target_word (preferring bridge nodes)
    - 'counterweights': concepts from orthogonal domains not present in the active triad
    """
    load_taxonomy()
    target_clean = (target_word or "").strip()
    target_key = target_clean.lower()
    exclude = {w.strip().lower() for w in (triad_words or []) if w and w.strip()}
    exclude.add(target_key)

    target_domains = set(_NOUN_TO_GROUPS.get(target_key, set()))
    if not target_domains and target_clean:
        target_domains = set(_classify_unknown_noun(target_clean))

    triad_domains = set(target_domains)
    for w in (triad_words or []):
        w_key = (w or "").strip().lower()
        if w_key in _NOUN_TO_GROUPS:
            triad_domains.update(_NOUN_TO_GROUPS[w_key])

    allies = []
    counterweights = []

    for noun_key, groups in sorted(_NOUN_TO_GROUPS.items()):
        if noun_key in exclude:
            continue
        overlap = len(groups & target_domains)
        if overlap > 0:
            allies.append((overlap, len(groups), noun_key, sorted(groups)))
        elif not (groups & triad_domains):
            counterweights.append((len(groups), noun_key, sorted(groups)))

    allies.sort(key=lambda x: (-x[0], -x[1], x[2]))
    counterweights.sort(key=lambda x: (-x[0], x[1]))

    sampled_counterweights = []
    if counterweights:
        step = max(1, len(counterweights) // max(1, limit))
        sampled_counterweights = counterweights[::step][:limit]

    return {
        "target": target_clean,
        "target_domains": sorted(target_domains),
        "allies": [
            {"noun": item[2].title(), "domains": item[3], "is_bridge": len(item[3]) > 1}
            for item in allies[:limit]
        ],
        "counterweights": [
            {"noun": item[1].title(), "domains": item[2], "is_bridge": len(item[2]) > 1}
            for item in sampled_counterweights
        ]
    }


def compute_triad_tension(profiles):
    """
    Computes a deterministic Semantic Distance & Tension profile (0-100) across the 3 profiles
    using their 31-domain Kumu coordinates and bridge-node flags.
    """
    if not profiles or len(profiles) < 3:
        return {
            "tension_score": 50,
            "regime": "Balanced Triad",
            "unique_domain_count": 0,
            "bridge_nouns": [],
            "pairs": {}
        }

    p1, p2, p3 = profiles[0], profiles[1], profiles[2]
    d1, d2, d3 = set(p1.get("domains", [])), set(p2.get("domains", [])), set(p3.get("domains", []))
    all_domains = d1 | d2 | d3
    unique_count = len(all_domains)

    shared_12 = sorted(d1 & d2)
    shared_23 = sorted(d2 & d3)
    shared_13 = sorted(d1 & d3)
    pair_overlap_count = sum(1 for s in (shared_12, shared_23, shared_13) if s)

    bridge_nouns = [p["noun"] for p in (p1, p2, p3) if p.get("is_bridge")]

    raw_score = 35 + (unique_count * 12) - (pair_overlap_count * 14) + (len(bridge_nouns) * 5)
    tension_score = max(10, min(98, raw_score))

    if pair_overlap_count == 0 and unique_count >= 3:
        regime = "High-Voltage Collision"
    elif pair_overlap_count >= 2 and unique_count <= 2:
        regime = "Harmonic Cluster"
    else:
        regime = "Bridged Cross-Domain"

    return {
        "tension_score": tension_score,
        "regime": regime,
        "unique_domain_count": unique_count,
        "unique_domains": sorted(all_domains),
        "bridge_nouns": bridge_nouns,
        "pairs": {
            "ab": {"shared": shared_12, "type": "Resonant Bond" if shared_12 else "Orthogonal Leap"},
            "bc": {"shared": shared_23, "type": "Resonant Bond" if shared_23 else "Orthogonal Leap"},
            "ac": {"shared": shared_13, "type": "Resonant Bond" if shared_13 else "Orthogonal Leap"}
        }
    }


OPPOSING_OPERATOR_PAIRS = {
    frozenset(["FORGE", "ERODE"]): ("Creation vs. Dissolution", "Generative construction collides directly with structural decay."),
    frozenset(["BIND", "COLLIDE"]): ("Cohesion vs. Rupture", "Integrative alignment strains against acute disruptive friction."),
    frozenset(["TRANSMIT", "CONTAIN"]): ("Diffusion vs. Containment", "Boundary-crossing amplification pushes against regulatory restraint."),
    frozenset(["METABOLIZE", "ENDURE"]): ("Adaptation vs. Permanence", "Continuous evolutionary reshaping meets deep cyclical inertia.")
}


def detect_triad_paradox(profiles, primary_operator="FORGE", secondary_operator="", tension_data=None):
    """
    Detects structural paradoxes or dialectical counter-forces across the triad's
    vertical operators and horizontal 31-domain coordinates (zero extra LLM calls).
    """
    p_op = (primary_operator or "FORGE").strip().upper()
    s_op = (secondary_operator or "").strip().upper()
    pair_key = frozenset([p_op, s_op]) if s_op else frozenset()

    tension_score = (tension_data or {}).get("tension_score", 50)
    unique_domains = (tension_data or {}).get("unique_domains", [])

    if pair_key in OPPOSING_OPERATOR_PAIRS:
        label, desc = OPPOSING_OPERATOR_PAIRS[pair_key]
        return {
            "has_paradox": True,
            "paradox_type": label,
            "pole_a": p_op,
            "pole_b": s_op,
            "intensity": "High",
            "resolution_note": desc
        }

    if tension_score >= 78 and len(unique_domains) >= 3:
        return {
            "has_paradox": True,
            "paradox_type": "Orthogonal Domain Dialectic",
            "pole_a": unique_domains[0],
            "pole_b": unique_domains[-1],
            "intensity": "Moderate",
            "resolution_note": (
                f"Bridges {len(unique_domains)} non-overlapping domains under {p_op}, "
                "requiring a third-order synthesis to reconcile competing frames."
            )
        }

    return {
        "has_paradox": False,
        "paradox_type": "Coherent Vector",
        "pole_a": p_op,
        "pole_b": s_op or "Aligned",
        "intensity": "Low",
        "resolution_note": "Forces reinforce rather than contradict each other across the triad."
    }


def recommend_bridge_catalysts(triad_words, limit=5):
    """
    Finds multi-domain bridge nouns from the 31-domain Kumu map that connect
    two or more distinct domains present in the active triad (zero extra LLM calls).
    """
    load_taxonomy()
    clean_words = [w.strip() for w in (triad_words or []) if w and w.strip()]
    exclude = {w.lower() for w in clean_words}

    triad_domains = set()
    for w in clean_words:
        key = w.lower()
        if key in _NOUN_TO_GROUPS:
            triad_domains.update(_NOUN_TO_GROUPS[key])
        else:
            triad_domains.update(_classify_unknown_noun(w))

    scored_bridges = []
    for noun_key, groups in sorted(_NOUN_TO_GROUPS.items()):
        if noun_key in exclude or len(groups) < 2:
            continue
        overlap = sorted(groups & triad_domains)
        if len(overlap) >= 2:
            scored_bridges.append((2, len(overlap), len(groups), noun_key, sorted(groups), overlap))
        elif len(overlap) == 1:
            scored_bridges.append((1, 1, len(groups), noun_key, sorted(groups), overlap))

    scored_bridges.sort(key=lambda x: (-x[0], -x[1], -x[2], x[3]))

    return {
        "triad": clean_words,
        "active_domains": sorted(triad_domains),
        "catalysts": [
            {
                "noun": item[3].title(),
                "domains": item[4],
                "connected_triad_domains": item[5],
                "bridge_strength": "Cross-Triad Bridge" if item[0] == 2 else "Adjacent Expansion"
            }
            for item in scored_bridges[:limit]
        ]
    }


def compute_triad_equilibrium(profiles, focal_star="", primary_operator="FORGE"):
    """
    Computes structural weight distribution and geometric equilibrium across the 3 concepts
    using their 31-domain breadth, bridge status, and active Focal Star anchor (zero LLM calls).
    """
    if not profiles or len(profiles) < 3:
        return {
            "equilibrium_score": 100,
            "geometry": "Symmetric Triangle",
            "fulcrum_noun": "",
            "weights": []
        }

    focal_key = (focal_star or "").strip().lower()
    raw_weights = []
    for p in profiles[:3]:
        noun = p["noun"]
        domain_count = max(1, len(p.get("domains", [])))
        score = 10.0 + (domain_count * 4.5)
        if p.get("is_bridge"):
            score += 3.5
        if noun.lower() == focal_key:
            score += 4.0
        raw_weights.append((noun, score, domain_count, bool(p.get("is_bridge"))))

    total = sum(w[1] for w in raw_weights) or 1.0
    shares = [round((w[1] / total) * 100, 1) for w in raw_weights]
    shares[-1] = round(100.0 - sum(shares[:-1]), 1)

    spread = max(shares) - min(shares)
    equilibrium_score = max(15, min(99, int(round(100 - (spread * 1.8)))))

    ranked = sorted(zip(shares, raw_weights), key=lambda x: (-x[0], x[1][0]))
    fulcrum_noun = ranked[0][1][0]

    if spread <= 9.0:
        geometry = "Symmetric Triangle"
    elif (ranked[0][0] - ranked[1][0]) >= 10.0:
        geometry = "Anchor-Dominated"
    else:
        geometry = "Polarized Axis"

    return {
        "equilibrium_score": equilibrium_score,
        "geometry": geometry,
        "fulcrum_noun": fulcrum_noun,
        "operator_axis": (primary_operator or "FORGE").strip().upper(),
        "weights": [
            {
                "noun": item[0],
                "share_pct": share,
                "domain_count": item[2],
                "is_bridge": item[3]
            }
            for share, item in zip(shares, raw_weights)
        ]
    }

OPERATOR_TEMPORAL_ARCS = {
    "FORGE": {
        "past_seed": "Latent raw elements gathering before institutional form",
        "present_pivot": "Active crystallization of a new structural synthesis",
        "future_trajectory": "Consolidates into an enduring baseline paradigm"
    },
    "ERODE": {
        "past_seed": "Legacy consensus taken for granted as permanent",
        "present_pivot": "Progressive hollowing out of structural legitimacy",
        "future_trajectory": "Leaves behind fragmented ruins awaiting replacement"
    },
    "BIND": {
        "past_seed": "Isolated domains operating without shared grammar",
        "present_pivot": "Cross-domain alignment locking disparate forces together",
        "future_trajectory": "Forms a resilient, interdependent network"
    },
    "COLLIDE": {
        "past_seed": "Accumulating boundary pressure kept artificially separate",
        "present_pivot": "Acute friction and high-voltage structural rupture",
        "future_trajectory": "Forces a decisive realignment across the fault line"
    },
    "TRANSMIT": {
        "past_seed": "Localized signal confined to a single origin domain",
        "present_pivot": "Rapid diffusion and amplification across boundaries",
        "future_trajectory": "Becomes ambient cultural or systemic infrastructure"
    },
    "CONTAIN": {
        "past_seed": "Unchecked volatility threatening systemic stability",
        "present_pivot": "Active boundary regulation holding energy in check",
        "future_trajectory": "Settles into governed equilibrium—or builds pressure for release"
    },
    "METABOLIZE": {
        "past_seed": "External shock initially experienced as disruption",
        "present_pivot": "Adaptive digestion turning friction into internal fuel",
        "future_trajectory": "Emerges as a higher-order, evolved organism"
    },
    "ENDURE": {
        "past_seed": "Deep cyclical recurrence established across prior eras",
        "present_pivot": "Steadfast continuity outlasting surface turbulence",
        "future_trajectory": "Reappears in recognizable form across future cycles"
    }
}


def analyze_temporal_shift(profiles, primary_operator="FORGE", era_tag=""):
    """
    Maps the triad's structural trajectory across Past Seed, Present Pivot, and Future Trajectory
    based on its vertical operator, domain composition, and optional era marker (zero extra LLM calls).
    """
    p_op = (primary_operator or "FORGE").strip().upper()
    arc = OPERATOR_TEMPORAL_ARCS.get(p_op, OPERATOR_TEMPORAL_ARCS["FORGE"])
    nouns = [p["noun"] for p in (profiles or [])[:3]]
    era_clean = (era_tag or "").strip()

    all_domains = []
    for p in (profiles or [])[:3]:
        for d in p.get("domains", []):
            if d not in all_domains:
                all_domains.append(d)

    horizon = "Cyclical / Multi-Era" if p_op in {"ENDURE", "METABOLIZE"} else (
        "Long-Arc Structural" if p_op in {"ERODE", "CONTAIN", "FORGE"} else "Rapid Inflection"
    )

    return {
        "operator": p_op,
        "horizon": horizon,
        "era_focus": era_clean or "Trans-Historical",
        "triad_sequence": nouns,
        "anchor_domains": all_domains[:4],
        "past_seed": arc["past_seed"],
        "present_pivot": arc["present_pivot"],
        "future_trajectory": arc["future_trajectory"]
    }

INSTITUTIONAL_DOMAINS = {
    "Governance", "Law", "Economics", "Finance", "Institutions",
    "Science", "Technology", "Academia", "Politics", "Industry"
}
LIVED_CULTURAL_DOMAINS = {
    "Emotion", "Culture", "Family", "Ritual", "Art",
    "Mythology", "Spirituality", "Language", "Body", "Identity"
}

def detect_register_drift(profiles, lens="standard", bilingual_notes=False):
    """
    Detects cross-cultural (English <-> Tiếng Việt) and register drift (Academic/Institutional
    vs. Everyday/Colloquial) across the active triad (zero extra LLM calls).
    """
    nouns = [p["noun"] for p in (profiles or [])[:3]]
    has_vietnamese_diacritics = any(any(ord(ch) > 127 for ch in n) for n in nouns)
    selected_lens = (lens or "standard").strip().lower()

    all_domains = set()
    for p in (profiles or [])[:3]:
        all_domains.update(p.get("domains", []))

    has_institutional = bool(all_domains & INSTITUTIONAL_DOMAINS)
    has_lived = bool(all_domains & LIVED_CULTURAL_DOMAINS)

    if has_vietnamese_diacritics or selected_lens == "anglosphere" or bilingual_notes:
        drift_mode = "Cross-Cultural (EN ↔ VI)"
        risk_level = "High" if (has_institutional and has_lived) else "Moderate"
        advisory = (
            "Literal word-for-word translation risks flattening relational, face-saving, "
            "or register-specific subtext between English and Tiếng Việt."
        )
    elif has_institutional and has_lived:
        drift_mode = "Formal ↔ Lived Register Split"
        risk_level = "Moderate"
        advisory = (
            "Pairs systemic/institutional vocabulary with intimate human experience; "
            "watch how clinical definitions diverge from lived everyday meaning."
        )
    else:
        drift_mode = "Unified Register"
        risk_level = "Low"
        advisory = "All three concepts operate within a consistent communicative register."

    return {
        "drift_mode": drift_mode,
        "risk_level": risk_level,
        "has_non_ascii_terms": has_vietnamese_diacritics,
        "active_lens": selected_lens,
        "advisory": advisory
    }

def simulate_operator_counterfactual(profiles, current_operator="FORGE", target_operator="ERODE"):
    """
    Simulates how the active triad's structural trajectory, paradox polarity, and
    domain dynamics shift when projected through a counterfactual Vertical Operator (zero LLM calls).
    """
    curr_op = (current_operator or "FORGE").strip().upper()
    alt_op = (target_operator or "ERODE").strip().upper()
    if alt_op not in VERTICAL_OPERATORS:
        alt_op = "FORGE"

    nouns = [p["noun"] for p in (profiles or [])[:3]]
    triad_label = " • ".join(nouns) if nouns else "Triad"

    tension_data = compute_triad_tension(profiles)
    paradox_data = detect_triad_paradox(
        profiles,
        primary_operator=alt_op,
        secondary_operator=curr_op if curr_op != alt_op else "",
        tension_data=tension_data
    )
    temporal_data = analyze_temporal_shift(profiles, primary_operator=alt_op)

    is_polar_flip = frozenset([curr_op, alt_op]) in OPPOSING_OPERATOR_PAIRS

    return {
        "triad": nouns,
        "from_operator": curr_op,
        "to_operator": alt_op,
        "is_polar_inversion": is_polar_flip,
        "shift_summary": (
            f"Inverting {triad_label} from {curr_op} to {alt_op} flips its primary vector: "
            f"{temporal_data['present_pivot'].lower()}, leading toward a state that "
            f"{temporal_data['future_trajectory'].lower()}."
        ),
        "counterfactual_paradox": paradox_data,
        "counterfactual_temporal": temporal_data,
        "available_operators": [op for op in VERTICAL_OPERATORS if op != curr_op]
    }    

def solve_missing_triad_corner(noun_a, noun_b, desired_operator="FORGE", target_domain="", limit=5):
    """
    Given two known concepts (A, B) and a desired Vertical Operator or target domain,
    solves for top candidate 3rd concepts (C) from the 31-domain map that complete the triad
    (zero extra LLM calls).
    """
    load_taxonomy()
    a_clean = (noun_a or "").strip()
    b_clean = (noun_b or "").strip()
    op = (desired_operator or "FORGE").strip().upper()
    if op not in VERTICAL_OPERATORS:
        op = "FORGE"
    dom_filter = (target_domain or "").strip().lower()

    exclude = {a_clean.lower(), b_clean.lower()}
    a_domains = set(_NOUN_TO_GROUPS.get(a_clean.lower(), set()))
    if not a_domains and a_clean:
        a_domains = set(_classify_unknown_noun(a_clean))

    b_domains = set(_NOUN_TO_GROUPS.get(b_clean.lower(), set()))
    if not b_domains and b_clean:
        b_domains = set(_classify_unknown_noun(b_clean))

    ab_domains = a_domains | b_domains
    # High-tension operators prefer orthogonal 3rd corners; integrative operators prefer bridge corners
    prefer_orthogonal = op in {"COLLIDE", "ERODE", "CONTAIN"}

    candidates = []
    for noun_key, groups in sorted(_NOUN_TO_GROUPS.items()):
        if noun_key in exclude:
            continue
        if dom_filter and not any(dom_filter in g.lower() for g in groups):
            continue

        touches_a = bool(groups & a_domains)
        touches_b = bool(groups & b_domains)
        is_bridge = len(groups) > 1

        score = 0
        if prefer_orthogonal:
            # Reward concepts outside both A and B domains to spark productive rupture/contrast
            if not (groups & ab_domains):
                score += 6
            if is_bridge:
                score += 2
        else:
            # Reward true triangle closers that bridge A's domain and B's domain simultaneously
            if touches_a and touches_b:
                score += 8
            elif touches_a or touches_b:
                score += 4
            if is_bridge:
                score += 3

        if score > 0:
            candidates.append((score, len(groups), noun_key, sorted(groups), touches_a, touches_b))

    candidates.sort(key=lambda x: (-x[0], -x[1], x[2]))

    # Stride across top tier so results span diverse concepts instead of clustering alphabetically
    top_pool = candidates[: max(limit * 4, 12)]
    step = max(1, len(top_pool) // max(1, limit))
    picked = top_pool[::step][:limit]

    return {
        "anchor_a": a_clean,
        "anchor_b": b_clean,
        "desired_operator": op,
        "a_domains": sorted(a_domains),
        "b_domains": sorted(b_domains),
        "solutions": [
            {
                "noun": item[2].title(),
                "domains": item[3],
                "is_bridge": len(item[3]) > 1,
                "closure_type": (
                    "Dual-Anchor Bridge" if (item[4] and item[5])
                    else ("Single-Anchor Pivot" if (item[4] or item[5]) else "Orthogonal Catalyst")
                )
            }
            for item in picked
        ]
    }

def bisect_triad_edge(noun_a, noun_b, depth=2, limit_per_step=3):
    """
    Zeno's Infinite Bisection Zoom: recursively bisects the conceptual distance between
    two concepts (A and B) by finding intermediate bridge concepts from the 31-domain map
    that span their shared or transitional domains (zero extra LLM calls).
    """
    load_taxonomy()
    a_clean = (noun_a or "").strip()
    b_clean = (noun_b or "").strip()
    max_depth = max(1, min(int(depth or 2), 4))

    def _domains_for(term):
        key = term.lower()
        if key in _NOUN_TO_GROUPS:
            return set(_NOUN_TO_GROUPS[key])
        return set(_classify_unknown_noun(term)) if term else set()

    def _find_midpoint(left_term, right_term, seen_keys):
        d_left = _domains_for(left_term)
        d_right = _domains_for(right_term)
        shared = d_left & d_right
        union = d_left | d_right

        scored = []
        for noun_key, groups in sorted(_NOUN_TO_GROUPS.items()):
            if noun_key in seen_keys:
                continue
            touches_l = bool(groups & d_left)
            touches_r = bool(groups & d_right)
            score = 0
            if touches_l and touches_r:
                score += 10
            elif shared and (groups & shared):
                score += 7
            elif touches_l or touches_r:
                score += 4
            if len(groups) > 1:
                score += 3
            if score > 0:
                scored.append((score, len(groups), noun_key, sorted(groups)))

        scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
        if not scored:
            return None
        best = scored[0]
        return {
            "noun": best[2].title(),
            "domains": best[3],
            "is_bridge": len(best[3]) > 1,
            "transition_type": (
                "Dual-Domain Midpoint" if (set(best[3]) & d_left and set(best[3]) & d_right)
                else "Domain Stepping Stone"
            )
        }

    used = {a_clean.lower(), b_clean.lower()}
    chain = [
        {"noun": a_clean, "domains": sorted(_domains_for(a_clean)), "role": "Endpoint A"}
    ]
    end_node = {"noun": b_clean, "domains": sorted(_domains_for(b_clean)), "role": "Endpoint B"}

    nodes = [chain[0], end_node]
    for step_idx in range(1, max_depth + 1):
        next_nodes = [nodes[0]]
        for i in range(len(nodes) - 1):
            left = nodes[i]
            right = nodes[i + 1]
            mid = _find_midpoint(left["noun"], right["noun"], used)
            if mid:
                used.add(mid["noun"].lower())
                mid["role"] = f"Bisection Depth {step_idx}"
                next_nodes.append(mid)
            next_nodes.append(right)
        nodes = next_nodes

    return {
        "endpoint_a": a_clean,
        "endpoint_b": b_clean,
        "bisection_depth": max_depth,
        "step_count": len(nodes),
        "path": nodes
    }

STABILIZING_OPERATORS = {"BIND", "ENDURE", "CONTAIN"}
VOLATILE_DOMAINS = {
    "Chaos", "Risk", "Crisis", "Nature", "Ecology", "Technology",
    "Psychology", "Unconscious", "Mythology", "Emergence", "Evolution"
}


def detect_black_swan_fragility(profiles, primary_operator="FORGE", secondary_operator=""):
    """
    Black Swan / Inductive Fragility Detector: evaluates whether the active triad
    exhibits false inductive stability (high domain clustering under stabilizing operators)
    and identifies unrepresented volatile domains capable of asymmetric disruption
    (zero extra LLM calls).
    """
    load_taxonomy()
    p_op = (primary_operator or "FORGE").strip().upper()
    s_op = (secondary_operator or "").strip().upper()

    present_domains = set()
    bridge_count = 0
    for p in (profiles or [])[:3]:
        present_domains.update(p.get("domains", []))
        if p.get("is_bridge"):
            bridge_count += 1

    domain_span = len(present_domains)
    has_stabilizing_bias = p_op in STABILIZING_OPERATORS
    has_volatile_exposure = bool(present_domains & VOLATILE_DOMAINS)

    # Fragility is highest when the triad clusters in <= 2 domains under a stabilizing operator
    # with zero exposure to volatile/emergent domains
    score = 40
    if domain_span <= 2:
        score += 25
    elif domain_span == 3:
        score += 10
    else:
        score -= 10

    if has_stabilizing_bias:
        score += 20
    if not has_volatile_exposure:
        score += 12
    if bridge_count == 0:
        score += 8

    fragility_score = max(12, min(96, score))

    if fragility_score >= 72:
        profile_label = "High Inductive Fragility (Black Swan Vulnerable)"
    elif fragility_score >= 48:
        profile_label = "Moderate Asymmetric Exposure"
    else:
        profile_label = "Antifragile / Multi-Domain Hedged"

    # Surface 3 unrepresented volatile domains from the active taxonomy as blind-spot alerts
    available_volatile = sorted((_ALL_GROUPS & VOLATILE_DOMAINS) - present_domains)
    if not available_volatile:
        available_volatile = sorted(_ALL_GROUPS - present_domains)
    blind_spot_domains = available_volatile[:3]

    return {
        "fragility_score": fragility_score,
        "fragility_profile": profile_label,
        "domain_span": domain_span,
        "stabilizing_bias": has_stabilizing_bias,
        "volatile_exposure": has_volatile_exposure,
        "blind_spot_domains": blind_spot_domains,
        "warning_note": (
            f"Triad spans {domain_span} domain(s) under {p_op}"
            + (f" → {s_op}" if s_op else "")
            + (
                f"; unmodeled shocks from {', '.join(blind_spot_domains)} could invalidate linear extrapolations."
                if blind_spot_domains
                else "; broad multi-domain coverage buffers against single-axis shocks."
            )
        )
    }

OPERATOR_THRESHOLD_SHADOWS = {
    "FORGE": ("Hyper-Construction / Over-Engineering", "ERODE", "Unchecked accumulation collapses under its own structural weight."),
    "ERODE": ("Terminal Dissolution", "COLLIDE", "Total hollowing leaves zero buffer, turning gradual decay into sudden systemic rupture."),
    "BIND": ("Rigid Conformity / Lock-In", "CONTAIN", "Over-tightening cohesion eliminates adaptability and traps the triad in stasis."),
    "COLLIDE": ("Runaway Escalation", "ERODE", "Sustained friction beyond breaking threshold pulverizes all three anchors."),
    "TRANSMIT": ("Signal Saturation / Noise Flood", "CONTAIN", "Infinite amplification drowns meaning in noise, forcing emergency containment."),
    "CONTAIN": ("Brittle Over-Suppression", "COLLIDE", "Excessive constraint builds latent pressure until a single grain triggers rupture."),
    "METABOLIZE": ("Identity Dilution (Ship of Theseus)", "ERODE", "Continuous adaptation past threshold erases the core anchor's original identity."),
    "ENDURE": ("Ossified Inertia", "ERODE", "Refusal to adapt across shifting conditions turns durability into quiet obsolescence.")
}


def analyze_boundary_stress(profiles, primary_operator="FORGE", focal_star="", tension_data=None):
    """
    Sorites / Boundary Stress Lens: models what happens when the Focal Star or dominant
    Vertical Operator is scaled to an extreme limit condition, identifying the phase-transition
    threshold where a constructive force flips into its shadow operator (zero extra LLM calls).
    """
    p_op = (primary_operator or "FORGE").strip().upper()
    shadow_name, flip_op, failure_mode = OPERATOR_THRESHOLD_SHADOWS.get(
        p_op, OPERATOR_THRESHOLD_SHADOWS["FORGE"]
    )
    nouns = [p["noun"] for p in (profiles or [])[:3]]
    anchor = (focal_star or (nouns[0] if nouns else "Anchor")).strip()
    tension_score = (tension_data or {}).get("tension_score", 50)

    # Higher baseline tension lowers the Sorites tipping margin before phase transition
    tipping_margin = max(14, min(88, 100 - int(tension_score * 0.72)))
    sensitivity = (
        "Hair-Trigger (Low Sorites Margin)" if tipping_margin <= 35
        else ("Moderate Threshold Buffer" if tipping_margin <= 60 else "High Saturation Tolerance")
    )

    return {
        "focal_stress_node": anchor,
        "base_operator": p_op,
        "shadow_regime": shadow_name,
        "phase_flip_operator": flip_op,
        "tipping_margin_pct": tipping_margin,
        "sensitivity": sensitivity,
        "threshold_note": (
            f"Scaling '{anchor}' under {p_op} approaches a Sorites tipping point ({tipping_margin}% margin): "
            f"{failure_mode} (flips toward {flip_op})."
        )
    }    

def build_semantic_constellation(limit_nodes=24, limit_edges=36):
    """
    Semantic Constellation & Co-Occurrence Graph: mines the persistent interaction ledger
    to construct a weighted concept graph (nodes, co-occurrence edges, operator affinity,
    and unexplored 31-domain frontiers) with zero extra LLM calls.
    """
    load_taxonomy()
    ledger = get_ledger_data(limit=500)
    interactions = ledger.get("interactions", [])

    node_stats = {}
    edge_weights = defaultdict(lambda: {"weight": 0, "operators": defaultdict(int)})
    visited_domains = set()

    for run in interactions:
        triad = [
            (run.get("noun_1", "").strip(), run.get("domains_1", [])),
            (run.get("noun_2", "").strip(), run.get("domains_2", [])),
            (run.get("noun_3", "").strip(), run.get("domains_3", [])),
        ]
        p_op = (run.get("primary_operator") or "FORGE").strip().upper()

        clean_items = []
        for noun, doms in triad:
            if not noun:
                continue
            key = noun.lower()
            visited_domains.update(doms)
            if key not in node_stats:
                node_stats[key] = {
                    "id": key,
                    "label": noun,
                    "domains": list(doms),
                    "count": 0,
                    "operators": defaultdict(int),
                }
            node_stats[key]["count"] += 1
            node_stats[key]["operators"][p_op] += 1
            clean_items.append((key, noun))

        # Record undirected co-occurrence pairs (A-B, B-C, A-C)
        for i in range(len(clean_items)):
            for j in range(i + 1, len(clean_items)):
                k1, _ = clean_items[i]
                k2, _ = clean_items[j]
                if k1 == k2:
                    continue
                pair = tuple(sorted([k1, k2]))
                edge_weights[pair]["weight"] += 1
                edge_weights[pair]["operators"][p_op] += 1

    ranked_nodes = sorted(
        node_stats.values(),
        key=lambda n: (-n["count"], n["label"].lower())
    )[:limit_nodes]
    active_ids = {n["id"] for n in ranked_nodes}

    formatted_nodes = []
    for n in ranked_nodes:
        top_op = max(n["operators"].items(), key=lambda x: x[1])[0] if n["operators"] else "FORGE"
        formatted_nodes.append({
            "id": n["id"],
            "label": n["label"],
            "domains": n["domains"],
            "frequency": n["count"],
            "dominant_operator": top_op,
        })

    ranked_edges = []
    for (src, dst), meta in edge_weights.items():
        if src in active_ids and dst in active_ids:
            top_op = max(meta["operators"].items(), key=lambda x: x[1])[0] if meta["operators"] else "FORGE"
            ranked_edges.append({
                "source": src,
                "target": dst,
                "weight": meta["weight"],
                "dominant_operator": top_op,
            })
    ranked_edges.sort(key=lambda e: (-e["weight"], e["source"], e["target"]))

    unexplored_domains = sorted(_ALL_GROUPS - visited_domains)

    return {
        "total_runs_indexed": len(interactions),
        "unique_concepts_seen": len(node_stats),
        "visited_domain_count": len(visited_domains),
        "total_domain_count": len(_ALL_GROUPS),
        "unexplored_domains": unexplored_domains[:10],
        "nodes": formatted_nodes,
        "edges": ranked_edges[:limit_edges],
    } 

def audit_stream_chain_identity(triad_sequence):
    """
    Chain Identity Auditor (Ship of Theseus): evaluates a chronological sequence of
    rolling Stream Mode triads [[w1, w2, w3], ...] to measure cumulative concept replacement,
    31-domain continuity, and the exact step where original anchor identity flips (zero LLM calls).
    """
    load_taxonomy()
    cleaned_steps = []
    for step in (triad_sequence or []):
        if isinstance(step, dict):
            words = [str(step.get(k) or "").strip() for k in ("w1", "w2", "w3", "noun_1", "noun_2", "noun_3") if step.get(k)]
        elif isinstance(step, (list, tuple)):
            words = [str(w).strip() for w in step if str(w).strip()]
        else:
            words = []
        if len(words) >= 3:
            cleaned_steps.append(words[:3])

    if not cleaned_steps:
        return {
            "step_count": 0,
            "identity_status": "Empty Chain",
            "anchor_retention_pct": 100.0,
            "domain_continuity_pct": 100.0,
            "theseus_turnover_step": None,
            "steps": []
        }

    def _step_domains(words):
        doms = set()
        for w in words:
            k = w.lower()
            if k in _NOUN_TO_GROUPS:
                doms.update(_NOUN_TO_GROUPS[k])
            else:
                doms.update(_classify_unknown_noun(w))
        return doms

    origin_words = {w.lower() for w in cleaned_steps[0]}
    origin_domains = _step_domains(cleaned_steps[0])
    theseus_step = None
    step_audits = []

    for idx, words in enumerate(cleaned_steps, start=1):
        curr_words = {w.lower() for w in words}
        curr_domains = _step_domains(words)

        retained_nouns = sorted(origin_words & curr_words)
        noun_retention = round((len(retained_nouns) / max(1, len(origin_words))) * 100, 1)

        shared_doms = sorted(origin_domains & curr_domains)
        union_doms = origin_domains | curr_domains
        domain_continuity = round((len(shared_doms) / max(1, len(union_doms))) * 100, 1)

        if idx > 1 and len(retained_nouns) == 0 and theseus_step is None:
            theseus_step = idx

        step_audits.append({
            "step": idx,
            "triad": words,
            "retained_origin_nouns": retained_nouns,
            "anchor_retention_pct": noun_retention,
            "domain_continuity_pct": domain_continuity,
            "shared_origin_domains": shared_doms
        })

    final = step_audits[-1]
    if final["anchor_retention_pct"] == 0.0 and final["domain_continuity_pct"] >= 35.0:
        status = "Ship of Theseus (100% Concept Turnover, Domain Lineage Preserved)"
    elif final["anchor_retention_pct"] == 0.0:
        status = "Total Metamorphosis (New Concepts & New Domains)"
    elif final["anchor_retention_pct"] >= 66.7:
        status = "Anchored Variation (Core Identity Intact)"
    else:
        status = "Gradual Drift (Partial Anchor Continuity)"

    return {
        "step_count": len(step_audits),
        "origin_triad": cleaned_steps[0],
        "latest_triad": cleaned_steps[-1],
        "identity_status": status,
        "anchor_retention_pct": final["anchor_retention_pct"],
        "domain_continuity_pct": final["domain_continuity_pct"],
        "theseus_turnover_step": theseus_step,
        "steps": step_audits
    }   

DOMAIN_VALUE_POLES = {
    "Economics": "Efficiency & Allocation",
    "Finance": "Efficiency & Allocation",
    "Technology": "Optimization & Capability",
    "Science": "Empirical Truth & Precision",
    "Governance": "Order & Legitimacy",
    "Law": "Justice & Procedural Fairness",
    "Politics": "Power & Collective Agency",
    "Culture": "Meaning & Shared Identity",
    "Religion": "Sacredness & Transcendence",
    "Spirituality": "Sacredness & Transcendence",
    "Ethics": "Moral Duty & Good",
    "Psychology": "Inner Autonomy & Flourishing",
    "Emotion": "Empathy & Lived Resonance",
    "Nature": "Ecological Stewardship",
    "Ecology": "Ecological Stewardship",
    "Art": "Aesthetic Expression",
    "History": "Continuity & Memory",
    "Society": "Solidarity & Belonging",
}

OPERATOR_AXIOLOGY_STANCE = {
    "FORGE": "Constructive Pluralism (synthesizes competing goods into a new norm)",
    "ERODE": "Critical Deconstruction (exposes hidden costs inside inherited values)",
    "BIND": "Communitarian Integration (subordinates isolated claims to mutual obligation)",
    "COLLIDE": "Tragic Value Conflict (forces an irreducible choice between rival goods)",
    "TRANSMIT": "Universalizing Diffusion (extends local value claims across wider spheres)",
    "CONTAIN": "Deontological Boundary (protects core dignity against instrumental overreach)",
    "METABOLIZE": "Pragmatic Evolution (re-interprets legacy values to fit new realities)",
    "ENDURE": "Virtue Conservation (preserves foundational anchors across shifting regimes)"
}


def triangulate_axiology(profiles, primary_operator="FORGE"):
    """
    Axiology & Value-System Triangulator: maps the triad's 31-domain Kumu coordinates
    and primary Vertical Operator onto competing ethical/value poles to reveal the
    underlying normative tension (zero extra LLM calls).
    """
    p_op = (primary_operator or "FORGE").strip().upper()
    stance = OPERATOR_AXIOLOGY_STANCE.get(p_op, OPERATOR_AXIOLOGY_STANCE["FORGE"])

    concept_values = []
    distinct_poles = []
    for p in (profiles or [])[:3]:
        noun = p["noun"]
        doms = p.get("domains", [])
        mapped_pole = "General Human Flourishing"
        for d in doms:
            if d in DOMAIN_VALUE_POLES:
                mapped_pole = DOMAIN_VALUE_POLES[d]
                break
        if mapped_pole not in distinct_poles:
            distinct_poles.append(mapped_pole)
        concept_values.append({
            "noun": noun,
            "domains": doms,
            "value_pole": mapped_pole
        })

    if len(distinct_poles) >= 3:
        conflict_axis = f"{distinct_poles[0]}  ⇄  {distinct_poles[1]}  ⇄  {distinct_poles[2]}"
        tension_level = "Tri-Polar Value Tradeoff"
    elif len(distinct_poles) == 2:
        conflict_axis = f"{distinct_poles[0]}  ⇄  {distinct_poles[1]}"
        tension_level = "Dual-Pole Ethical Tension"
    else:
        conflict_axis = distinct_poles[0] if distinct_poles else "Unified Value Frame"
        tension_level = "Mono-Axiological Alignment"

    return {
        "tension_level": tension_level,
        "conflict_axis": conflict_axis,
        "operator_stance": stance,
        "distinct_value_poles": distinct_poles,
        "concept_values": concept_values
    }    

SYMBOLIC_ABSTRACT_DOMAINS = {
    "Technology", "Science", "Mathematics", "Logic", "Language",
    "Economics", "Finance", "Law", "Governance", "Systems"
}
EMBODIED_LIVED_DOMAINS = {
    "Body", "Emotion", "Nature", "Ecology", "Family",
    "Ritual", "Art", "Mythology", "Spirituality", "Experience"
}


def evaluate_epistemic_turing_mirror(profiles, funnel_mode="triangulation", primary_operator="FORGE"):
    """
    Epistemic Turing Mirror: measures the balance between formal/symbolic abstraction
    and embodied/lived-experience grounding across the triad, scoring epistemic originality
    and whether the synthesis escapes purely algorithmic cliché (zero extra LLM calls).
    """
    p_op = (primary_operator or "FORGE").strip().upper()
    symbolic_hits = 0
    embodied_hits = 0
    novel_candidates = 0
    unique_domains = set()

    for p in (profiles or [])[:3]:
        doms = set(p.get("domains", []))
        unique_domains.update(doms)
        if doms & SYMBOLIC_ABSTRACT_DOMAINS:
            symbolic_hits += 1
        if doms & EMBODIED_LIVED_DOMAINS:
            embodied_hits += 1
        if p.get("source") == "dynamic_candidate":
            novel_candidates += 1

    # Originality rises when concepts bridge orthogonal domains, introduce out-of-map terms,
    # or blend symbolic and embodied registers
    originality_score = 45 + (len(unique_domains) * 9) + (novel_candidates * 8)
    if symbolic_hits > 0 and embodied_hits > 0:
        originality_score += 12
    originality_score = max(20, min(98, originality_score))

    if symbolic_hits > 0 and embodied_hits > 0:
        epistemic_mode = "Embodied-Symbolic Bridge"
        mirror_verdict = (
            "Combines formal structural abstraction with lived human texture—resistant to "
            "surface-level statistical paraphrase."
        )
    elif symbolic_hits >= 2 and embodied_hits == 0:
        epistemic_mode = "Purely Symbolic / Chinese-Room Risk"
        mirror_verdict = (
            "Operates entirely inside formal/institutional syntax; ground the synthesis in a "
            "concrete human stake to avoid sterile abstraction."
        )
    elif embodied_hits >= 2 and symbolic_hits == 0:
        epistemic_mode = "Deeply Embodied / Phenomenological"
        mirror_verdict = (
            "Rooted directly in lived human experience; pairing with a structural anchor sharpens "
            "its explanatory leverage."
        )
    else:
        epistemic_mode = "Balanced Epistemic Frame"
        mirror_verdict = (
            f"Operates in {funnel_mode} mode under {p_op} with balanced conceptual distance."
        )

    return {
        "epistemic_mode": epistemic_mode,
        "originality_score": originality_score,
        "symbolic_count": symbolic_hits,
        "embodied_count": embodied_hits,
        "out_of_taxonomy_terms": novel_candidates,
        "mirror_verdict": mirror_verdict
    }    
# ==============================================================================
# WAVE 2 — MODULE 28: TYPED "TRAPDOOR" NAVIGATION
# ==============================================================================
def generate_typed_trapdoors(words, primary_operator="FORGE", secondary_operator="BIND"):
    """
    Produces four typed rabbit-hole escape hatches from an active triad:
      1. ZOOM_IN: Granularity shift into an atomic sub-mechanism or substrate
      2. SELF_APPLY: Recursive loop where the triad's primary operator governs itself
      3. INVERT: Counterexample / shadow triad that breaks the current equilibrium
      4. STRUCTURAL_TWIN: Isomorphic triad in a distant domain with matching dynamics
    """
    w1, w2, w3 = [str(w).strip() for w in words[:3]]
    profiles = lookup_nouns([w1, w2, w3])
    tension = compute_triad_tension(profiles)
    paradox = detect_triad_paradox(profiles)

    active_domains = set()
    for p in profiles:
        active_domains.update(p.get("domains", []))

    op_upper = (primary_operator or "FORGE").upper()

    # 1. Zoom In (granularity shift on highest-tension or focal corner)
    zoom_Map = {
        "FORGE": f"substrate of {w1}",
        "ERODE": f"fracture line in {w1}",
        "BIND": f"interface between {w1} and {w2}",
        "COLLIDE": f"threshold of {w1}",
        "TRANSMIT": f"signal carrier of {w1}",
        "CONTAIN": f"boundary of {w1}",
        "METABOLIZE": f"feedback loop in {w1}",
        "ENDURE": f"invariant core of {w1}",
    }
    zoom_candidate = zoom_Map.get(op_upper, f"micro-structure of {w1}")

    # 2. Self-Apply (recursive operator self-reference)
    self_apply_map = {
        "FORGE": f"self-forging {w2}",
        "ERODE": f"erosion of {op_upper.lower()}",
        "BIND": f"binding the binder ({w2})",
        "COLLIDE": f"meta-collision of {w3}",
        "TRANSMIT": f"medium observing {w1}",
        "CONTAIN": f"containment of {w3}",
        "METABOLIZE": f"auto-catalysis of {w2}",
        "ENDURE": f"persistence of {w3}",
    }
    self_candidate = self_apply_map.get(op_upper, f"{w2} applied to itself")

    # 3. Invert (shadow / counterexample corner)
    inversion_pairs = {
        "FORGE": ("dissolution", "unmaking"),
        "ERODE": ("crystallization", "permanence"),
        "BIND": ("sovereignty", "decoupling"),
        "COLLIDE": ("resonance", "consensus"),
        "TRANSMIT": ("opacity", "silence"),
        "CONTAIN": ("overflow", "leakage"),
        "METABOLIZE": ("stasis", "indigestion"),
        "ENDURE": ("ephemerality", "obsolescence"),
    }
    inv_word, inv_alt = inversion_pairs.get(op_upper, ("counterexample", "anomaly"))
    invert_candidate = inv_word if inv_word.lower() not in {w1.lower(), w2.lower(), w3.lower()} else inv_alt

    # 4. Structural Twin (distant unvisited domain anchor)
    twin_catalog = [
        ("quorum sensing", "Ecology", "BIND", "Collective threshold decision without central authority"),
        ("Byzantine consensus", "Technology", "TRANSMIT", "Agreement across unreliable or adversarial messengers"),
        ("Gödelian incompleteness", "Math", "COLLIDE", "A formal system encountering truths it cannot prove from within"),
        ("mycorrhizal network", "Plants", "TRANSMIT", "Decentralized nutrient and warning exchange across distinct organisms"),
        ("Ship of Theseus", "Philosophy", "METABOLIZE", "Continuous component replacement while preserving macro-identity"),
        ("phase transition", "Science", "FORGE", "Microscopic accumulation triggering a sudden macroscopic state shift"),
        ("double-entry ledger", "Economics", "CONTAIN", "Symmetric conservation of value across opposing accounts"),
        ("stigmergy", "General", "ENDURE", "Indirect coordination through traces left in a shared environment"),
    ]

    chosen_twin = twin_catalog[0]
    for candidate, dom, twin_op, mech in twin_catalog:
        if dom not in active_domains and candidate.lower() not in {w1.lower(), w2.lower(), w3.lower()}:
            chosen_twin = (candidate, dom, twin_op, mech)
            break

    twin_word, twin_dom, _, twin_mech = chosen_twin

    return {
        "source_triad": [w1, w2, w3],
        "primary_operator": op_upper,
        "secondary_operator": (secondary_operator or "BIND").upper(),
        "tension_score": tension.get("tension_score", 50),
        "has_paradox": paradox.get("has_paradox", False),
        "trapdoors": [
            {
                "type": "ZOOM_IN",
                "label": "Zoom In",
                "badge_color": "#2a9d8f",
                "trigger_prompt": "Granularity shift: inspect the underlying substrate",
                "next_triad": [w1, zoom_candidate, w3],
                "target_concept": zoom_candidate,
            },
            {
                "type": "SELF_APPLY",
                "label": "Self-Apply",
                "badge_color": "#e9c46a",
                "trigger_prompt": f"Recursive loop: what happens when {op_upper} governs itself?",
                "next_triad": [w2, self_candidate, w3],
                "target_concept": self_candidate,
            },
            {
                "type": "INVERT",
                "label": "Invert",
                "badge_color": "#e76f51",
                "trigger_prompt": "Counterexample: introduce the shadow corner that breaks equilibrium",
                "next_triad": [w1, invert_candidate, w3],
                "target_concept": invert_candidate,
            },
            {
                "type": "STRUCTURAL_TWIN",
                "label": "Structural Twin",
                "badge_color": "#8ab17d",
                "trigger_prompt": f"Isomorphic jump ({twin_dom}): {twin_mech}",
                "next_triad": [twin_word, w2, w3],
                "target_concept": twin_word,
                "target_domain": twin_dom,
            },
        ],
    }


# ==============================================================================
# WAVE 2 — MODULE 30: CROSS-DOMAIN ISOMORPHISM ENGINE
# ==============================================================================
def find_cross_domain_isomorphism(words, primary_operator="FORGE", secondary_operator="BIND"):
    """
    Matches the active triad's Vertical Operator signature and structural tension
    against an isomorphic triad in a distant domain, highlighting the shared mechanism.
    """
    w1, w2, w3 = [str(w).strip() for w in words[:3]]
    profiles = lookup_nouns([w1, w2, w3])
    tension = compute_triad_tension(profiles)

    source_domains = []
    for p in profiles:
        for d in p.get("domains", []):
            if d not in source_domains:
                source_domains.append(d)

    op_upper = (primary_operator or "FORGE").upper()

    isomorphism_library = {
        "FORGE": {
            "twin_domain": "Science",
            "twin_triad": ["supercooled water", "nucleation seed", "crystallization"],
            "shared_mechanism": "Latent potential energy collapses into durable structure the instant a catalytic third element enters.",
            "mapping": [
                {"source": w1, "twin": "supercooled water", "role": "High-potential substrate"},
                {"source": w2, "twin": "nucleation seed", "role": "Catalytic structural template"},
                {"source": w3, "twin": "crystallization", "role": "Emergent phase-locked order"},
            ],
        },
        "ERODE": {
            "twin_domain": "History",
            "twin_triad": ["imperial currency", "debasement", "institutional trust"],
            "shared_mechanism": "Gradual, almost imperceptible dilution of an anchor eventually triggers nonlinear collapse.",
            "mapping": [
                {"source": w1, "twin": "imperial currency", "role": "Legacy medium of legitimacy"},
                {"source": w2, "twin": "debasement", "role": "Incremental structural thinning"},
                {"source": w3, "twin": "institutional trust", "role": "Macro-level cohesion at risk"},
            ],
        },
        "BIND": {
            "twin_domain": "Ecology",
            "twin_triad": ["autoinducer signal", "bacterial colony", "quorum sensing"],
            "shared_mechanism": "Decentralized agents coordinate a unified state switch without a central commander.",
            "mapping": [
                {"source": w1, "twin": "autoinducer signal", "role": "Local state broadcast"},
                {"source": w2, "twin": "bacterial colony", "role": "Distributed peer network"},
                {"source": w3, "twin": "quorum sensing", "role": "Threshold-triggered collective action"},
            ],
        },
        "COLLIDE": {
            "twin_domain": "Math",
            "twin_triad": ["formal axioms", "self-reference", "Gödelian incompleteness"],
            "shared_mechanism": "Two internally consistent imperatives intersect and expose a boundary neither can resolve alone.",
            "mapping": [
                {"source": w1, "twin": "formal axioms", "role": "Primary rule system"},
                {"source": w2, "twin": "self-reference", "role": "Adversarial stress test"},
                {"source": w3, "twin": "Gödelian incompleteness", "role": "Irreducible frontier"},
            ],
        },
        "TRANSMIT": {
            "twin_domain": "Technology",
            "twin_triad": ["untrusted nodes", "cryptographic proof", "Byzantine consensus"],
            "shared_mechanism": "Reliable shared reality is distilled across noisy, decentralized, or partially adversarial channels.",
            "mapping": [
                {"source": w1, "twin": "untrusted nodes", "role": "Distributed vantage points"},
                {"source": w2, "twin": "cryptographic proof", "role": "Verification lens"},
                {"source": w3, "twin": "Byzantine consensus", "role": "Convergent view of reality"},
            ],
        },
        "CONTAIN": {
            "twin_domain": "Economics",
            "twin_triad": ["credit", "debit", "double-entry ledger"],
            "shared_mechanism": "Every asymmetric shock on one side is bounded and accounted for by an equal invariant on the other.",
            "mapping": [
                {"source": w1, "twin": "credit", "role": "Expansive force"},
                {"source": w2, "twin": "debit", "role": "Counterbalancing constraint"},
                {"source": w3, "twin": "double-entry ledger", "role": "Closed conservation frame"},
            ],
        },
        "METABOLIZE": {
            "twin_domain": "Philosophy",
            "twin_triad": ["wooden planks", "continuous repair", "Ship of Theseus"],
            "shared_mechanism": "Every internal constituent is replaced over time while relational pattern preserves continuous identity.",
            "mapping": [
                {"source": w1, "twin": "wooden planks", "role": "Replaceable material parts"},
                {"source": w2, "twin": "continuous repair", "role": "Ongoing turnover process"},
                {"source": w3, "twin": "Ship of Theseus", "role": "Persistent structural identity"},
            ],
        },
        "ENDURE": {
            "twin_domain": "Biology",
            "twin_triad": ["pheromone trail", "foraging ants", "stigmergy"],
            "shared_mechanism": "Memory is externalized into the environment itself so future actors inherit structure without direct contact.",
            "mapping": [
                {"source": w1, "twin": "pheromone trail", "role": "Durable environmental trace"},
                {"source": w2, "twin": "foraging ants", "role": "Transient sequential agents"},
                {"source": w3, "twin": "stigmergy", "role": "Self-reinforcing collective memory"},
            ],
        },
    }

    match = isomorphism_library.get(op_upper, isomorphism_library["TRANSMIT"])

    return {
        "source_triad": [w1, w2, w3],
        "source_domains": source_domains or ["General"],
        "operator_signature": f"{op_upper} -> {(secondary_operator or 'BIND').upper()}",
        "tension_score": tension.get("tension_score", 50),
        "isomorphic_domain": match["twin_domain"],
        "isomorphic_triad": match["twin_triad"],
        "shared_mechanism": match["shared_mechanism"],
        "structural_mapping": match["mapping"],
    }
    # ==============================================================================
# WAVE 2 — MODULE 29: EPISTEMIC DESCENT TRACKER (L0 -> L3)
# ==============================================================================
def classify_epistemic_depth(words, step_index=0, chain_history=None):
    """
    Classifies a triad's epistemic depth along a 4-tier rabbit-hole descent:
      - L0: Intuitive Premise (low tension, stable everyday framing)
      - L1: Edge Case (elevated tension or cross-domain friction)
      - L2: Frame Break (paradox detected, register drift, or operator inversion)
      - L3: Open Frontier (deep recursion, multi-step descent, or Black Swan frontier)
    """
    w1, w2, w3 = [str(w).strip() for w in words[:3]]
    profiles = lookup_nouns([w1, w2, w3])
    tension = compute_triad_tension(profiles)
    paradox = detect_triad_paradox(profiles)

    t_score = tension.get("tension_score", 50)
    has_paradox = paradox.get("has_paradox", False)
    history = chain_history or []
    depth_steps = max(int(step_index), len(history))

    meta_tokens = {"self", "meta", "paradox", "incompleteness", "infinity", "nothingness", "reality", "consciousness", "observer", "axiom"}
    lower_words = {w.lower() for w in [w1, w2, w3]}
    has_meta_signal = any(tok in w for w in lower_words for tok in meta_tokens)

    if depth_steps >= 3 or (has_paradox and has_meta_signal) or t_score >= 82:
        level = "L3"
        label = "Open Frontier"
        diagnostic = "Everyday axioms no longer bind the triad; operating in ungrounded or self-referential territory."
        intuition_status = "Transcended"
    elif has_paradox or depth_steps == 2 or t_score >= 68:
        level = "L2"
        label = "Frame Break"
        diagnostic = "Internal contradiction or cross-domain collision broke the initial framing."
        intuition_status = "Broken"
    elif depth_steps == 1 or t_score >= 52:
        level = "L1"
        label = "Edge Case"
        diagnostic = "Intuitive premise holds locally, but boundary stress is surfacing anomalies."
        intuition_status = "Strained"
    else:
        level = "L0"
        label = "Intuitive Premise"
        diagnostic = "Grounded baseline triad with cohesive domain alignment."
        intuition_status = "Intact"

    return {
        "triad": [w1, w2, w3],
        "depth_level": level,
        "depth_label": label,
        "step_index": depth_steps,
        "intuition_status": intuition_status,
        "tension_score": t_score,
        "has_paradox": has_paradox,
        "diagnostic": diagnostic,
        "breadcrumbs": [
            {"level": "L0", "name": "Intuitive Premise", "active": level == "L0"},
            {"level": "L1", "name": "Edge Case", "active": level == "L1"},
            {"level": "L2", "name": "Frame Break", "active": level == "L2"},
            {"level": "L3", "name": "Open Frontier", "active": level == "L3"},
        ],
    }


# ==============================================================================
# WAVE 2 — MODULE 32: MÜNCHHAUSEN JUSTIFICATION GRAPH
# ==============================================================================
def audit_munchhausen_graph(chain):
    """
    Audits a sequence of triads (Münchhausen Trilemma health check) and tags
    each step as:
      - AXIOM: Terminal grounding anchor (dogmatic stop / foundational premise)
      - CIRCULAR: Loop detected where an earlier concept re-enters to justify itself
      - REGRESS: Ungrounded chain descending further without terminal stabilization
    """
    if not chain or not isinstance(chain, list):
        return {"error": "Provide a non-empty list of triads."}

    seen_concepts = {}
    annotated_nodes = []
    counts = {"AXIOM": 0, "CIRCULAR": 0, "REGRESS": 0}

    for idx, raw_triad in enumerate(chain):
        words = [str(w).strip() for w in raw_triad[:3] if str(w).strip()]
        if len(words) != 3:
            continue

        profiles = lookup_nouns(words)
        tension = compute_triad_tension(profiles)
        paradox = detect_triad_paradox(profiles)
        t_score = tension.get("tension_score", 50)

        repeated_from = None
        for w in words:
            w_key = w.lower()
            if w_key in seen_concepts and (idx - seen_concepts[w_key]) >= 2:
                repeated_from = {"concept": w, "origin_step": seen_concepts[w_key] + 1}
                break

        for w in words:
            w_key = w.lower()
            if w_key not in seen_concepts:
                seen_concepts[w_key] = idx

        if repeated_from:
            tag = "CIRCULAR"
            reason = f"'{repeated_from['concept']}' re-enters from Step {repeated_from['origin_step']}, closing a self-justifying loop."
        elif idx == 0 or (t_score < 55 and not paradox.get("has_paradox")):
            tag = "AXIOM"
            reason = "Low-tension foundational anchor accepted as a stabilizing premise."
        else:
            tag = "REGRESS"
            reason = f"Tension ({t_score}) remains unresolved; requires an external grounding anchor."

        counts[tag] += 1
        annotated_nodes.append({
            "step": idx + 1,
            "triad": words,
            "tag": tag,
            "tension_score": t_score,
            "reason": reason,
        })

    total = len(annotated_nodes)
    if counts["CIRCULAR"] > 0 and counts["REGRESS"] > 0:
        trilemma_verdict = "Tangled Trilemma (Both Circularity and Infinite Regress Active)"
    elif counts["CIRCULAR"] > 0:
        trilemma_verdict = "Circular Coherence Loop Detected"
    elif counts["REGRESS"] >= 2:
        trilemma_verdict = "Unbounded Epistemic Regress (Needs Axiom Anchor)"
    else:
        trilemma_verdict = "Axiomatically Grounded Chain"

    return {
        "total_steps": total,
        "trilemma_verdict": trilemma_verdict,
        "tag_counts": counts,
        "nodes": annotated_nodes,
    }
    # ==============================================================================
# WAVE 2 — MODULE 31: BOUNDARY DISSOLUTION MICRO-SANDBOX
# ==============================================================================
def simulate_boundary_dissolution(words, parameter_pct=50, archetype=None):
    """
    Simulates a continuous boundary-dissolution slider (0% -> 100%) on a triad:
      - Theseus Plank Replacement (identity vs. material turnover)
      - Sorites Heap Removal (macro-category vs. atomic subtraction)
      - Fractal Coastline Ruler (scale granularity vs. measured perimeter)
    Returns live metrics at `parameter_pct` plus a full 0-100% curve so the UI
    can scrub instantaneously or lock a user threshold ("Draw the Line").
    """
    w1, w2, w3 = [str(w).strip() for w in words[:3]]
    profiles = lookup_nouns([w1, w2, w3])
    tension = compute_triad_tension(profiles)
    t_score = tension.get("tension_score", 50)

    pct = max(0, min(100, int(parameter_pct)))

    joined = f"{w1} {w2} {w3}".lower()
    if not archetype:
        if any(k in joined for k in ["ship", "theseus", "identity", "self", "memory", "institution"]):
            archetype = "THESEUS_PLANK"
        elif any(k in joined for k in ["coast", "fractal", "scale", "zoom", "map", "dimension", "reality"]):
            archetype = "FRACTAL_RULER"
        else:
            archetype = "SORITES_HEAP"

    archetype_meta = {
        "THESEUS_PLANK": {
            "title": "Ship of Theseus Plank Replacement",
            "slider_label": "Original Components Replaced (%)",
            "left_anchor": f"100% Original {w1}",
            "right_anchor": f"100% Replaced via {w2}",
            "critical_zone": [45, 65],
        },
        "SORITES_HEAP": {
            "title": "Sorites Heap Threshold",
            "slider_label": "Constituent Elements Stripped (%)",
            "left_anchor": f"Intact {w1}",
            "right_anchor": f"Dissolved into {w3}",
            "critical_zone": [40, 60],
        },
        "FRACTAL_RULER": {
            "title": "Fractal Coastline Ruler Scale",
            "slider_label": "Observation Resolution / Zoom (%)",
            "left_anchor": f"Macro Horizon ({w1})",
            "right_anchor": f"Infinite Micro-Detail ({w3})",
            "critical_zone": [50, 75],
        },
    }
    meta = archetype_meta.get(archetype, archetype_meta["SORITES_HEAP"])

    inflection = 50 + ((t_score - 50) * 0.2)
    delta = (pct - inflection) / 12.0
    emergence = round(100.0 / (1.0 + (2.718281828 ** (-delta))), 1)
    identity_retention = round(100.0 - emergence, 1)
    ambiguity = round(100.0 - abs(identity_retention - emergence), 1)

    if ambiguity >= 70:
        phase_state = "PARADOX ZONE (Boundary Dissolved)"
    elif identity_retention > emergence:
        phase_state = f"Anchored in '{w1}' (Original Frame Holds)"
    else:
        phase_state = f"Tipped into '{w3}' (Emergent Frame Dominates)"

    return {
        "triad": [w1, w2, w3],
        "archetype": archetype,
        "title": meta["title"],
        "slider_label": meta["slider_label"],
        "left_anchor": meta["left_anchor"],
        "right_anchor": meta["right_anchor"],
        "critical_zone": meta["critical_zone"],
        "parameter_pct": pct,
        "identity_retention": identity_retention,
        "emergence": emergence,
        "boundary_ambiguity": ambiguity,
        "phase_state": phase_state,
        "suggested_threshold_pct": round(inflection),
    }
# ==============================================================================
# WAVE 3 — MODULE 33: SEMANTIC WORMHOLE NAVIGATION
# ==============================================================================
def compute_semantic_wormhole(words, primary_operator="FORGE", fold_rigor=0.75):
    """
    Folds the 32-signature semantic manifold to bridge a source triad directly to a
    distant cross-domain triad sharing the same invariant operator-and-bit throat,
    returning throat stability, manifold compression, and re-entry tax.
    """
    w1, w2, w3 = [str(w).strip() for w in words[:3]]
    profiles = lookup_nouns([w1, w2, w3])
    tension = compute_triad_tension(profiles)
    t_score = tension.get("tension_score", 50)

    rigor = max(0.1, min(1.0, float(fold_rigor)))

    # Collect source domains & signature fingerprints
    source_domains = []
    source_sigs = []
    for p in profiles:
        if isinstance(p, dict):
            dom = p.get("domain") or p.get("category") or "General"
            source_domains.append(str(dom))
            sig = p.get("signature") or p.get("binary_signature") or ""
            if sig:
                source_sigs.append(str(sig))

    op = (primary_operator or "FORGE").upper()

    # Curated distant manifold destinations indexed by invariant operator throat
    wormhole_destinations = {
        "FORGE": {
            "exit_triad": ["mycelial network", "anastomosis", "forest resilience"],
            "exit_domain": "Mycology & Complex Ecology",
            "throat_invariant": "Distributed fusion under localized structural stress",
            "surface_hops": 14,
        },
        "ERODE": {
            "exit_triad": ["glacial moraine", "isostatic rebound", "bedrock memory"],
            "exit_domain": "Geomorphology",
            "throat_invariant": "Slow subtraction revealing latent underlying geometry",
            "surface_hops": 16,
        },
        "COLLIDE": {
            "exit_triad": ["acoustic cavitation", "sonoluminescence", "photon burst"],
            "exit_domain": "Fluid Dynamics & Photonics",
            "throat_invariant": "Violent boundary implosion converting pressure into light",
            "surface_hops": 18,
        },
        "BIND": {
            "exit_triad": ["Byzantine quorum", "cryptographic consensus", "ledger finality"],
            "exit_domain": "Distributed Systems",
            "throat_invariant": "Trust forged across adversarial or noisy nodes",
            "surface_hops": 13,
        },
        "DIFFUSE": {
            "exit_triad": ["chiral chromatography", "enantiomer drift", "spectral band"],
            "exit_domain": "Analytical Chemistry",
            "throat_invariant": "Subtle structural divergence amplified across a gradient",
            "surface_hops": 15,
        },
        "CONTAIN": {
            "exit_triad": ["tokamak magnetic bottle", "plasma confinement", "breakeven threshold"],
            "exit_domain": "Plasma Physics",
            "throat_invariant": "High-energy instability stabilized without physical contact",
            "surface_hops": 17,
        },
        "TRANSMUTE": {
            "exit_triad": ["epigenetic methylation", "chromatin remodeling", "phenotype shift"],
            "exit_domain": "Molecular Biology",
            "throat_invariant": "Same underlying code expressed under a new regulatory regime",
            "surface_hops": 15,
        },
        "ASCEND": {
            "exit_triad": ["renormalization group", "scale invariance", "critical exponent"],
            "exit_domain": "Statistical Mechanics",
            "throat_invariant": "Micro-details wash out as macroscopic universality emerges",
            "surface_hops": 19,
        },
    }

    dest = wormhole_destinations.get(op, wormhole_destinations["FORGE"])

    # Resolution-vs-Reach trade-off: wider reach increases re-entry tax
    manifold_compression_pct = round(min(96.0, 58.0 + (t_score * 0.25) + (rigor * 14.0)), 1)
    throat_stability = round(max(42.0, min(99.0, 88.0 - abs(t_score - 65) * 0.35 + (rigor * 8.0))), 1)
    reentry_tax_pct = round(max(8.0, min(64.0, (dest["surface_hops"] * 2.1) * (1.15 - rigor * 0.4))), 1)

    return {
        "entry_triad": [w1, w2, w3],
        "entry_domains": list(dict.fromkeys(source_domains)) or ["General"],
        "exit_triad": dest["exit_triad"],
        "exit_domain": dest["exit_domain"],
        "operator_throat": op,
        "throat_invariant": dest["throat_invariant"],
        "surface_hops_bypassed": dest["surface_hops"],
        "manifold_compression_pct": manifold_compression_pct,
        "throat_stability_pct": throat_stability,
        "reentry_tax_pct": reentry_tax_pct,
        "fold_rigor": rigor,
        "warning": (
            "High re-entry tax: surface nuances from the entry domain do not transfer linearly."
            if reentry_tax_pct >= 28.0
            else "Low re-entry tax: structural alignment holds cleanly across the throat."
        ),
    }
