import openai
import os
import json
import base64
import textwrap
import requests
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import urlencode
from flask import Flask, request, jsonify, make_response, render_template, Response, send_file
from flask_cors import CORS
from dotenv import load_dotenv

try:
    from PIL import Image, ImageDraw, ImageFont
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# 1. IMPORT YOUR ENGINES
from context_engine import run_clarity_funnel
from radiant_clarity_engine import (
    run_radiance_engine,
    get_signature_for_operator,
    build_radiance_image_prompt,
    build_radiance_variation_matrix,
    decode_radiance_symbolism,
)
from taxonomy_engine import (
    export_ledger_csv,
    get_ledger_data,
    suggest_triad_neighbors,
    recommend_bridge_catalysts,
    lookup_nouns,
    simulate_operator_counterfactual,
    solve_missing_triad_corner,
    bisect_triad_edge,
    build_semantic_constellation,
    audit_stream_chain_identity,
    compute_triad_tension,
    detect_triad_paradox,
    compute_triad_equilibrium,
    detect_black_swan_fragility,
    triangulate_axiology,
    generate_typed_trapdoors,
    find_cross_domain_isomorphism,
    classify_epistemic_depth,
    audit_munchhausen_graph,
    simulate_boundary_dissolution,
    compute_semantic_wormhole,
)

# 2. INITIALIZE APP & LOAD API KEY
app = Flask(__name__, static_folder='static', template_folder='templates')
load_dotenv()
openai.api_key = os.environ.get("OPENAI_API_KEY")

BSKY_XRPC = "https://" + "bsky.social/xrpc"

# 3. SECURITY (CORS)
CORS(app, resources={r"/*": {"origins": "*"}})

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type,Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET,PUT,POST,DELETE,OPTIONS"
    return response

print("🚀 Flask app starting with Logic Funnel engine...", flush=True)


def _lookup_triad_record(w1, w2, w3):
    """Finds a matching triad in the persistent ledger if available."""
    if not (w1 and w2 and w3):
        return None
    try:
        ledger = get_ledger_data(limit=250)
        return next(
            (
                r for r in ledger.get("interactions", [])
                if r["noun_1"].lower() == w1.lower()
                and r["noun_2"].lower() == w2.lower()
                and r["noun_3"].lower() == w3.lower()
            ),
            None
        )
    except Exception as e:
        print(f"[OG Lookup] Skipped: {e}", flush=True)
        return None


def _load_pil_font(size, bold=False):
    """Loads a clean TrueType font on Linux/Render with fallback to PIL default."""
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


# 4. PAGE ROUTES
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/home")
def home():
    return render_template("home.html")

@app.route("/results")
def results():
    w1 = (request.args.get("w1") or "").strip()
    w2 = (request.args.get("w2") or "").strip()
    w3 = (request.args.get("w3") or "").strip()

    og_title = "Context Finder — Clarity & Radiance Synthesis"
    og_description = "Triangulate any three concepts through a 31-domain taxonomy and 8 structural operators."
    og_url = request.url

    base_root = request.url_root.rstrip("/")
    og_image_url = f"{base_root}/og-image"

    if w1 and w2 and w3:
        qs = urlencode({"w1": w1, "w2": w2, "w3": w3})
        og_image_url = f"{base_root}/og-image?{qs}"
        og_title = f"Context Finder: {w1} • {w2} • {w3}"
        match = _lookup_triad_record(w1, w2, w3)
        if match and match.get("tier_3"):
            op_label = match.get("primary_operator", "FORGE")
            if match.get("secondary_operator"):
                op_label = f"{op_label} → {match['secondary_operator']}"
            og_title = f"{w1} • {w2} • {w3} ({op_label})"
            og_description = match["tier_3"][:240]
        else:
            og_description = f"Explore the three-tier synthesis and Radiance visual interpretation of {w1}, {w2}, and {w3}."

    return render_template(
        "results.html",
        og_title=og_title,
        og_description=og_description,
        og_url=og_url,
        og_image_url=og_image_url
    )

@app.route("/og-image")
def og_image():
    if not PIL_AVAILABLE:
        return jsonify({"error": "Pillow is not installed"}), 501

    w1 = (request.args.get("w1") or "").strip()
    w2 = (request.args.get("w2") or "").strip()
    w3 = (request.args.get("w3") or "").strip()

    op_badge = "CLARITY & RADIANCE ENGINE"
    triad_line = "Context Finder"
    synth_text = "Triangulate any three concepts through a 31-domain semantic taxonomy and 8 structural operators."

    if w1 and w2 and w3:
        triad_line = f"{w1}  •  {w2}  •  {w3}"
        match = _lookup_triad_record(w1, w2, w3)
        if match:
            p_op = match.get("primary_operator", "FORGE")
            s_op = match.get("secondary_operator", "")
            op_badge = f"{p_op}  →  {s_op}" if s_op else f"OPERATOR: {p_op}"
            if match.get("tier_3"):
                synth_text = match["tier_3"]
        else:
            op_badge = "TRIADIC SYNTHESIS"
            synth_text = f"Pairwise intersections, converging tension, and core synthesis across {w1}, {w2}, and {w3}."

    # Render 1200x630 Open Graph Card
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), color=(0, 77, 77))  # #004d4d deep teal
    draw = ImageDraw.Draw(img)

    # Outer gold border & inner subtle frame
    draw.rectangle([24, 24, W - 24, H - 24], outline=(212, 175, 55), width=3)
    draw.rectangle([36, 36, W - 36, H - 36], outline=(0, 115, 115), width=1)

    font_badge = _load_pil_font(22, bold=True)
    font_triad = _load_pil_font(44, bold=True)
    font_body = _load_pil_font(29, bold=False)
    font_footer = _load_pil_font(20, bold=True)

    # Top Operator Pill
    badge_text = op_badge.upper()
    bbox = draw.textbbox((0, 0), badge_text, font=font_badge)
    bw = bbox[2] - bbox[0]
    draw.rounded_rectangle([68, 64, 68 + bw + 36, 110], radius=18, fill=(0, 56, 56), outline=(212, 175, 55), width=2)
    draw.text((86, 74), badge_text, fill=(212, 175, 55), font=font_badge)

    # Triad Headline (auto-scale if long)
    if len(triad_line) > 38:
        font_triad = _load_pil_font(34, bold=True)
    elif len(triad_line) > 28:
        font_triad = _load_pil_font(38, bold=True)
    draw.text((68, 142), triad_line, fill=(255, 222, 173), font=font_triad)  # #ffdead Navajo white

    # Gold Divider Line
    draw.line([(68, 212), (W - 68, 212)], fill=(212, 175, 55), width=3)

    # Tier 3 Synthesis Quote
    quoted = f"“{synth_text.strip()}”"
    wrapped_lines = textwrap.wrap(quoted, width=62)[:6]
    if len(wrapped_lines) == 6 and not wrapped_lines[-1].endswith("”"):
        wrapped_lines[-1] = wrapped_lines[-1].rstrip(".,; ") + "...”"

    y_cursor = 242
    for line in wrapped_lines:
        draw.text((68, y_cursor), line, fill=(248, 244, 236), font=font_body)
        y_cursor += 46

    # Footer Bar
    draw.line([(68, H - 86), (W - 68, H - 86)], fill=(0, 115, 115), width=2)
    draw.text((W - 445, H - 66), "contextfinder.johnfeier.com", fill=(195, 224, 224), font=font_footer)

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    resp = send_file(buf, mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp

@app.route("/radiance-card")
def radiance_card():
    """
    Renders a 1080x1350 (4:5 portrait) deep-teal, gold, and Navajo-white typography card
    featuring the triad, vertical operator vector, Tier 3 synthesis, and optional Haiku.
    """
    if not PIL_AVAILABLE:
        return jsonify({"error": "Pillow is not installed"}), 501

    w1 = (request.args.get("w1") or "").strip()
    w2 = (request.args.get("w2") or "").strip()
    w3 = (request.args.get("w3") or "").strip()
    custom_synth = (request.args.get("synthesis") or "").strip()
    custom_haiku = (request.args.get("haiku") or "").strip()
    custom_op = (request.args.get("operator") or "").strip()
    custom_lens = (request.args.get("lens") or "").strip()

    op_badge = custom_op or "CLARITY & RADIANCE ENGINE"
    lens_label = custom_lens or "Mirror of Becoming"
    triad_line = "Context Finder"
    synth_text = "Triangulate any three concepts through a 31-domain semantic taxonomy and 8 structural operators."

    if w1 and w2 and w3:
        triad_line = f"{w1}  •  {w2}  •  {w3}"
        match = _lookup_triad_record(w1, w2, w3)
        if match:
            p_op = match.get("primary_operator", "FORGE")
            s_op = match.get("secondary_operator", "")
            if not custom_op:
                op_badge = f"{p_op}  →  {s_op}" if s_op else f"OPERATOR: {p_op}"
            if not custom_lens:
                lens_label = get_signature_for_operator(p_op)["name"]
            if not custom_synth and match.get("tier_3"):
                synth_text = match["tier_3"]
        else:
            if not custom_op:
                op_badge = "TRIADIC SYNTHESIS"
            if not custom_synth:
                synth_text = (
                    f"Pairwise intersections, converging tension, and core synthesis "
                    f"across {w1}, {w2}, and {w3}."
                )

    if custom_synth:
        synth_text = custom_synth

    # Render 1080x1350 (4:5 Portrait) Card
    W, H = 1080, 1350
    img = Image.new("RGB", (W, H), color=(0, 77, 77))  # #004d4d deep teal
    draw = ImageDraw.Draw(img)

    # Double editorial gold & teal border
    draw.rectangle([28, 28, W - 28, H - 28], outline=(212, 175, 55), width=4)
    draw.rectangle([44, 44, W - 44, H - 44], outline=(0, 115, 115), width=2)

    font_badge = _load_pil_font(22, bold=True)
    font_lens = _load_pil_font(22, bold=False)
    font_triad = _load_pil_font(48, bold=True)
    font_body = _load_pil_font(31, bold=False)
    font_haiku = _load_pil_font(28, bold=False)
    font_footer = _load_pil_font(21, bold=True)

    # Top Operator Pill
    badge_text = op_badge.upper()
    bbox = draw.textbbox((0, 0), badge_text, font=font_badge)
    bw = bbox[2] - bbox[0]
    draw.rounded_rectangle([76, 82, 76 + bw + 40, 132], radius=20, fill=(0, 56, 56), outline=(212, 175, 55), width=2)
    draw.text((96, 94), badge_text, fill=(212, 175, 55), font=font_badge)

    # Radiant Lens Subtitle
    draw.text((78, 152), f"Radiance Lens: {lens_label}", fill=(195, 224, 224), font=font_lens)

    # Triad Headline (auto-scaled)
    if len(triad_line) > 36:
        font_triad = _load_pil_font(36, bold=True)
    elif len(triad_line) > 26:
        font_triad = _load_pil_font(42, bold=True)
    draw.text((76, 206), triad_line, fill=(255, 222, 173), font=font_triad)  # #ffdead Navajo white

    # Gold Divider Line
    draw.line([(76, 286), (W - 76, 286)], fill=(212, 175, 55), width=3)

    # Core Synthesis Block
    quoted = f"“{synth_text.strip()}”"
    wrapped_lines = textwrap.wrap(quoted, width=48)[:11]
    if len(wrapped_lines) == 11 and not wrapped_lines[-1].endswith("”"):
        wrapped_lines[-1] = wrapped_lines[-1].rstrip(".,; ") + "...”"

    y_cursor = 328
    for line in wrapped_lines:
        draw.text((76, y_cursor), line, fill=(248, 244, 236), font=font_body)
        y_cursor += 50

    # Optional Haiku Stanza Panel
    if custom_haiku:
        haiku_lines = [ln.strip() for ln in custom_haiku.splitlines() if ln.strip()][:3]
        if haiku_lines:
            box_top = max(y_cursor + 34, 920)
            box_bottom = min(box_top + 210, H - 130)
            draw.rounded_rectangle(
                [76, box_top, W - 76, box_bottom],
                radius=16,
                fill=(0, 62, 62),
                outline=(212, 175, 55),
                width=2
            )
            hy = box_top + 28
            for hline in haiku_lines:
                draw.text((104, hy), hline[:58], fill=(255, 222, 173), font=font_haiku)
                hy += 48

    # Footer Bar
    draw.line([(76, H - 96), (W - 76, H - 96)], fill=(0, 115, 115), width=2)
    draw.text((76, H - 72), "Three Concepts • One Synthesis", fill=(212, 175, 55), font=font_footer)
    draw.text((W - 430, H - 72), "contextfinder.johnfeier.com", fill=(195, 224, 224), font=font_footer)

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    buf.seek(0)
    resp = send_file(buf, mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp

@app.route("/ledger")
def ledger():
    return render_template("ledger.html")

# 5. THE MAIN PROCESS ROUTE
@app.route('/process', methods=['POST', 'OPTIONS'])
def process():
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        variables = data.get('variables', [])
        lens = (data.get('lens') or 'standard').strip().lower()
        raw_bilingual = data.get('bilingual_notes', False)
        bilingual_notes = str(raw_bilingual).strip().lower() in {"true", "1", "yes", "on"}

        if not variables or len(variables) < 3:
            return jsonify({"error": "Three words are required."}), 400

        focal_star = (data.get('focal_star') or str(variables[0])).strip()
        
        era_tag = (data.get('era_tag') or '').strip()

        funnel_results = run_clarity_funnel(
            variables,
            lens=lens,
            bilingual_notes=bilingual_notes,
            focal_star=focal_star,
            era_tag=era_tag
        )
      
        t1_combined = f"Intersections: {funnel_results['tier_1']['ab']} | {funnel_results['tier_1']['bc']} | {funnel_results['tier_1']['ac']}"
        t2_combined = f"Syntheses: {funnel_results['tier_2']['abbc']} and {funnel_results['tier_2']['bcac']}"
        proto_idea = funnel_results.get("tier_3", "Synthesis incomplete.")

        noun1, noun2, noun3 = [v.strip() for v in variables[:3]]
        operators = funnel_results.get("operators", {})
        primary_op = operators.get("primary", "FORGE")
        secondary_op = operators.get("secondary", "")
        selected_signature = get_signature_for_operator(primary_op)

        radiance_output = run_radiance_engine(
            noun1, noun2, noun3, selected_signature, secondary_operator=secondary_op
        )

        return jsonify({
            "summary_1": t1_combined,
            "summary_2": t2_combined,
            "summary_3": proto_idea,
            "focal_star": funnel_results.get("focal_star", focal_star),
            "radiance": radiance_output,
            "radiance_lens": selected_signature["name"],
            "funnel_mode": funnel_results.get("funnel_mode", "triangulation"),
            "lens": funnel_results.get("lens", "standard"),
            "bilingual_note": funnel_results.get("bilingual_note", ""),
            "operators": operators,
            "tension": funnel_results.get("tension", {}),
            "paradox": funnel_results.get("paradox", {}),
            "equilibrium": funnel_results.get("equilibrium", {}),
            "temporal": funnel_results.get("temporal", {}),
            "register_drift": funnel_results.get("register_drift", {}),
            "black_swan": funnel_results.get("black_swan", {}),
            "boundary_stress": funnel_results.get("boundary_stress", {}),
            "axiology": funnel_results.get("axiology", {}),
            "turing_mirror": funnel_results.get("turing_mirror", {})
        }), 200
    except Exception as e:
        print(f"🔥 Error occurred: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500
# app.py

# 5B. INSTANT FOCAL STAR RE-SYNTHESIS ROUTE
@app.route('/re-synthesize', methods=['POST', 'OPTIONS'])
def re_synthesize():
    """
    Re-synthesizes an active 3-word triad around a newly clicked Focal Star
    without reloading the page.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        variables = data.get('variables', [])
        new_focal = (data.get('new_focal') or data.get('focal_star') or '').strip()
        lens = (data.get('lens') or 'standard').strip().lower()
        raw_bilingual = data.get('bilingual_notes', False)
        bilingual_notes = str(raw_bilingual).strip().lower() in {"true", "1", "yes", "on"}

        if not variables or len(variables) < 3:
            return jsonify({"error": "All three triad words are required."}), 400
        if not new_focal:
            return jsonify({"error": "No focal star provided."}), 400

        era_tag = (data.get('era_tag') or '').strip()

        funnel_results = run_clarity_funnel(
            variables,
            lens=lens,
            bilingual_notes=bilingual_notes,
            focal_star=new_focal,
            era_tag=era_tag
        )

        t1_combined = f"Intersections: {funnel_results['tier_1']['ab']} | {funnel_results['tier_1']['bc']} | {funnel_results['tier_1']['ac']}"
        t2_combined = f"Syntheses: {funnel_results['tier_2']['abbc']} and {funnel_results['tier_2']['bcac']}"
        proto_idea = funnel_results.get("tier_3", "Synthesis incomplete.")

        noun1, noun2, noun3 = [v.strip() for v in variables[:3]]
        operators = funnel_results.get("operators", {})
        primary_op = operators.get("primary", "FORGE")
        secondary_op = operators.get("secondary", "")
        selected_signature = get_signature_for_operator(primary_op)

        radiance_output = run_radiance_engine(
            noun1, noun2, noun3, selected_signature, secondary_operator=secondary_op
        )

        return jsonify({
            "summary_1": t1_combined,
            "summary_2": t2_combined,
            "summary_3": proto_idea,
            "focal_star": funnel_results.get("focal_star", new_focal),
            "radiance": radiance_output,
            "radiance_lens": selected_signature["name"],
            "funnel_mode": funnel_results.get("funnel_mode", "triangulation"),
            "lens": funnel_results.get("lens", "standard"),
            "bilingual_note": funnel_results.get("bilingual_note", ""),
            "operators": operators,
            "tension": funnel_results.get("tension", {}),
            "paradox": funnel_results.get("paradox", {}),
            "equilibrium": funnel_results.get("equilibrium", {}),
            "temporal": funnel_results.get("temporal", {}),
            "register_drift": funnel_results.get("register_drift", {}),
            "black_swan": funnel_results.get("black_swan", {}),
            "boundary_stress": funnel_results.get("boundary_stress", {}),
            "axiology": funnel_results.get("axiology", {}),
            "turing_mirror": funnel_results.get("turing_mirror", {})
        }), 200
    except Exception as e:
        print(f"🔥 Error during re-synthesis: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 5C. TRIAD NEIGHBOR SUGGESTIONS ROUTE
@app.route('/suggest-neighbors', methods=['POST', 'OPTIONS'])
def suggest_neighbors():
    """
    Returns same-domain allies and orthogonal counterweights from the 31-domain map
    so the user can swap a single concept in the active triad with one click.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        target_word = (data.get('target_word') or data.get('word') or '').strip()
        variables = data.get('variables', [])
        limit = int(data.get('limit', 4))

        if not target_word:
            return jsonify({"error": "A target word is required."}), 400

        suggestions = suggest_triad_neighbors(
            target_word=target_word,
            triad_words=variables,
            limit=max(1, min(limit, 8))
        )
        return jsonify(suggestions), 200

    except Exception as e:
        print(f"🔥 Neighbor suggestion error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 5D. BRIDGE-NODE & DOMAIN GAP RECOMMENDER ROUTE
@app.route('/bridge-catalysts', methods=['POST', 'OPTIONS'])
def bridge_catalysts():
    """
    Recommends multi-domain bridge nouns from the 31-domain map that link
    disconnected domains in the active triad (ideal for rolling Stream Mode chains).
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        variables = data.get('variables', [])
        limit = int(data.get('limit', 5))

        if not variables or len(variables) < 3:
            return jsonify({"error": "Three triad words are required."}), 400

        result = recommend_bridge_catalysts(
            triad_words=variables[:3],
            limit=max(1, min(limit, 8))
        )
        return jsonify(result), 200

    except Exception as e:
        print(f"🔥 Bridge catalyst error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 5E. INVERSE TRIAD / MISSING-CORNER SOLVER ROUTE
@app.route('/solve-third-corner', methods=['POST', 'OPTIONS'])
def solve_third_corner():
    """
    Given two concepts (A, B) and a target Vertical Operator or domain,
    solves for top candidate 3rd concepts (C) that complete the triad.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        noun_a = (data.get('noun_a') or data.get('w1') or '').strip()
        noun_b = (data.get('noun_b') or data.get('w2') or '').strip()
        desired_op = (data.get('desired_operator') or 'FORGE').strip().upper()
        target_domain = (data.get('target_domain') or '').strip()
        limit = int(data.get('limit', 5))

        if not (noun_a and noun_b):
            return jsonify({"error": "Two anchor concepts (noun_a and noun_b) are required."}), 400

        result = solve_missing_triad_corner(
            noun_a=noun_a,
            noun_b=noun_b,
            desired_operator=desired_op,
            target_domain=target_domain,
            limit=max(1, min(limit, 8))
        )
        return jsonify(result), 200

    except Exception as e:
        print(f"🔥 Missing-corner solver error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 5F. ZENO'S INFINITE BISECTION ZOOM ROUTE
@app.route('/bisect-edge', methods=['POST', 'OPTIONS'])
def bisect_edge():
    """
    Bisects any conceptual pair (A, B) into intermediate bridge stepping stones
    across the 31-domain taxonomy (depth 1 to 4).
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        noun_a = (data.get('noun_a') or data.get('w1') or '').strip()
        noun_b = (data.get('noun_b') or data.get('w2') or '').strip()
        depth = int(data.get('depth', 2))

        if not (noun_a and noun_b):
            return jsonify({"error": "Two concepts (noun_a and noun_b) are required."}), 400

        result = bisect_triad_edge(
            noun_a=noun_a,
            noun_b=noun_b,
            depth=depth
        )
        return jsonify(result), 200

    except Exception as e:
        print(f"🔥 Edge bisection error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 6. IMAGE GENERATION ROUTE
@app.route('/generate-image', methods=['POST'])
def generate_image():
    try:
        data = request.get_json(force=True)
        core_prompt = data.get('prompt', 'A cosmic visualization of clarity')
        radiance_lens = data.get('radiance_lens', '')
        primary_operator = data.get('primary_operator', '')
        secondary_operator = data.get('secondary_operator', '')
        tension_score = int(data.get('tension_score', 50))
        equilibrium_geometry = data.get('equilibrium_geometry', '')
        has_paradox = bool(data.get('has_paradox', False))

        styled_prompt = build_radiance_image_prompt(
            core_synthesis=core_prompt,
            lens_name=radiance_lens,
            primary_operator=primary_operator,
            secondary_operator=secondary_operator,
            tension_score=tension_score,
            equilibrium_geometry=equilibrium_geometry,
            has_paradox=has_paradox,
        )
        styled_prompt += (
            " Compose an organic, naturalistic, atmospheric scene driven purely by the subject matter. "
            "Do NOT render triangles, pyramids, geometric overlays, floating symbols, or sacred geometry in the sky or background."
        )        
        
        response = openai.Image.create(
            model="gpt-image-2",
            prompt=styled_prompt,
            n=1,
            size="1024x1024"
        )
        image_data = response['data'][0]
        if 'url' in image_data and image_data['url']:
            image_url = image_data['url']
        else:
            image_url = f"data:image/png;base64,{image_data['b64_json']}"
        return jsonify({
            "image_url": image_url,
            "applied_lens": radiance_lens or primary_operator or "Mirror of Becoming",
            "styled_prompt": styled_prompt
        })
    except Exception as e:
        print(f"🔥 Image Error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/radiance-matrix', methods=['POST', 'OPTIONS'])
def radiance_matrix():
    """
    Returns a 3-panel Radiance visual prompt matrix (Thesis, Antithesis, Synthesis)
    tailored to the active triad's vertical operators and structural geometry.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        core_prompt = (data.get('prompt') or data.get('summary_3') or '').strip()
        if not core_prompt:
            return jsonify({"error": "A core synthesis prompt is required."}), 400

        matrix = build_radiance_variation_matrix(
            core_synthesis=core_prompt,
            primary_operator=data.get('primary_operator', 'FORGE'),
            secondary_operator=data.get('secondary_operator', ''),
            tension_score=int(data.get('tension_score', 50)),
            equilibrium_geometry=data.get('equilibrium_geometry', 'Symmetric Triangle'),
            has_paradox=bool(data.get('has_paradox', False)),
        )
        return jsonify(matrix), 200
    except Exception as e:
        print(f"🔥 Radiance matrix error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500


@app.route('/radiance-alt-text', methods=['POST', 'OPTIONS'])
def radiance_alt_text():
    """
    Generates accessible screen-reader alt-text (<950 chars for Bluesky) and a
    symbolic iconography legend for any Radiance triad visualization.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        variables = data.get('variables') or [
            data.get('w1', ''), data.get('w2', ''), data.get('w3', '')
        ]
        decoded = decode_radiance_symbolism(
            nouns=variables,
            core_synthesis=data.get('summary_3') or data.get('prompt') or '',
            lens_name=data.get('radiance_lens', ''),
            primary_operator=data.get('primary_operator', 'FORGE'),
            secondary_operator=data.get('secondary_operator', ''),
            equilibrium_geometry=data.get('equilibrium_geometry', 'Symmetric Triangle'),
        )
        return jsonify(decoded), 200
    except Exception as e:
        print(f"🔥 Radiance alt-text error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 6B. BLUESKY REPLY GENERATOR (LINK-FREE, <300 CHARS)
@app.route('/bluesky-reply', methods=['POST'])
def bluesky_reply():
    try:
        data = request.get_json(force=True)
        tier_3 = (data.get('tier_3') or '').strip()
        if not tier_3 or tier_3 == "No result found.":
            return jsonify({"error": "No synthesis available to distill."}), 400

        prompt = (
            f"Core Synthesis:\n{tier_3}\n\n"
            "Rewrite this synthesis as a single, insightful, conversational reply for Bluesky.\n"
            "Strict rules:\n"
            "- Maximum 260 characters total (must stay strictly under 300 characters).\n"
            "- NO URLs, NO links, NO hashtags, NO emojis, and NO mention of Context Finder.\n"
            "- Sound like a thoughtful human observer offering a crisp reframing—not an AI summary.\n"
            "- Output ONLY the reply text."
        )

        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You write crisp, incisive micro-insights under 260 characters with zero links or hashtags."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.75,
            max_tokens=100
        )

        reply_text = response.choices[0].message["content"].strip().strip('"')
        if len(reply_text) > 295:
            reply_text = reply_text[:292].rsplit(" ", 1)[0] + "..."

        return jsonify({
            "reply": reply_text,
            "char_count": len(reply_text)
        }), 200

    except Exception as e:
        print(f"🔥 Bluesky reply error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/bluesky-reply-variants', methods=['POST', 'OPTIONS'])
def bluesky_reply_variants():
    """
    Generates 3 distinct, link-free Bluesky reply angles (<260 chars each) tailored
    for thoughtful engagement with writers and creators:
      1. Resonant Observation
      2. Socratic Question
      3. Counter-Intuitive Inversion
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        tier_3 = (data.get('tier_3') or data.get('summary_3') or '').strip()
        target_post = (data.get('target_post') or '').strip()
        primary_op = (data.get('primary_operator') or 'FORGE').strip().upper()
        secondary_op = (data.get('secondary_operator') or '').strip().upper()

        if not tier_3 or tier_3 == "No result found.":
            return jsonify({"error": "No synthesis available to distill."}), 400

        context_block = f"Target Post Being Replied To:\n{target_post[:600]}\n\n" if target_post else ""
        op_note = f"{primary_op} -> {secondary_op}" if secondary_op else primary_op

        prompt = (
            f"{context_block}"
            f"Core Triadic Synthesis ({op_note}):\n{tier_3}\n\n"
            "Write 3 distinct conversational Bluesky replies grounded in this synthesis.\n"
            "Strict rules:\n"
            "- Return ONLY valid JSON with a single key \"variants\" containing an array of 3 objects, "
            "each with keys \"angle\" and \"text\".\n"
            "- Angle 1: \"Resonant Observation\" (crisp, insightful reframing).\n"
            "- Angle 2: \"Socratic Question\" (genuinely curious open-ended question).\n"
            "- Angle 3: \"Counter-Intuitive Inversion\" (surprising reversal of conventional wisdom).\n"
            "- Every \"text\" MUST be strictly under 260 characters.\n"
            "- NO URLs, NO links, NO hashtags, NO emojis, and NO mention of Context Finder.\n"
            "- Sound like a thoughtful human writer conversing peer-to-peer."
        )

        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You craft high-signal, link-free Bluesky replies under 260 characters in strict JSON format."
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.78,
            max_tokens=360
        )

        raw = response.choices[0].message["content"].strip()
        if raw.startswith("```"):
            raw = raw.strip("`").replace("json\n", "", 1).strip()
        parsed = json.loads(raw)
        raw_variants = parsed.get("variants", [])[:3]

        cleaned_variants = []
        for idx, item in enumerate(raw_variants, start=1):
            angle = str(item.get("angle") or f"Angle {idx}").strip()
            txt = str(item.get("text") or "").strip().strip('"')
            if len(txt) > 280:
                txt = txt[:277].rsplit(" ", 1)[0] + "..."
            cleaned_variants.append({
                "angle": angle,
                "text": txt,
                "char_count": len(txt)
            })

        return jsonify({"variants": cleaned_variants}), 200

    except Exception as e:
        print(f"🔥 Bluesky reply variants error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 6C. BLUESKY 3-POST THREAD BUILDER
@app.route('/bluesky-thread', methods=['POST'])
def bluesky_thread():
    try:
        data = request.get_json(force=True)
        tier_1 = (data.get('tier_1') or '').strip()
        tier_2 = (data.get('tier_2') or '').strip()
        tier_3 = (data.get('tier_3') or '').strip()
        if not tier_3 or tier_3 == "No result found.":
            return jsonify({"error": "No synthesis available to build thread."}), 400

        prompt = (
            f"Tier 1 (Pairwise Intersections):\n{tier_1}\n\n"
            f"Tier 2 (Converging Tension):\n{tier_2}\n\n"
            f"Tier 3 (Core Synthesis):\n{tier_3}\n\n"
            "Distill this three-stage synthesis into a cohesive 3-post Bluesky thread.\n"
            "Strict rules:\n"
            "- Return ONLY valid JSON with a single key \"posts\" containing an array of 3 strings.\n"
            "- Post 1 ends with ' 1/3' (frames the initial pairwise insight).\n"
            "- Post 2 ends with ' 2/3' (develops the deeper tension).\n"
            "- Post 3 ends with ' 3/3' (delivers the core synthesis resolution).\n"
            "- Every single post MUST be strictly under 275 characters INCLUDING the ' 1/3' tag.\n"
            "- NO URLs, NO hashtags, NO emojis, and NO mention of Context Finder.\n"
            "- Sound like a thoughtful human essayist—crisp, conversational, and insightful."
        )

        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You write tightly structured 3-post micro-essays in strict JSON format."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.72,
            max_tokens=320
        )

        raw = response.choices[0].message["content"].strip()
        if raw.startswith("```"):
            raw = raw.strip("`").replace("json\n", "", 1).strip()
        parsed = json.loads(raw)
        posts = parsed.get("posts", [])[:3]

        cleaned = []
        for idx, p in enumerate(posts, start=1):
            txt = str(p).strip().strip('"')
            tag = f" {idx}/3"
            if not txt.endswith(f"{idx}/3"):
                txt = f"{txt}{tag}"
            if len(txt) > 295:
                txt = txt[:286].rsplit(" ", 1)[0] + "..." + tag
            cleaned.append(txt)

        return jsonify({"posts": cleaned}), 200

    except Exception as e:
        print(f"🔥 Bluesky thread error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 6D. DIRECT AT PROTOCOL PUBLISHER (SINGLE POST, THREAD & 4:5 IMAGE BLOB)
@app.route('/publish-bluesky', methods=['POST'])
def publish_bluesky():
    handle = os.environ.get("BLUESKY_HANDLE", "").strip()
    app_password = os.environ.get("BLUESKY_APP_PASSWORD", "").strip()
    if not handle or not app_password:
        return jsonify({
            "error": "Set BLUESKY_HANDLE and BLUESKY_APP_PASSWORD in Render Environment Variables first."
        }), 400

    try:
        data = request.get_json(force=True)
        raw_posts = [str(p).strip() for p in data.get("posts", []) if str(p).strip()]
        if not raw_posts:
            return jsonify({"error": "No post text provided."}), 400

        for idx, p in enumerate(raw_posts, start=1):
            if len(p) > 300:
                return jsonify({"error": f"Post {idx} is {len(p)} chars (Bluesky max is 300)."}), 400

        image_data_url = (data.get("image_data_url") or "").strip()
        alt_text = (data.get("alt_text") or "").strip()[:1000]

        sess_resp = requests.post(
            f"{BSKY_XRPC}/com.atproto.server.createSession",
            json={"identifier": handle, "password": app_password},
            timeout=15
        )
        if not sess_resp.ok:
            return jsonify({"error": f"Bluesky auth failed: {sess_resp.text}"}), 401
        session = sess_resp.json()
        access_jwt = session["accessJwt"]
        did = session["did"]
        resolved_handle = session.get("handle", handle)
        auth_headers = {"Authorization": f"Bearer {access_jwt}"}

        first_embed = None
        if image_data_url.startswith("data:image/"):
            header_part, b64_part = image_data_url.split(",", 1)
            mime_type = header_part.split(";")[0].replace("data:", "") or "image/jpeg"
            img_bytes = base64.b64decode(b64_part)

            blob_resp = requests.post(
                f"{BSKY_XRPC}/com.atproto.repo.uploadBlob",
                headers={**auth_headers, "Content-Type": mime_type},
                data=img_bytes,
                timeout=25
            )
            if not blob_resp.ok:
                return jsonify({"error": f"Image upload failed: {blob_resp.text}"}), 502
            blob_obj = blob_resp.json()["blob"]
            first_embed = {
                "$type": "app.bsky.embed.images",
                "images": [{
                    "alt": alt_text,
                    "image": blob_obj,
                    "aspectRatio": {"width": 1080, "height": 1350}
                }]
            }

        root_ref = None
        parent_ref = None
        created_uris = []

        for idx, text in enumerate(raw_posts):
            now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            record = {
                "$type": "app.bsky.feed.post",
                "text": text,
                "createdAt": now_iso,
                "langs": ["en"]
            }
            if idx == 0 and first_embed:
                record["embed"] = first_embed
            if idx > 0 and root_ref and parent_ref:
                record["reply"] = {
                    "root": root_ref,
                    "parent": parent_ref
                }

            rec_resp = requests.post(
                f"{BSKY_XRPC}/com.atproto.repo.createRecord",
                headers={**auth_headers, "Content-Type": "application/json"},
                json={
                    "repo": did,
                    "collection": "app.bsky.feed.post",
                    "record": record
                },
                timeout=15
            )
            if not rec_resp.ok:
                return jsonify({"error": f"Post {idx + 1} failed: {rec_resp.text}"}), 502

            res_json = rec_resp.json()
            ref = {"uri": res_json["uri"], "cid": res_json["cid"]}
            if idx == 0:
                root_ref = ref
            parent_ref = ref
            created_uris.append(res_json["uri"])

        rkey = created_uris[0].rsplit("/", 1)[-1]
        post_url = "https://" + f"bsky.app/profile/{resolved_handle}/post/{rkey}"

        return jsonify({
            "success": True,
            "post_url": post_url,
            "count": len(created_uris)
        }), 200

    except Exception as e:
        print(f"🔥 Bluesky publish error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/format-essay-brief', methods=['POST', 'OPTIONS'])
def format_essay_brief():
    """
    Editorial & Substack Micro-Essay Formatter: assembles a publication-ready Markdown
    brief from an active triad (and optional Stream Mode chain history, Radiance haiku,
    and structural metrics) with zero extra LLM calls.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        variables = [str(v).strip() for v in (data.get('variables') or []) if str(v).strip()]
        if len(variables) < 3:
            variables = [
                (data.get('w1') or '').strip(),
                (data.get('w2') or '').strip(),
                (data.get('w3') or '').strip(),
            ]
        if not all(variables[:3]):
            return jsonify({"error": "Three triad concepts are required."}), 400

        w1, w2, w3 = variables[:3]
        tier_1 = (data.get('summary_1') or data.get('tier_1') or '').strip()
        tier_2 = (data.get('summary_2') or data.get('tier_2') or '').strip()
        tier_3 = (data.get('summary_3') or data.get('tier_3') or '').strip()
        radiance = (data.get('radiance') or '').strip()
        radiance_lens = (data.get('radiance_lens') or 'Mirror of Becoming').strip()
        operators = data.get('operators') or {}
        primary_op = (operators.get('primary') or data.get('primary_operator') or 'FORGE').strip().upper()
        secondary_op = (operators.get('secondary') or data.get('secondary_operator') or '').strip().upper()
        tension = data.get('tension') or {}
        paradox = data.get('paradox') or {}
        axiology = data.get('axiology') or {}
        black_swan = data.get('black_swan') or {}
        chain_steps = data.get('chain_steps') or []

        op_header = f"{primary_op} -> {secondary_op}" if secondary_op else primary_op
        headline = f"{w1}, {w2}, and {w3}: A {primary_op.title()} Triangulation"

        sections = [
            f"# {headline}",
            f"*Structural Vector: **{op_header}** | Radiance Lens: **{radiance_lens}***",
            "",
            "## I. The Core Thesis",
            tier_3 or "_Run synthesis to populate core thesis._",
            "",
        ]

        if radiance:
            sections.extend([
                "## II. Poetic Distillation (Radiance)",
                f"> {radiance.replace(chr(10), chr(10) + '> ')}",
                "",
            ])

        sections.extend([
            "## III. Pairwise Intersections & Converging Tension",
            f"- **Tier 1 (Intersections):** {tier_1}" if tier_1 else "- **Tier 1:** N/A",
            f"- **Tier 2 (Converging Field):** {tier_2}" if tier_2 else "- **Tier 2:** N/A",
            "",
        ])

        diagnostics = []
        if tension.get("tension_score") is not None:
            diagnostics.append(
                f"- **Triadic Tension:** {tension.get('tension_score')}/100 ({tension.get('regime', 'Balanced')})"
            )
        if paradox.get("has_paradox"):
            diagnostics.append(
                f"- **Paradox Polarity:** {paradox.get('paradox_label', 'Active Polarity')}"
            )
        if axiology.get("conflict_axis"):
            diagnostics.append(
                f"- **Axiological Tradeoff:** {axiology.get('conflict_axis')}"
            )
        if black_swan.get("blind_spot_domains"):
            diagnostics.append(
                f"- **Inductive Blind Spots:** {', '.join(black_swan['blind_spot_domains'])}"
            )

        if diagnostics:
            sections.extend([
                "## IV. Structural Diagnostics",
                *diagnostics,
                "",
            ])

        if chain_steps:
            sections.append("## V. Stream Mode Lineage")
            for idx, step in enumerate(chain_steps, start=1):
                if isinstance(step, (list, tuple)) and len(step) >= 3:
                    sections.append(f"{idx}. **{step[0]}** • **{step[1]}** • **{step[2]}**")
                elif isinstance(step, dict):
                    s_words = [step.get("w1", ""), step.get("w2", ""), step.get("w3", "")]
                    if all(s_words):
                        sections.append(f"{idx}. **{s_words[0]}** • **{s_words[1]}** • **{s_words[2]}**")
            sections.append("")

        markdown_doc = "\n".join(sections).strip() + "\n"
        word_count = len(markdown_doc.split())

        return jsonify({
            "headline": headline,
            "markdown": markdown_doc,
            "word_count": word_count
        }), 200

    except Exception as e:
        print(f"🔥 Essay brief formatting error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/share-package', methods=['POST', 'OPTIONS'])
def share_package():
    """
    Shareable Permalink & Social Metadata Packager: constructs canonical /results and
    /og-image URLs, a plain-text scholarly citation, and social share copy for any triad
    (zero extra LLM calls).
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        variables = [str(v).strip() for v in (data.get('variables') or []) if str(v).strip()]
        if len(variables) < 3:
            variables = [
                (data.get('w1') or '').strip(),
                (data.get('w2') or '').strip(),
                (data.get('w3') or '').strip(),
            ]
        if not all(variables[:3]):
            return jsonify({"error": "Three triad concepts are required."}), 400

        w1, w2, w3 = variables[:3]
        tier_3 = (data.get('summary_3') or data.get('tier_3') or '').strip()
        operators = data.get('operators') or {}
        primary_op = (operators.get('primary') or data.get('primary_operator') or 'FORGE').strip().upper()
        secondary_op = (operators.get('secondary') or data.get('secondary_operator') or '').strip().upper()
        radiance_lens = (data.get('radiance_lens') or 'Mirror of Becoming').strip()

        base_root = request.url_root.rstrip("/")
        qs = urlencode({"w1": w1, "w2": w2, "w3": w3})
        permalink = f"{base_root}/results?{qs}"
        og_card_url = f"{base_root}/og-image?{qs}"

        op_label = f"{primary_op} -> {secondary_op}" if secondary_op else primary_op
        citation = (
            f"Context Finder Synthesis ({op_label} | {radiance_lens}): "
            f"[{w1} • {w2} • {w3}] — \"{tier_3}\" ({permalink})"
            if tier_3 else
            f"Context Finder Triangulation ({op_label}): [{w1} • {w2} • {w3}] ({permalink})"
        )

        return jsonify({
            "triad": [w1, w2, w3],
            "operator_vector": op_label,
            "permalink": permalink,
            "og_image_url": og_card_url,
            "citation": citation,
            "markdown_link": f"[{w1} • {w2} • {w3} ({op_label})]({permalink})"
        }), 200

    except Exception as e:
        print(f"🔥 Share package error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500


@app.route('/export-triad-json', methods=['POST', 'OPTIONS'])
def export_triad_json():
    """
    Exports a complete, timestamped JSON research bundle of the active triad synthesis
    and all structural diagnostics as a downloadable file.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        variables = [str(v).strip() for v in (data.get('variables') or []) if str(v).strip()]
        if len(variables) < 3:
            variables = [
                (data.get('w1') or '').strip(),
                (data.get('w2') or '').strip(),
                (data.get('w3') or '').strip(),
            ]
        if not all(variables[:3]):
            return jsonify({"error": "Three triad concepts are required."}), 400

        w1, w2, w3 = variables[:3]
        bundle = {
            "schema_version": "context_finder_v1",
            "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "triad": {"w1": w1, "w2": w2, "w3": w3},
            "payload": data
        }
        safe_slug = f"{w1}_{w2}_{w3}".replace(" ", "_")[:48]
        return Response(
            json.dumps(bundle, indent=2, ensure_ascii=False),
            mimetype="application/json",
            headers={"Content-Disposition": f"attachment; filename=triad_{safe_slug}.json"}
        )
    except Exception as e:
        print(f"🔥 Export triad JSON error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/batch-triads', methods=['POST', 'OPTIONS'])
def batch_triads():
    """
    Triad Batch & Comparative Matrix Synthesizer: evaluates up to 12 triads in parallel
    through the deterministic 31-domain taxonomy, tension, paradox, equilibrium,
    Black Swan fragility, and axiology engines (zero extra LLM calls).
    Supports optional 'format': 'csv' for direct spreadsheet export.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        raw_triads = data.get('triads') or []
        export_format = (data.get('format') or 'json').strip().lower()

        if not isinstance(raw_triads, list) or not raw_triads:
            return jsonify({"error": "Provide a non-empty list of triads (e.g., [['A', 'B', 'C'], ...])."}), 400

        cleaned_triads = []
        for item in raw_triads[:12]:
            if isinstance(item, dict):
                words = [str(item.get(k) or "").strip() for k in ("w1", "w2", "w3") if item.get(k)]
            elif isinstance(item, (list, tuple)):
                words = [str(w).strip() for w in item if str(w).strip()]
            else:
                words = []
            if len(words) >= 3:
                cleaned_triads.append(words[:3])

        if not cleaned_triads:
            return jsonify({"error": "Each triad must contain 3 non-empty concepts."}), 400

        rows = []
        op_tally = {}
        concept_tally = {}

        for idx, words in enumerate(cleaned_triads, start=1):
            profiles = lookup_nouns(words)
            tension = compute_triad_tension(profiles)
            paradox = detect_triad_paradox(profiles)
            equilibrium = compute_triad_equilibrium(profiles, focal_star=words[0])

            # Infer primary operator deterministically from tension + paradox profile
            t_score = tension.get("tension_score", 50)
            if paradox.get("has_paradox"):
                inferred_op = "COLLIDE" if t_score >= 70 else "METABOLIZE"
            elif t_score >= 68:
                inferred_op = "FORGE"
            elif t_score <= 36:
                inferred_op = "BIND"
            else:
                inferred_op = "TRANSMIT"

            black_swan = detect_black_swan_fragility(profiles, primary_operator=inferred_op)
            axiology = triangulate_axiology(profiles, primary_operator=inferred_op)

            op_tally[inferred_op] = op_tally.get(inferred_op, 0) + 1
            for w in words:
                key = w.lower()
                concept_tally[key] = concept_tally.get(key, 0) + 1

            all_domains = sorted({d for p in profiles for d in p.get("domains", [])})
            rows.append({
                "index": idx,
                "triad": words,
                "triad_label": f"{words[0]} • {words[1]} • {words[2]}",
                "inferred_operator": inferred_op,
                "tension_score": t_score,
                "tension_regime": tension.get("regime", "Balanced"),
                "has_paradox": bool(paradox.get("has_paradox")),
                "paradox_label": paradox.get("paradox_label", "None"),
                "equilibrium_geometry": equilibrium.get("geometry", "Symmetric Triangle"),
                "fragility_score": black_swan.get("fragility_score", 50),
                "axiology_axis": axiology.get("conflict_axis", ""),
                "domain_span": len(all_domains),
                "domains": all_domains
            })

        if export_format == "csv":
            import csv
            from io import StringIO
            out = StringIO()
            writer = csv.writer(out)
            writer.writerow([
                "Index", "W1", "W2", "W3", "Inferred_Operator",
                "Tension_Score", "Paradox", "Equilibrium_Geometry",
                "Black_Swan_Fragility", "Axiology_Axis", "Domain_Span", "Domains"
            ])
            for r in rows:
                writer.writerow([
                    r["index"], r["triad"][0], r["triad"][1], r["triad"][2],
                    r["inferred_operator"], r["tension_score"], r["paradox_label"],
                    r["equilibrium_geometry"], r["fragility_score"],
                    r["axiology_axis"], r["domain_span"], "; ".join(r["domains"])
                ])
            return Response(
                out.getvalue(),
                mimetype="text/csv",
                headers={"Content-Disposition": "attachment; filename=context_finder_batch_matrix.csv"}
            )

        highest_tension = max(rows, key=lambda r: r["tension_score"])
        most_fragile = max(rows, key=lambda r: r["fragility_score"])
        dominant_op = max(op_tally.items(), key=lambda x: x[1])[0]
        recurring_concepts = sorted(
            [{"concept": k, "count": v} for k, v in concept_tally.items() if v > 1],
            key=lambda x: (-x["count"], x["concept"])
        )

        return jsonify({
            "triad_count": len(rows),
            "dominant_operator": dominant_op,
            "operator_distribution": op_tally,
            "highest_tension_triad": highest_tension["triad_label"],
            "most_fragile_triad": most_fragile["triad_label"],
            "recurring_concepts": recurring_concepts,
            "matrix": rows
        }), 200

    except Exception as e:
        print(f"🔥 Batch triads error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/bilingual-bridge', methods=['POST', 'OPTIONS'])
def bilingual_bridge():
    """
    Bilingual Concept Bridge & Vietnamese-English Nuance Glossary: generates
    culturally resonant English <-> Tiếng Việt concept glosses, a dual-language
    synthesis, and an untranslatable nuance note for any triad.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        variables = [str(v).strip() for v in (data.get('variables') or []) if str(v).strip()]
        if len(variables) < 3:
            variables = [
                (data.get('w1') or '').strip(),
                (data.get('w2') or '').strip(),
                (data.get('w3') or '').strip(),
            ]
        if not all(variables[:3]):
            return jsonify({"error": "Three triad concepts are required."}), 400

        w1, w2, w3 = variables[:3]
        primary_op = (data.get('primary_operator') or 'FORGE').strip().upper()
        tier_3 = (data.get('summary_3') or data.get('tier_3') or '').strip()

        context_line = f"Existing English Synthesis: {tier_3}\n" if tier_3 else ""
        prompt = (
            f"Concepts: [{w1}, {w2}, {w3}]\n"
            f"Primary Structural Operator: {primary_op}\n"
            f"{context_line}\n"
            "Create a culturally nuanced English <-> Tiếng Việt conceptual bridge for this triad.\n"
            "Return ONLY valid JSON with these exact keys:\n"
            "- \"concepts\": array of 3 objects, each with keys \"source\", \"counterpart\", \"register\", and \"nuance\" (1 concise sentence on cultural/metaphorical resonance).\n"
            "- \"synthesis_en\": 1-2 crisp sentences synthesizing the three concepts in English.\n"
            "- \"synthesis_vi\": 1-2 natural, idiomatic sentences synthesizing the three concepts in Tiếng Việt.\n"
            "- \"untranslatable_insight\": 1 concise sentence explaining a subtle emotional, relational, or philosophical shade between English and Vietnamese in this triad."
        )

        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert English-Vietnamese philosophical and literary translator. "
                        "Output ONLY strict JSON matching the requested schema."
                    )
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.55,
            max_tokens=420
        )

        raw = response.choices[0].message["content"].strip()
        if raw.startswith("```"):
            raw = raw.strip("`").replace("json\n", "", 1).strip()
        parsed = json.loads(raw)

        return jsonify({
            "triad": [w1, w2, w3],
            "primary_operator": primary_op,
            "concepts": parsed.get("concepts", [])[:3],
            "synthesis_en": str(parsed.get("synthesis_en") or "").strip(),
            "synthesis_vi": str(parsed.get("synthesis_vi") or "").strip(),
            "untranslatable_insight": str(parsed.get("untranslatable_insight") or "").strip()
        }), 200

    except Exception as e:
        print(f"🔥 Bilingual bridge error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/api/system-status', methods=['GET'])
def api_system_status():
    """
    Module 27 — System Health, Telemetry & 27-Module Capability Manifest:
    reports live integration readiness, ledger/taxonomy coverage metrics,
    and active API routes across Tiers 1–5 (zero extra LLM calls).
    """
    try:
        constellation = build_semantic_constellation(limit_nodes=5, limit_edges=5)
        firestore_ready = globals().get("db") is not None

        integrations = {
            "openai_configured": bool(os.environ.get("OPENAI_API_KEY", "").strip()),
            "pillow_card_renderer": bool(PIL_AVAILABLE),
            "firebase_firestore": firestore_ready,
            "sheets_webhook_configured": bool(os.environ.get("SHEETS_WEBHOOK_URL", "").strip()),
            "bluesky_atproto_configured": bool(
                os.environ.get("BLUESKY_HANDLE", "").strip()
                and os.environ.get("BLUESKY_APP_PASSWORD", "").strip()
            ),
        }

        telemetry = {
            "total_runs_indexed": constellation.get("total_runs_indexed", 0),
            "unique_concepts_seen": constellation.get("unique_concepts_seen", 0),
            "visited_domain_count": constellation.get("visited_domain_count", 0),
            "total_domain_count": constellation.get("total_domain_count", 31),
        }

        manifest = {
            "tier_1_core_and_operators": [
                "/process",
                "/re-synthesize",
                "/suggest-neighbors",
                "/bridge-catalysts",
                "/solve-third-corner",
                "/bisect-edge",
            ],
            "tier_2_structural_lenses": [
                "tension",
                "paradox",
                "equilibrium",
                "temporal",
                "register_drift",
                "black_swan",
                "boundary_stress",
            ],
            "tier_3_graph_and_epistemology": [
                "/api/constellation",
                "/audit-chain-identity",
                "axiology",
                "turing_mirror",
            ],
            "tier_4_radiance_visuals": [
                "/generate-image",
                "/radiance-matrix",
                "/radiance-alt-text",
                "/radiance-card",
                "/og-image",
            ],
            "tier_5_publishing_and_export": [
                "/bluesky-reply",
                "/bluesky-reply-variants",
                "/bluesky-thread",
                "/publish-bluesky",
                "/format-essay-brief",
                "/share-package",
                "/export-triad-json",
                "/batch-triads",
                "/bilingual-bridge",
                "/api/system-status",
            ],
        }

        return jsonify({
            "status": "operational",
            "roadmap_version": "27/27 Modules Complete",
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "integrations": integrations,
            "telemetry": telemetry,
            "capabilities": manifest,
        }), 200

    except Exception as e:
        print(f"🔥 System status error: {str(e)}", flush=True)
        return jsonify({"status": "degraded", "error": str(e)}), 500

# 6E. LIVE NEWS-TO-TRIAD EXTRACTOR & FREE RSS RADAR
@app.route('/extract-triad', methods=['POST'])
def extract_triad():
    try:
        data = request.get_json(force=True)
        source_text = (data.get('text') or '').strip()
        if not source_text:
            return jsonify({"error": "Paste a headline, post, or paragraph first."}), 400

        prompt = (
            f"Text:\n{source_text[:1800]}\n\n"
            "Extract the 3 most structurally distinct, high-tension nouns or short noun phrases "
            "(1–3 words each) from this text so they can be triangulated in a conceptual synthesis engine.\n"
            "Rules:\n"
            "- Return ONLY valid JSON with a single key \"nouns\" containing an array of exactly 3 strings.\n"
            "- Choose concrete concepts, actors, forces, or phenomena—avoid generic filler words.\n"
            "- Example: {\"nouns\": [\"artificial intelligence\", \"labor market\", \"regulatory lag\"]}"
        )

        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You extract 3 distinct conceptual nouns or short noun phrases in strict JSON."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.4,
            max_tokens=100
        )

        raw = response.choices[0].message["content"].strip()
        if raw.startswith("```"):
            raw = raw.strip("`").replace("json\n", "", 1).strip()
        parsed = json.loads(raw)
        nouns = [str(n).strip() for n in parsed.get("nouns", []) if str(n).strip()][:3]

        if len(nouns) < 3:
            return jsonify({"error": "Could not isolate three distinct concepts. Try a slightly longer snippet."}), 400

        return jsonify({"nouns": nouns}), 200

    except Exception as e:
        print(f"🔥 Extract triad error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500


@app.route('/api/news-feed', methods=['GET'])
def api_news_feed():
    feeds = [
        ("NPR News", "https://" + "feeds.npr.org/1001/rss.xml"),
        ("BBC World", "https://" + "feeds.bbci.co.uk/news/world/rss.xml"),
        ("ScienceDaily", "https://" + "www.sciencedaily.com/rss/top/science.xml"),
    ]
    items = []
    headers = {"User-Agent": "ContextFinder/1.0"}

    for source_name, feed_url in feeds:
        try:
            resp = requests.get(feed_url, headers=headers, timeout=8)
            if not resp.ok:
                continue
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:4]:
                title = (item.findtext("title") or "").strip()
                desc = (item.findtext("description") or "").strip()
                clean_desc = ""
                in_tag = False
                for ch in desc:
                    if ch == "<":
                        in_tag = True
                    elif ch == ">":
                        in_tag = False
                    elif not in_tag:
                        clean_desc += ch
                clean_desc = " ".join(clean_desc.split())[:220]
                if title:
                    items.append({
                        "source": source_name,
                        "title": title,
                        "summary": clean_desc
                    })
        except Exception as e:
            print(f"[News Feed] Skipped {source_name}: {e}", flush=True)

    return jsonify({"items": items[:10]}), 200

# 7. LEDGER API & EXPORT ROUTES
@app.route('/api/ledger', methods=['GET'])
def api_ledger():
    try:
        data = get_ledger_data(limit=250)
        return jsonify(data), 200
    except Exception as e:
        print(f"🔥 Ledger API error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/export-ledger', methods=['GET'])
def export_ledger():
    try:
        csv_data = export_ledger_csv(table="interactions")
        return Response(
            csv_data,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=context_finder_ledger.csv"}
        )
    except Exception as e:
        print(f"🔥 Ledger export error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

@app.route('/export-candidates', methods=['GET'])
def export_candidates():
    try:
        csv_data = export_ledger_csv(table="candidates")
        return Response(
            csv_data,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=context_finder_candidates.csv"}
        )
    except Exception as e:
        print(f"🔥 Candidate export error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500
@app.route('/api/constellation', methods=['GET'])
def api_constellation():
    """
    Returns the weighted concept co-occurrence graph, dominant operator affinities,
    and unexplored 31-domain frontiers mined from the persistent ledger.
    """
    try:
        limit_nodes = int(request.args.get('nodes', 24))
        limit_edges = int(request.args.get('edges', 36))
        graph = build_semantic_constellation(
            limit_nodes=max(5, min(limit_nodes, 60)),
            limit_edges=max(5, min(limit_edges, 100)),
        )
        return jsonify(graph), 200
    except Exception as e:
        print(f"🔥 Constellation graph error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500
@app.route('/audit-chain-identity', methods=['POST', 'OPTIONS'])
def audit_chain_identity():
    """
    Audits a chronological sequence of rolling Stream Mode triads for Ship-of-Theseus
    concept turnover vs. 31-domain lineage continuity.
    """
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        return response, 200

    try:
        data = request.get_json(force=True)
        sequence = data.get('sequence') or data.get('chain') or []
        if not isinstance(sequence, list) or len(sequence) == 0:
            return jsonify({"error": "A non-empty list of triads ('sequence') is required."}), 400

        audit = audit_stream_chain_identity(sequence)
        return jsonify(audit), 200
    except Exception as e:
        print(f"🔥 Chain identity audit error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

# 7B. RADIANCE GALLERY PERSISTENCE
@app.route('/api/ledger/save-radiance', methods=['POST'])
def save_radiance_artwork():
    try:
        data = request.get_json(force=True)
        w1 = (data.get('w1') or '').strip()
        w2 = (data.get('w2') or '').strip()
        w3 = (data.get('w3') or '').strip()
        image_url = (data.get('image_url') or '').strip()
        radiance_prompt = (data.get('radiance_prompt') or '').strip()
        radiance_lens = (data.get('radiance_lens') or 'Mirror of Becoming').strip()

        if not (w1 and w2 and w3 and image_url):
            return jsonify({"error": "Missing triad or image_url."}), 400

        raw_bytes = b""
        if image_url.startswith("data:image"):
            raw_bytes = base64.b64decode(image_url.split(",", 1)[1])
        else:
            img_resp = requests.get(image_url, timeout=20)
            if img_resp.ok:
                raw_bytes = img_resp.content

        # Compress to high-quality JPEG (~250 KB) so Apps Script webhook saves reliably
        img_b64 = ""
        ext = "png"
        if raw_bytes and PIL_AVAILABLE:
            pil_img = Image.open(BytesIO(raw_bytes)).convert("RGB")
            out_buf = BytesIO()
            pil_img.save(out_buf, format="JPEG", quality=85, optimize=True)
            img_b64 = base64.b64encode(out_buf.getvalue()).decode("utf-8")
            ext = "jpg"
        elif raw_bytes:
            img_b64 = base64.b64encode(raw_bytes).decode("utf-8")

        webhook_url = os.environ.get("SHEETS_WEBHOOK_URL", "").strip()
        saved_url = image_url

        if not webhook_url:
            print("⚠️ SHEETS_WEBHOOK_URL is empty on Render!", flush=True)

        if webhook_url and img_b64:
            payload = {
                "action": "save_radiance_art",
                "noun_1": w1,
                "noun_2": w2,
                "noun_3": w3,
                "radiance_lens": radiance_lens,
                "radiance_prompt": radiance_prompt,
                "image_base64": img_b64,
                "filename": f"Radiance_{w1}_{w2}_{w3}.{ext}".replace(" ", "_")
            }
            gs_resp = requests.post(webhook_url, json=payload, timeout=30)
            print(f"[Save Radiance] Sheets status={gs_resp.status_code} body={gs_resp.text[:200]}", flush=True)
            if gs_resp.ok:
                res_json = gs_resp.json()
                if res_json.get("drive_image_url"):
                    saved_url = res_json["drive_image_url"]

        return jsonify({"status": "saved", "image_url": saved_url}), 200

    except Exception as e:
        print(f"🔥 Save Radiance error: {str(e)}", flush=True)
        return jsonify({"error": str(e)}), 500

from functools import wraps
from flask import jsonify, request
import firebase_admin
from firebase_admin import auth, credentials, firestore

# Initialize Firebase Admin once using Render env var or local service account file
if not firebase_admin._apps:
    cred_json = os.environ.get("FIREBASE_CREDENTIALS_JSON", "").strip()
    cred_path = os.environ.get("FIREBASE_CREDENTIALS_PATH", "").strip()
    if cred_json:
        cred = credentials.Certificate(json.loads(cred_json))
        firebase_admin.initialize_app(cred)
    elif cred_path and os.path.exists(cred_path):
        cred = credentials.Certificate(cred_path)
        firebase_admin.initialize_app(cred)
    else:
        firebase_admin.initialize_app()

db = firestore.client()


def require_firebase_user(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"status": "error", "message": "Missing Bearer token"}), 401
        id_token = auth_header.split("Bearer ", 1)[1].strip()
        try:
            decoded = auth.verify_id_token(id_token)
            request.firebase_user = decoded
        except Exception as exc:
            return jsonify({"status": "error", "message": f"Invalid token: {exc}"}), 401
        return fn(*args, **kwargs)
    return wrapper


def _user_favorites_col(uid: str):
    return db.collection("users").document(uid).collection("favorites")


@app.route("/api/favorites", methods=["GET"])
@require_firebase_user
def list_favorites():
    uid = request.firebase_user["uid"]
    docs = (
        _user_favorites_col(uid)
        .order_by("saved_at", direction=firestore.Query.DESCENDING)
        .limit(200)
        .stream()
    )
    items = []
    for doc in docs:
        data = doc.to_dict() or {}
        data["id"] = doc.id
        items.append(data)
    return jsonify({"status": "ok", "favorites": items})


@app.route("/api/favorites/save", methods=["POST"])
@require_firebase_user
def save_favorite():
    uid = request.firebase_user["uid"]
    payload = request.get_json(force=True, silent=True) or {}

    word_1 = (payload.get("word_1") or "").strip()
    word_2 = (payload.get("word_2") or "").strip()
    word_3 = (payload.get("word_3") or "").strip()
    tier_1 = (payload.get("tier_1") or "").strip()
    tier_2 = (payload.get("tier_2") or "").strip()
    tier_3 = (payload.get("tier_3") or "").strip()
    operator = (payload.get("operator") or "").strip()
    radiance_url = (payload.get("radiance_url") or "").strip()
    radiance_lens = (payload.get("radiance_lens") or "").strip()

    if not (word_1 and word_2 and word_3):
        return jsonify({"status": "error", "message": "Triad words are required"}), 400

    record = {
        "word_1": word_1,
        "word_2": word_2,
        "word_3": word_3,
        "tier_1": tier_1,
        "tier_2": tier_2,
        "tier_3": tier_3,
        "operator": operator,
        "radiance_url": radiance_url,
        "radiance_lens": radiance_lens,
        "saved_at": firestore.SERVER_TIMESTAMP,
    }
    doc_ref = _user_favorites_col(uid).document()
    doc_ref.set(record)
    return jsonify({"status": "ok", "id": doc_ref.id})


@app.route("/api/favorites/<fav_id>", methods=["DELETE"])
@require_firebase_user
def delete_favorite(fav_id):
    uid = request.firebase_user["uid"]
    doc_ref = _user_favorites_col(uid).document(fav_id)
    if not doc_ref.get().exists:
        return jsonify({"status": "error", "message": "Favorite not found"}), 404
    doc_ref.delete()
    return jsonify({"status": "ok", "id": fav_id})


@app.route("/api/stream-chains", methods=["GET"])
def api_get_stream_chains():
    firestore_db = globals().get("db")
    if firestore_db is None:
        return jsonify({"chains": []}), 200

    uid = _resolve_optional_firebase_uid()
    chains_by_id = {}

    try:
        if uid:
            user_docs = (
                firestore_db.collection("users")
                .document(uid)
                .collection("stream_chains")
                .stream()
            )
            for doc in user_docs:
                item = doc.to_dict() or {}
                cid = item.get("chain_id") or doc.id
                item["chain_id"] = cid
                chains_by_id[cid] = item

        anon_docs = firestore_db.collection("stream_chains").stream()
        for doc in anon_docs:
            item = doc.to_dict() or {}
            cid = item.get("chain_id") or doc.id
            if cid not in chains_by_id:
                item["chain_id"] = cid
                chains_by_id[cid] = item
    except Exception as exc:
        print(f"[GET /api/stream-chains Warning]: {exc}", flush=True)

    sorted_chains = sorted(
        chains_by_id.values(),
        key=lambda c: str(c.get("created_at") or ""),
        reverse=True,
    )
    return jsonify({"chains": sorted_chains[:30], "uid": uid}), 200

# ==============================================================================
# WAVE 2 — MODULE 28: TYPED "TRAPDOOR" NAVIGATION
# ==============================================================================
@app.route("/trapdoors", methods=["POST"])
def trapdoors():
    try:
        data = request.get_json(silent=True) or {}
        words = data.get("variables") or [data.get("w1", ""), data.get("w2", ""), data.get("w3", "")]
        words = [str(w).strip() for w in words if str(w).strip()]
        if len(words) != 3:
            return jsonify({"error": "Provide exactly 3 concepts."}), 400

        primary_op = data.get("primary_operator", "FORGE")
        secondary_op = data.get("secondary_operator", "BIND")
        result = generate_typed_trapdoors(words, primary_operator=primary_op, secondary_operator=secondary_op)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ==============================================================================
# WAVE 2 — MODULE 30: CROSS-DOMAIN ISOMORPHISM ENGINE
# ==============================================================================
@app.route("/isomorphism", methods=["POST"])
def isomorphism():
    try:
        data = request.get_json(silent=True) or {}
        words = data.get("variables") or [data.get("w1", ""), data.get("w2", ""), data.get("w3", "")]
        words = [str(w).strip() for w in words if str(w).strip()]
        if len(words) != 3:
            return jsonify({"error": "Provide exactly 3 concepts."}), 400

        primary_op = data.get("primary_operator", "FORGE")
        secondary_op = data.get("secondary_operator", "BIND")
        result = find_cross_domain_isomorphism(words, primary_operator=primary_op, secondary_operator=secondary_op)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ==============================================================================
# WAVE 2 — MODULE 29: EPISTEMIC DESCENT TRACKER (L0 -> L3)
# ==============================================================================
@app.route("/epistemic-depth", methods=["POST"])
def epistemic_depth():
    try:
        data = request.get_json(silent=True) or {}
        words = data.get("variables") or [data.get("w1", ""), data.get("w2", ""), data.get("w3", "")]
        words = [str(w).strip() for w in words if str(w).strip()]
        if len(words) != 3:
            return jsonify({"error": "Provide exactly 3 concepts."}), 400

        step_index = data.get("step_index", 0)
        chain_history = data.get("chain_history", [])
        result = classify_epistemic_depth(words, step_index=step_index, chain_history=chain_history)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ==============================================================================
# WAVE 2 — MODULE 32: MÜNCHHAUSEN JUSTIFICATION GRAPH
# ==============================================================================
@app.route("/munchhausen-audit", methods=["POST"])
def munchhausen_audit():
    try:
        data = request.get_json(silent=True) or {}
        chain = data.get("chain", [])
        if not chain or not isinstance(chain, list):
            return jsonify({"error": "Provide a list of triads in 'chain'."}), 400

        result = audit_munchhausen_graph(chain)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ==============================================================================
# WAVE 2 — MODULE 31: BOUNDARY DISSOLUTION MICRO-SANDBOX
# ==============================================================================
@app.route("/boundary-sandbox", methods=["POST"])
def boundary_sandbox():
    try:
        data = request.get_json(silent=True) or {}
        words = data.get("variables") or [data.get("w1", ""), data.get("w2", ""), data.get("w3", "")]
        words = [str(w).strip() for w in words if str(w).strip()]
        if len(words) != 3:
            return jsonify({"error": "Provide exactly 3 concepts."}), 400

        parameter_pct = data.get("parameter_pct", 50)
        archetype = data.get("archetype")
        result = simulate_boundary_dissolution(words, parameter_pct=parameter_pct, archetype=archetype)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
# ==============================================================================
# WAVE 3 — MODULE 33: SEMANTIC WORMHOLE NAVIGATION
# ==============================================================================
@app.route("/wormhole", methods=["POST"])
def semantic_wormhole():
    try:
        data = request.get_json(silent=True) or {}
        words = data.get("variables") or [data.get("w1", ""), data.get("w2", ""), data.get("w3", "")]
        words = [str(w).strip() for w in words if str(w).strip()]
        if len(words) != 3:
            return jsonify({"error": "Provide exactly 3 concepts."}), 400

        primary_operator = data.get("primary_operator", "FORGE")
        fold_rigor = data.get("fold_rigor", 0.75)
        result = compute_semantic_wormhole(words, primary_operator=primary_operator, fold_rigor=fold_rigor)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# 8. START THE SERVER
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
