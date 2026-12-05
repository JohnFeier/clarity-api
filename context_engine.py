import os
import openai
from taxonomy_engine import (
    lookup_nouns,
    log_interaction,
    VERTICAL_OPERATORS,
    compute_triad_tension,
    detect_triad_paradox,
    compute_triad_equilibrium,
    analyze_temporal_shift,
    detect_register_drift,
    detect_black_swan_fragility,
    analyze_boundary_stress,
    triangulate_axiology,
    evaluate_epistemic_turing_mirror,
)

openai.api_key = os.getenv("OPENAI_API_KEY")

VALID_LENSES = {"standard", "academic", "anglosphere", "haiku"}

BASE_SYSTEM_PROMPT = (
    "You are Clarity, the analytical synthesis engine of Context Finder. "
    "You reason inside a structured 31-domain semantic map (the Nominal Universe). "
    "Keep horizontal noun structures strictly separate from vertical verb forces. "
    "Use assigned domain coordinates to escape clichés and uncover non-obvious structural connections. "
    "Write crisp, objective, insightful prose without fluff."
)

LENS_SYSTEM_PROMPTS = {
    "standard": BASE_SYSTEM_PROMPT,
    "academic": (
        f"{BASE_SYSTEM_PROMPT} "
        "Operate in Academic Mode: prioritize conceptual precision, causal mechanisms, "
        "and theoretical clarity across systems, social, or epistemological structures."
    ),
    "anglosphere": (
        f"{BASE_SYSTEM_PROMPT} "
        "Operate in Anglosphere ESL Contextual Mode for Vietnamese learners preparing for Western "
        "universities, workplaces, and everyday life. Go beyond dictionary definitions: highlight "
        "unspoken Western social subtext, common Vietnamese literal-translation traps, and how "
        "meaning shifts between casual campus speech and formal/professional registers. "
        "Keep tier outputs in clear, natural English unless the input triad itself is in Vietnamese."
    ),
    "haiku": (
        "You are a precision poetic compression engine. Distill the three input concepts and their "
        "active vertical operator into two parts only:\n"
        "1. A traditional 3-line haiku (5-7-5 syllables) where Line 1 embodies Concept 1, "
        "Line 2 embodies Concept 2 with a clear 'cutting' turn, and Line 3 embodies Concept 3 "
        "resolving around the Focal Star.\n"
        "2. Exactly ONE concise paragraph (maximum 45 words) explaining the hidden tension "
        "captured by the turn. Do not write multiple paragraphs, bullet lists, or headers."
    ),
}




def _resolve_system_prompt(lens: str) -> str:
    return LENS_SYSTEM_PROMPTS.get(lens, BASE_SYSTEM_PROMPT)


def get_synthesis(prompt, max_tokens=120, lens="standard"):
    try:
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": _resolve_system_prompt(lens)
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=max_tokens
        )
        return response.choices[0].message["content"].strip()
    except Exception as e:
        print(f"[Clarity Engine Error]: {e}")
        return "Connection pending..."

def _has_non_ascii(text):
    return any(ord(ch) > 127 for ch in (text or ""))


def _non_english_register_note(profiles):
    """Adds cultural/linguistic grounding when any input concept contains non-English characters."""
    nouns = [str(p.get("noun", "")).strip() for p in (profiles or []) if p.get("noun")]
    if not any(_has_non_ascii(n) for n in nouns):
        return ""
    return (
        " Cultural & Linguistic Register: One or more concepts use non-English/Tiếng Việt phrasing. "
        "Honor their lived cultural and emotional meaning directly rather than flattening them into "
        "rigid literal English glosses."
    )


def _generate_bilingual_note(profiles, tier_3, selected_lens="standard"):
    """Produces a crisp English + Tiếng Việt cultural nuance note explaining key semantic shifts."""
    nouns = [str(p.get("noun", "")).strip() for p in (profiles or []) if p.get("noun")]
    triad_label = " • ".join(nouns) if nouns else "this triad"

    prompt = (
        f"Triad: {triad_label}\n"
        f"Lens: {selected_lens}\n"
        f"Core Synthesis: {tier_3}\n\n"
        "In 2 short sentences (under 55 words total), explain the cultural or emotional nuance "
        "connecting these concepts between English and Tiếng Việt—highlighting any Vietnamese term or "
        "idiomatic shade of meaning (with accurate diacritics) that enriches the synthesis."
    )

    try:
        return get_synthesis(prompt, max_tokens=110, lens=selected_lens)
    except Exception:
        return ""


def _detect_triad_roles(profiles):
    """Determines whether each word in the 3-word triad acts as a NOUN (horizontal) or VERB (vertical) in context."""
    words = [p["noun"] for p in profiles]
    kumu_hints = [
        f"{p['noun']} (in_kumu={p['source'] == 'kumu_taxonomy'}, domains={', '.join(p['domains'])})"
        for p in profiles
    ]
    prompt = (
        f"Triad: {words[0]}, {words[1]}, {words[2]}\n"
        f"Taxonomy metadata: {'; '.join(kumu_hints)}\n\n"
        "Classify the active grammatical role of each of the 3 words when read together as a triad.\n"
        "Rules:\n"
        "- Abstract ideas (e.g., capitalism, tradition, trust as an institution) are NOUN.\n"
        "- Words expressing an action, force, or transformation (e.g., erode, betray, accelerate, or 'trust' used as an action between two nouns) are VERB.\n"
        "Output ONLY three comma-separated labels from {NOUN, VERB} in exact order (e.g., NOUN, NOUN, VERB)."
    )
    try:
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Output only three comma-separated labels: NOUN or VERB."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0,
            max_tokens=20
        )
        raw = response.choices[0].message["content"].strip().upper()
        parts = [p.strip() for p in raw.split(",") if p.strip() in {"NOUN", "VERB"}]
        if len(parts) == 3:
            return parts
    except Exception as e:
        print(f"[Clarity Role Detection Error]: {e}")
    return ["NOUN", "NOUN", "NOUN"]


def _classify_vertical_operators(coord_brief, tier_3, verb_hints=None):
    """Classifies the collision's dominant force-vectors into Primary and Secondary Vertical Verb Operators."""
    ops_list = ", ".join(VERTICAL_OPERATORS)
    hint_line = (
        f"Explicit Input Verb Operator(s): {', '.join(verb_hints)} (align operators closely with these forces).\n"
        if verb_hints else ""
    )
    prompt = (
        f"Coordinates:\n{coord_brief}\n\n"
        f"{hint_line}"
        f"Crystalline Synthesis:\n{tier_3}\n\n"
        f"Select the PRIMARY and SECONDARY Vertical Verb Operators from this exact list:\n{ops_list}\n\n"
        "Definitions:\n"
        "- FORGE: creation, synthesis, birth of new structure\n"
        "- ERODE: decay, dissolution, hollowing out\n"
        "- BIND: integration, alignment, trust, stabilization\n"
        "- COLLIDE: friction, disruption, acute clash\n"
        "- TRANSMIT: diffusion, exchange, amplification across boundaries\n"
        "- CONTAIN: constraint, governance, regulation, resistance\n"
        "- METABOLIZE: adaptation, reshaping, absorbing shock into evolution\n"
        "- ENDURE: continuity, cyclical recurrence, deep inertia\n\n"
        "Output ONLY two comma-separated uppercase operator names (e.g., METABOLIZE, FORGE)."
    )
    try:
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "Output only two valid uppercase operator names separated by a comma."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0,
            max_tokens=20
        )
        raw = response.choices[0].message["content"].strip().upper()
        parts = [p.strip() for p in raw.split(",") if p.strip() in VERTICAL_OPERATORS]
        primary = parts[0] if len(parts) >= 1 else "FORGE"
        secondary = parts[1] if len(parts) >= 2 and parts[1] != primary else ""
        return primary, secondary
    except Exception as e:
        print(f"[Clarity Operator Tagging Error]: {e}")
        return "FORGE", ""


def _anglosphere_focus_note(lens):
    if lens != "anglosphere":
        return ""
    return (
        " Focus on Western/Anglosphere cultural subtext, common Vietnamese learner traps, "
        "and how native speakers read this in campus vs. workplace context."
    )

def _format_coordinate_brief(profiles=None, roles=None, **kwargs):
    """Format coordinate profile dicts and funnel roles into a clean synthesis brief."""
    lines = []

    if isinstance(profiles, (list, tuple)):
        for idx, item in enumerate(profiles, start=1):
            if isinstance(item, dict):
                noun = (
                    item.get("noun")
                    or item.get("word")
                    or item.get("term")
                    or item.get("label")
                    or item.get("name")
                    or f"Concept {idx}"
                )
                domain = item.get("domain") or item.get("category") or item.get("axis") or ""
                role = item.get("role") or item.get("function") or ""
                extra = (
                    item.get("summary")
                    or item.get("context")
                    or item.get("description")
                    or item.get("note")
                    or ""
                )

                header = f"- {noun}"
                meta = [str(m).strip() for m in (domain, role) if m]
                if meta:
                    header += f" ({' | '.join(meta)})"
                if extra:
                    header += f": {str(extra).strip()}"
                lines.append(header)
            elif item:
                lines.append(f"- {str(item).strip()}")
    elif profiles:
        lines.append(f"- {str(profiles).strip()}")

    if roles:
        if isinstance(roles, dict):
            role_bits = [f"{k}: {v}" for k, v in roles.items() if v]
            if role_bits:
                lines.append("Roles -> " + "; ".join(role_bits))
        elif isinstance(roles, (list, tuple)):
            role_bits = [str(r).strip() for r in roles if str(r).strip()]
            if role_bits:
                lines.append("Roles -> " + " | ".join(role_bits))
        else:
           lines.append(f"Roles -> {str(roles).strip()}")

    for key in ("focal_star", "lens", "bilingual_note"):
        val = kwargs.get(key)
        if val:
            lines.append(f"{key}: {str(val).strip()}")

    return "\n".join(lines) if lines else "No coordinate profile details provided."


def _focal_star_note(focal_star=""):
    star = str(focal_star or "").strip()
    if not star:
        return ""
    return (
        f" Focal Star Weighting: Treat '{star}' as the gravitational center and primary stressed "
        f"concept—anchor the structural tension and final synthesis around how the other two concepts "
        f"act upon, refract, or resolve through '{star}'."
    )

def _run_triangulation_funnel(profiles, roles, lens="standard", focal_star=""):
    """3-Noun Mode: Horizontal intersection across 3 domains, followed by emergent vertical operator tagging."""
    a, b, c = profiles[0], profiles[1], profiles[2]
    coord_brief = _format_coordinate_brief(profiles, roles, focal_star=focal_star)
    anglo_note = _anglosphere_focus_note(lens)
    focal_note = _focal_star_note(focal_star)
    reg_note = _non_english_register_note(profiles)
    if lens == "haiku":
        prompt = (
            f"Semantic Map Coordinates:\n{coord_brief}\n\n"
            f"Line 1 Concept: '{a['noun']}' ({', '.join(a['domains'])})\n"
            f"Line 2 Concept (Cutting Turn): '{b['noun']}' ({', '.join(b['domains'])})\n"
            f"Line 3 Concept: '{c['noun']}' ({', '.join(c['domains'])})\n"
            f"{focal_note}{reg_note}\n\n"
            "Write ONLY the 3-line 5-7-5 haiku (one concept per line) followed by ONE concise "
            "paragraph (maximum 45 words) explaining the hidden tension."
        )
        haiku_output = get_synthesis(prompt, max_tokens=160, lens="haiku")
        primary_op, secondary_op = _classify_vertical_operators(coord_brief, haiku_output)
        return "", "", "", "", "", haiku_output, primary_op, secondary_op


    ab = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"In ONE concise sentence (under 24 words), reveal the non-obvious intersection between "
        f"'{a['noun']}' ({', '.join(a['domains'])}) and '{b['noun']}' ({', '.join(b['domains'])}).{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )
    bc = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"In ONE concise sentence (under 24 words), reveal the non-obvious intersection between "
        f"'{b['noun']}' ({', '.join(b['domains'])}) and '{c['noun']}' ({', '.join(c['domains'])}).{anglo_note}{reg_note}",        max_tokens=75,
        lens=lens
    )
    ac = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"In ONE concise sentence (under 24 words), reveal the non-obvious intersection between "
        f"'{a['noun']}' ({', '.join(a['domains'])}) and '{c['noun']}' ({', '.join(c['domains'])}).{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )

    abbc = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Intersection A-B: {ab}\nIntersection B-C: {bc}\n\n"
        f"In ONE sharp sentence (under 26 words), synthesize the structural tension where these two intersections converge.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )
    bcac = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Intersection B-C: {bc}\nIntersection A-C: {ac}\n\n"
        f"In ONE sharp sentence (under 26 words), synthesize the structural tension where these two intersections converge.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )

    tier_3 = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Convergent Synthesis 1: {abbc}\nConvergent Synthesis 2: {bcac}\n\n"
        "Synthesize this into ONE single, vivid, memorable sentence (under 30 words) that captures the deepest "
        f"truth connecting all three concepts.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )

    primary_op, secondary_op = _classify_vertical_operators(coord_brief, tier_3)
    return ab, bc, ac, abbc, bcac, tier_3, primary_op, secondary_op


def _run_operator_funnel(profiles, roles, lens="standard", focal_star=""):
    """2-Noun + 1-Verb Mode: Horizontal arithmetic (N1 ± N2) followed by Vertical Operator transformation ((N1, N2) ×/÷ V)."""
    noun_profiles = [p for p, r in zip(profiles, roles) if r == "NOUN"]
    verb_profiles = [p for p, r in zip(profiles, roles) if r == "VERB"]

    n1, n2 = noun_profiles[0], noun_profiles[1]
    v = verb_profiles[0]
    coord_brief = _format_coordinate_brief(profiles, roles, focal_star=focal_star)
    anglo_note = _anglosphere_focus_note(lens)
    focal_note = _focal_star_note(focal_star)
    reg_note = _non_english_register_note(profiles)

    ab = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Horizontal Addition ({n1['noun']} + {n2['noun']}): In ONE concise sentence (under 24 words), identify what "
        f"'{n1['noun']}' ({', '.join(n1['domains'])}) and '{n2['noun']}' ({', '.join(n2['domains'])}) share structurally.{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )
    bc = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Horizontal Subtraction ({n1['noun']} - {n2['noun']}): In ONE concise sentence (under 24 words), identify the "
        f"core structural difference or tension separating '{n1['noun']}' and '{n2['noun']}'.{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )
    ac = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Vertical Operation (({n1['noun']}, {n2['noun']}) acted upon by '{v['noun']}'): In ONE concise sentence (under 24 words), "
        f"explain how the action '{v['noun']}' transforms, amplifies, or fractures the relationship between '{n1['noun']}' and '{n2['noun']}'.{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )

    abbc = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Shared Ground (N1 + N2): {ab}\nVertical Force ({v['noun']}): {ac}\n\n"
        f"In ONE sharp sentence (under 26 words), show how '{v['noun']}' alters the shared ground between '{n1['noun']}' and '{n2['noun']}'.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )
    bcac = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Structural Gap (N1 - N2): {bc}\nVertical Force ({v['noun']}): {ac}\n\n"
        f"In ONE sharp sentence (under 26 words), show how '{v['noun']}' widens or resolves the gap between '{n1['noun']}' and '{n2['noun']}'.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )

    tier_3 = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Transformation 1: {abbc}\nTransformation 2: {bcac}\n\n"
        "Synthesize this into ONE single, vivid, memorable sentence (under 30 words) capturing the exact reality event "
        f"produced when '{v['noun']}' acts upon '{n1['noun']}' and '{n2['noun']}'.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )

    primary_op, secondary_op = _classify_vertical_operators(coord_brief, tier_3, verb_hints=[v["noun"]])
    return ab, bc, ac, abbc, bcac, tier_3, primary_op, secondary_op


def _run_dual_operator_funnel(profiles, roles, lens="standard", focal_star=""):
    """1-Noun + 2-Verb Mode: Two vertical forces (V1, V2) acting simultaneously on a single horizontal anchor (N1)."""
    n1 = [p for p, r in zip(profiles, roles) if r == "NOUN"][0]
    verbs = [p for p, r in zip(profiles, roles) if r == "VERB"]
    v1, v2 = verbs[0], verbs[1]
    coord_brief = _format_coordinate_brief(profiles, roles, focal_star=focal_star)
    anglo_note = _anglosphere_focus_note(lens)
    focal_note = _focal_star_note(focal_star)
    reg_note = _non_english_register_note(profiles)

    ab = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Force 1 on Anchor ({n1['noun']} × {v1['noun']}): In ONE concise sentence (under 24 words), explain what happens "
        f"when '{v1['noun']}' acts directly upon '{n1['noun']}' ({', '.join(n1['domains'])}).{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )
    bc = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Force 2 on Anchor ({n1['noun']} × {v2['noun']}): In ONE concise sentence (under 24 words), explain what happens "
        f"when '{v2['noun']}' acts directly upon '{n1['noun']}' ({', '.join(n1['domains'])}).{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )
    ac = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Operator Collision ({v1['noun']} vs. {v2['noun']}): In ONE concise sentence (under 24 words), reveal whether "
        f"'{v1['noun']}' and '{v2['noun']}' reinforce, sequence, or counteract each other as forces.{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )

    abbc = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Action 1: {ab}\nAction 2: {bc}\n\n"
        f"In ONE sharp sentence (under 26 words), synthesize the push-and-pull created when both forces act on '{n1['noun']}'.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )
    bcac = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Action 2: {bc}\nForce Dynamic: {ac}\n\n"
        f"In ONE sharp sentence (under 26 words), show which force dominates '{n1['noun']}' over time and why.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )

    tier_3 = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Resulting Dynamic 1: {abbc}\nResulting Dynamic 2: {bcac}\n\n"
        "Synthesize this into ONE single, vivid, memorable sentence (under 30 words) capturing the fate of "
        f"'{n1['noun']}' caught between '{v1['noun']}' and '{v2['noun']}'.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )

    primary_op, secondary_op = _classify_vertical_operators(coord_brief, tier_3, verb_hints=[v1["noun"], v2["noun"]])
    return ab, bc, ac, abbc, bcac, tier_3, primary_op, secondary_op


def _run_pure_dynamics_funnel(profiles, roles, lens="standard", focal_star=""):
    """3-Verb Mode: Maps pure transformation mechanics across three vertical forces (V1, V2, V3)."""
    v1, v2, v3 = profiles[0], profiles[1], profiles[2]
    coord_brief = _format_coordinate_brief(profiles, roles, focal_star=focal_star)
    anglo_note = _anglosphere_focus_note(lens)
    focal_note = _focal_star_note(focal_star)
    reg_note = _non_english_register_note(profiles)

    ab = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Force Pairing 1 ({v1['noun']} × {v2['noun']}): In ONE concise sentence (under 24 words), explain how the action "
        f"'{v1['noun']}' triggers, amplifies, or resists '{v2['noun']}'.{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )
    bc = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Force Pairing 2 ({v2['noun']} × {v3['noun']}): In ONE concise sentence (under 24 words), explain how the action "
        f"'{v2['noun']}' leads into, collides with, or resolves into '{v3['noun']}'.{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )
    ac = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Arc from '{v1['noun']}' to '{v3['noun']}': In ONE concise sentence (under 24 words), reveal the structural shift "
        f"between initiating with '{v1['noun']}' and arriving at '{v3['noun']}'.{anglo_note}{reg_note}",
        max_tokens=75,
        lens=lens
    )

    abbc = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"First Transition: {ab}\nSecond Transition: {bc}\n\n"
        f"In ONE sharp sentence (under 26 words), identify the causal chain or feedback loop linking all three actions.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )
    bcac = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Second Transition: {bc}\nOverall Arc: {ac}\n\n"
        f"In ONE sharp sentence (under 26 words), identify the deeper law of change governing this three-step dynamic.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )

    tier_3 = get_synthesis(
        f"Semantic Map Coordinates:\n{coord_brief}\n\n"
        f"Causal Chain: {abbc}\nGoverning Law: {bcac}\n\n"
        "Synthesize this into ONE single, vivid, memorable sentence (under 30 words) expressing the universal cycle "
        f"defined by '{v1['noun']}', '{v2['noun']}', and '{v3['noun']}'.{anglo_note}{focal_note}{reg_note}",
        max_tokens=85,
        lens=lens
    )

    primary_op, secondary_op = _classify_vertical_operators(
        coord_brief, tier_3, verb_hints=[v1["noun"], v2["noun"], v3["noun"]]
    )
    return ab, bc, ac, abbc, bcac, tier_3, primary_op, secondary_op


def run_clarity_funnel(noun1, noun2=None, noun3=None, lens="standard", bilingual_notes=False, focal_star=None, era_tag=""):
    # Support both run_clarity_funnel(["a", "b", "c"]) and run_clarity_funnel("a", "b", "c")
    if isinstance(noun1, (list, tuple)):
        if len(noun1) < 3:
            raise ValueError("run_clarity_funnel requires 3 words.")
        nouns = [str(v).strip() for v in noun1[:3]]
    else:
        if noun2 is None or noun3 is None:
            raise ValueError("run_clarity_funnel requires 3 words.")
        nouns = [str(noun1).strip(), str(noun2).strip(), str(noun3).strip()]

    # Normalize focal_star so it always matches one of the three active concepts
    active_focal = nouns[0]
    if focal_star:
        candidate = str(focal_star).strip()
        for w in nouns:
            if w.lower() == candidate.lower():
                active_focal = w
                break

    selected_lens = lens if lens in VALID_LENSES else "standard"
    profiles = lookup_nouns(nouns)
    roles = _detect_triad_roles(profiles)
    verb_count = roles.count("VERB")

    if verb_count == 0:
        funnel_mode = "triangulation"
        ab, bc, ac, abbc, bcac, tier_3, primary_op, secondary_op = _run_triangulation_funnel(
            profiles, roles, lens=selected_lens, focal_star=active_focal
        )
    elif verb_count == 1:
        funnel_mode = "operator"
        ab, bc, ac, abbc, bcac, tier_3, primary_op, secondary_op = _run_operator_funnel(
            profiles, roles, lens=selected_lens, focal_star=active_focal
        )
    elif verb_count == 2:
        funnel_mode = "dual_operator"
        ab, bc, ac, abbc, bcac, tier_3, primary_op, secondary_op = _run_dual_operator_funnel(
            profiles, roles, lens=selected_lens, focal_star=active_focal
        )
    else:
        funnel_mode = "pure_dynamics"
        ab, bc, ac, abbc, bcac, tier_3, primary_op, secondary_op = _run_pure_dynamics_funnel(
            profiles, roles, lens=selected_lens, focal_star=active_focal
        )

    bilingual_note = _generate_bilingual_note(profiles, tier_3, selected_lens) if bilingual_notes else ""

    # Log the (X, Y) coordinate and funnel_mode into interactions.db
    tier_1_log = f"[{funnel_mode.upper()}|{selected_lens.upper()}|★{active_focal}] AB: {ab} | BC: {bc} | AC: {ac}"
    tier_2_log = f"[{funnel_mode.upper()}|{selected_lens.upper()}|★{active_focal}] ABBC: {abbc} | BCAC: {bcac}"
    log_interaction(
        profiles,
        tier_1_log,
        tier_2_log,
        tier_3,
        primary_operator=primary_op,
        secondary_operator=secondary_op,
        funnel_mode=funnel_mode
    )

    tension_data = compute_triad_tension(profiles)
    paradox_data = detect_triad_paradox(
        profiles,
        primary_operator=primary_op,
        secondary_operator=secondary_op,
        tension_data=tension_data
    )
    equilibrium_data = compute_triad_equilibrium(
        profiles,
        focal_star=active_focal,
        primary_operator=primary_op
    )
    temporal_data = analyze_temporal_shift(
        profiles,
        primary_operator=primary_op,
        era_tag=era_tag
    )
    register_data = detect_register_drift(
        profiles,
        lens=selected_lens,
        bilingual_notes=bilingual_notes
    )
    black_swan_data = detect_black_swan_fragility(
        profiles,
        primary_operator=primary_op,
        secondary_operator=secondary_op
    )
    boundary_data = analyze_boundary_stress(
        profiles,
        primary_operator=primary_op,
        focal_star=active_focal,
        tension_data=tension_data
    )
    axiology_data = triangulate_axiology(
        profiles,
        primary_operator=primary_op
    )
    turing_mirror_data = evaluate_epistemic_turing_mirror(
        profiles,
        funnel_mode=funnel_mode,
        primary_operator=primary_op
    )
    return {
        "tier_1": {
            "ab": ab,
            "bc": bc,
            "ac": ac
        },
        "tier_2": {
            "abbc": abbc,
            "bcac": bcac
        },
        "tier_3": tier_3,
        "focal_star": active_focal,
        "funnel_mode": funnel_mode,
        "lens": selected_lens,
        "bilingual_note": bilingual_note,
        "roles": roles,
        "taxonomy": profiles,
        "operators": {
            "primary": primary_op,
            "secondary": secondary_op
        },
       "tension": tension_data,
        "paradox": paradox_data,
        "equilibrium": equilibrium_data,
        "temporal": temporal_data,
        "register_drift": register_data,
        "black_swan": black_swan_data,
        "boundary_stress": boundary_data,
        "axiology": axiology_data,
        "turing_mirror": turing_mirror_data
    }