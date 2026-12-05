import openai
import os

# Initialize API Key
openai.api_key = os.environ.get("OPENAI_API_KEY")

# --- Radiant Signatures (Your Interpretive Lenses, mapped to the 8 Vertical Operators) ---
RADIANT_SIGNATURES = [
    {
        "operator": "FORGE",
        "name": "Mirror of Becoming",
        "perspective": "Internal",
        "time": "Present",
        "agency": "Emergent",
        "scale": "Meso",
        "emotion": "Hope",
        "modality": "Embodied",
        "logic": "Analogical",
        "visual_motif": "Luminous gestation, molten light crystallizing into new architecture",
        "visual_style": (
            "Luminous chiaroscuro oil painting blended with sacred glasswork; warm molten gold, "
            "amber, and deep teal shadows; upward spiral composition where raw elements coalesce "
            "into glowing crystalline structures; radiant volumetric light."
        )
    },
    {
        "operator": "ERODE",
        "name": "Ecliptic Memory",
        "perspective": "Meta",
        "time": "Past",
        "agency": "Passive",
        "scale": "Macro",
        "emotion": "Longing",
        "modality": "Conceptual",
        "logic": "Metaphorical",
        "visual_motif": "Weathered stone, dissolving edges, twilight eclipse over receding forms",
        "visual_style": (
            "Atmospheric poetic realism with wind-eroded sandstone, drifting ash, and oxidized copper; "
            "muted twilight indigo, slate grey, and pale silver eclipse halo; receding horizon lines "
            "and dissolving silhouettes evoking impermanence."
        )
    },
    {
        "operator": "COLLIDE",
        "name": "Catalyst Loop",
        "perspective": "External",
        "time": "Future",
        "agency": "Active",
        "scale": "Micro",
        "emotion": "Excitement",
        "modality": "Visual",
        "logic": "Causal",
        "visual_motif": "Intersecting shockwaves, kinetic sparks, split-hemisphere tension",
        "visual_style": (
            "High-contrast dramatic split-hemisphere composition with diagonal fault lines and kinetic shockwaves; "
            "incandescent crimson-orange sparks colliding against electric cobalt shadow; sharp architectural "
            "fracture geometry and dynamic motion."
        )
    },
    {
        "operator": "BIND",
        "name": "Harmonic Lattice",
        "perspective": "Relational",
        "time": "Present",
        "agency": "Co-creative",
        "scale": "Meso",
        "emotion": "Reverence",
        "modality": "Structural",
        "logic": "Topological",
        "visual_motif": "Interlocking golden threads, symmetrical resonance, bridged constellations",
        "visual_style": (
            "Intricate Renaissance-meets-sacred-geometry tapestry; fine luminous golden filaments weaving "
            "separate worlds into symmetrical balance; warm candlelight, emerald, and ivory palette; "
            "harmonic bridges and cymatic resonance ripples."
        )
    },
    {
        "operator": "TRANSMIT",
        "name": "Prism Current",
        "perspective": "Systemic",
        "time": "Future",
        "agency": "Conductive",
        "scale": "Macro",
        "emotion": "Wonder",
        "modality": "Acoustic-Luminous",
        "logic": "Propagative",
        "visual_motif": "Refracted spectral beams, concentric ripples carrying signal across horizons",
        "visual_style": (
            "Expansive panoramic futurist art; beams of light refracting through crystal prisms into "
            "concentric acoustic and optical waves across vast landscapes; iridescent cyan, pearl white, "
            "and solar gold; sense of effortless propagation."
        )
    },
    {
        "operator": "CONTAIN",
        "name": "Obsidian Threshold",
        "perspective": "Boundary",
        "time": "Present",
        "agency": "Restraining",
        "scale": "Meso",
        "emotion": "Stillness",
        "modality": "Architectural",
        "logic": "Deductive",
        "visual_motif": "Sacred geometric vessels, gravitational horizons holding volatile energy in equilibrium",
        "visual_style": (
            "Monumental brutalist-neoclassical architecture carved from dark obsidian and brushed bronze; "
            "concentric stone rings and taut geometric thresholds holding intense inner fire in solemn "
            "equilibrium; deep charcoal, warm alabaster, and controlled ember glow."
        )
    },
    {
        "operator": "METABOLIZE",
        "name": "Alchemical Crucible",
        "perspective": "Organic",
        "time": "Transitional",
        "agency": "Adaptive",
        "scale": "Micro-to-Macro",
        "emotion": "Renewal",
        "modality": "Living-System",
        "logic": "Dialectical",
        "visual_motif": "Bioluminescent root networks, transmuting shadow and decay into living growth",
        "visual_style": (
            "Surrealist botanical alchemy; intricate bioluminescent root and mycelial networks transforming "
            "dark volcanic soil and decayed ruins into vibrant emerald moss and blooming light; "
            "deep forest viridian, rich umber, and bioluminescent turquoise."
        )
    },
    {
        "operator": "ENDURE",
        "name": "Celestial Astrolabe",
        "perspective": "Cosmic",
        "time": "Cyclical",
        "agency": "Steadfast",
        "scale": "Macro",
        "emotion": "Serenity",
        "modality": "Archetypal",
        "logic": "Recursive",
        "visual_motif": "Concentric brass orbital rings, ancient monoliths enduring across turning eras",
        "visual_style": (
            "Timeless celestial engraving meets hyper-detailed cosmic realism; weathered granite monoliths "
            "framed by giant rotating brass astrolabe rings and star trails; deep midnight ultramarine, "
            "burnished bronze, and starlight silver; serene cyclical permanence."
        )
    }
]

OPERATOR_LENS_MAP = {sig["operator"]: sig for sig in RADIANT_SIGNATURES}
NAME_LENS_MAP = {sig["name"].lower(): sig for sig in RADIANT_SIGNATURES}


def get_signature_for_operator(primary_operator):
    """Selects the matching Radiant Signature for a given vertical operator, defaulting to Mirror of Becoming."""
    if not primary_operator:
        return RADIANT_SIGNATURES[0]
    return OPERATOR_LENS_MAP.get(primary_operator.strip().upper(), RADIANT_SIGNATURES[0])


def get_signature_by_name_or_operator(lens_name="", primary_operator=""):
    """Resolves a Radiant Signature from either its lens name or its vertical operator."""
    if lens_name and lens_name.strip().lower() in NAME_LENS_MAP:
        return NAME_LENS_MAP[lens_name.strip().lower()]
    return get_signature_for_operator(primary_operator)


def _has_non_ascii(text):
    return any(ord(ch) > 127 for ch in (text or ""))


def _translate_scene_to_english_visuals(core_synthesis, sig):
    """Translates non-English or culturally nuanced synthesis text into concrete English visual cues."""
    scene_text = (core_synthesis or "").strip()
    if not scene_text:
        return sig["visual_motif"]

    if not _has_non_ascii(scene_text):
        return scene_text

    try:
        resp = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You translate conceptual or poetic descriptions (including Vietnamese) into "
                        "vivid, concrete English visual scene descriptions for image generation. "
                        "Output ONLY 1-2 concise English sentences describing physical imagery, light, "
                        "objects, and atmosphere—no non-English words, no quotes, no meta commentary."
                    )
                },
                {
                    "role": "user",
                    "content": (
                        f"Visual Lens: {sig['name']} ({sig['visual_motif']})\n"
                        f"Source Concept: {scene_text}"
                    )
                }
            ],
            temperature=0.4,
            max_tokens=110
        )
        translated = (resp.choices[0].message.content or "").strip()
        return translated or scene_text
    except Exception:
        return scene_text


def compose_radiance_art_direction(
    primary_operator="FORGE",
    secondary_operator="",
    tension_score=50,
    equilibrium_geometry="Symmetric Triangle",
    has_paradox=False,
):
    """
    Translates the triad's structural metrics (tension, equilibrium geometry, paradox,
    and secondary operator) into deterministic cinematographic lighting, framing, and
    color-temperature art direction for Radiance image generation (zero extra LLM calls).
    """
    p_op = (primary_operator or "FORGE").strip().upper()
    s_op = (secondary_operator or "").strip().upper()
    tension = int(tension_score or 50)

    if equilibrium_geometry == "Anchor-Dominated":
        framing = "monumental low-angle wide shot centered on a towering primary monolith with two orbiting satellites"
    elif equilibrium_geometry == "Polarized Axis":
        framing = "taut two-point diagonal composition split across opposing focal poles with a luminous bridge between them"
    else:
        framing = "balanced equilateral triangular composition in crisp architectural symmetry"

    if has_paradox or tension >= 75:
        lighting = "high-contrast chiaroscuro rim lighting with dramatic refractive fault lines and volumetric light beams"
    elif tension <= 38:
        lighting = "soft diffused golden-hour ambient glow with harmonious layered translucency"
    else:
        lighting = "sculpted directional gallery lighting with balanced warm-cool specular highlights"

    secondary_textures = {
        "FORGE": "molten gold filament accretion",
        "ERODE": "weathered mineral patina and drifting dust motes",
        "BIND": "interlocking geometric glass threads",
        "COLLIDE": "prismatic fracture arcs and kinetic sparks",
        "TRANSMIT": "concentric wave ripples and luminous signal trails",
        "CONTAIN": "nested obsidian and brass astrolabe rings",
        "METABOLIZE": "iridescent organic-crystalline metamorphosis",
        "ENDURE": "timeless deep-teal stone relief with subtle gold leaf",
    }
    atmosphere = secondary_textures.get(s_op, "subtle atmospheric depth and fine painterly grain")

    return {
        "primary_operator": p_op,
        "secondary_operator": s_op,
        "framing": framing,
        "lighting": lighting,
        "atmosphere": atmosphere,
        "directive_string": f"Composition: {framing}. Lighting: {lighting}. Materiality: {atmosphere}."
    }


def build_radiance_image_prompt(
    core_synthesis,
    lens_name="",
    primary_operator="",
    secondary_operator="",
    tension_score=50,
    equilibrium_geometry="Symmetric Triangle",
    has_paradox=False,
):
    """Constructs an operator-tailored visual art direction prompt for /generate-image."""
    sig = get_signature_by_name_or_operator(lens_name=lens_name, primary_operator=primary_operator)
    visual_scene = _translate_scene_to_english_visuals(core_synthesis, sig)
    art_dir = compose_radiance_art_direction(
        primary_operator=primary_operator or sig.get("operator", "FORGE"),
        secondary_operator=secondary_operator,
        tension_score=tension_score,
        equilibrium_geometry=equilibrium_geometry,
        has_paradox=has_paradox,
    )
    return (
        f"Visual Lens: {sig['name']} ({sig['operator']} Force Vector). "
        f"Artistic Direction & Palette: {sig['visual_style']} "
        f"Symbolic Motif: {sig['visual_motif']}. "
        f"{art_dir['directive_string']} "
        f"Conceptual Scene to Depict: {visual_scene} "
        f"Ultra-detailed, museum-grade symbolic artwork, rich atmospheric depth, zero text, zero letters, zero watermarks."
    )


def run_radiance_engine(noun1, noun2, noun3, signature, secondary_operator=""):
    """
    Synthesizes three concepts into a 5-7-5 haiku (one concept per line)
    plus a single concise explanation paragraph using the operator-matched Radiance signature.
    """
    secondary_note = (
        f"- Secondary Undercurrent: {secondary_operator} (subtle counter-force in the background)\n"
        if secondary_operator else ""
    )

    non_english_input = any(_has_non_ascii(w) for w in (noun1, noun2, noun3))
    language_guidance = (
        "- Language & Cultural Register: One or more concepts use non-English/Tiếng Việt phrasing. "
        "Honor their authentic cultural and emotional nuance naturally rather than forcing stiff literal glosses. "
        "Write the response in Vietnamese if the concepts are primarily Vietnamese, or in clear poetic English "
        "with subtle parenthetical Tiếng Việt resonance where helpful.\n"
        if non_english_input else ""
    )

    prompt = f"""
Distill the relationship between **{noun1}**, **{noun2}**, and **{noun3}** through this interpretive lens:

- Signature: {signature['name']} (Force Vector: {signature.get('operator', 'FORGE')})
{secondary_note}{language_guidance}- Perspective: {signature['perspective']}
- Time Orientation: {signature['time']}
- Agency: {signature['agency']}
- Scale: {signature['scale']}
- Emotional Tone: {signature['emotion']}
- Reasoning Style: {signature['logic']}
- Visual Motif: {signature.get('visual_motif', '')}

Output ONLY two parts (no headers, no numbered lists, no bullet points):
1. A traditional 3-line haiku (strict 5-7-5 syllables):
   - Line 1 (5 syllables): embodies **{noun1}**
   - Line 2 (7 syllables): embodies **{noun2}** with a sharp poetic turn (kireji)
   - Line 3 (5 syllables): embodies **{noun3}** resolving the tension
2. A blank line, followed by ONE concise paragraph (maximum 45 words) explaining the hidden structural insight captured by the haiku's turn.
"""

    try:
        response = openai.ChatCompletion.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a precision poetic compression engine. You write strict 5-7-5 haikus "
                        "(assigning one input concept per line) followed by a single concise paragraph "
                        "under 45 words. Never use numbered lists, labels, or multiple paragraphs."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.75,
            max_tokens=180,
        )

        return response.choices[0].message.content.strip()

    except Exception as e:
        print(f"🔥 Error in Radiance Engine: {str(e)}")
        return "The radiance is currently clouded. Please try again."

POLAR_OPPOSITE_OPERATOR = {
    "FORGE": "ERODE",
    "ERODE": "FORGE",
    "BIND": "COLLIDE",
    "COLLIDE": "BIND",
    "TRANSMIT": "CONTAIN",
    "CONTAIN": "TRANSMIT",
    "METABOLIZE": "ENDURE",
    "ENDURE": "METABOLIZE",
}


def build_radiance_variation_matrix(
    core_synthesis,
    primary_operator="FORGE",
    secondary_operator="",
    tension_score=50,
    equilibrium_geometry="Symmetric Triangle",
    has_paradox=False,
):
    """
    Generates a 3-panel Radiance Prompt Matrix (Thesis / Antithesis / Synthesis)
    for a triad's core synthesis without extra LLM calls:
      1. Primary Force Panel (dominant vertical operator)
      2. Counter-Force / Shadow Panel (secondary or polar-opposing operator)
      3. Transcendent Resolution Panel (Harmonic Lattice or Celestial Astrolabe)
    """
    p_op = (primary_operator or "FORGE").strip().upper()
    if p_op not in OPERATOR_LENS_MAP:
        p_op = "FORGE"

    s_op = (secondary_operator or "").strip().upper()
    counter_op = s_op if (s_op in OPERATOR_LENS_MAP and s_op != p_op) else POLAR_OPPOSITE_OPERATOR.get(p_op, "ERODE")
    synthesis_op = "ENDURE" if p_op in {"COLLIDE", "ERODE", "METABOLIZE"} else "BIND"

    visual_scene = _translate_scene_to_english_visuals(
        core_synthesis, get_signature_for_operator(p_op)
    )

    panels = [
        ("Panel 1: Dominant Force (Thesis)", p_op, counter_op, equilibrium_geometry, has_paradox),
        ("Panel 2: Counter-Current (Antithesis)", counter_op, p_op, "Polarized Axis", True),
        ("Panel 3: Structural Resolution (Synthesis)", synthesis_op, p_op, "Symmetric Triangle", False),
    ]

    matrix = []
    for role_label, op_code, sub_op, geom, paradox_flag in panels:
        sig = get_signature_for_operator(op_code)
        art_dir = compose_radiance_art_direction(
            primary_operator=op_code,
            secondary_operator=sub_op,
            tension_score=tension_score,
            equilibrium_geometry=geom,
            has_paradox=paradox_flag,
        )
        full_prompt = (
            f"Visual Lens: {sig['name']} ({sig['operator']} Force Vector). "
            f"Artistic Direction & Palette: {sig['visual_style']} "
            f"Symbolic Motif: {sig['visual_motif']}. "
            f"{art_dir['directive_string']} "
            f"Conceptual Scene to Depict: {visual_scene} "
            f"Ultra-detailed, museum-grade symbolic artwork, rich atmospheric depth, zero text, zero letters, zero watermarks."
        )
        matrix.append({
            "panel_role": role_label,
            "operator": op_code,
            "lens_name": sig["name"],
            "visual_motif": sig["visual_motif"],
            "framing": art_dir["framing"],
            "lighting": art_dir["lighting"],
            "prompt": full_prompt,
        })

    return {
        "base_scene": visual_scene,
        "primary_operator": p_op,
        "counter_operator": counter_op,
        "synthesis_operator": synthesis_op,
        "panels": matrix,
    }

def decode_radiance_symbolism(
    nouns,
    core_synthesis="",
    lens_name="",
    primary_operator="FORGE",
    secondary_operator="",
    equilibrium_geometry="Symmetric Triangle",
):
    """
    Radiance Alt-Text & Symbolic Iconography Decoder: generates accessible, screen-reader
    alt-text (under 950 chars for Bluesky AT Protocol) plus a structured symbol legend
    mapping each triad noun and vertical operator to its visual archetype (zero LLM calls).
    """
    sig = get_signature_by_name_or_operator(lens_name=lens_name, primary_operator=primary_operator)
    p_op = sig.get("operator", "FORGE")
    s_op = (secondary_operator or "").strip().upper()
    clean_nouns = [str(n).strip() for n in (nouns or []) if str(n).strip()][:3]
    while len(clean_nouns) < 3:
        clean_nouns.append("Anchor")

    role_motifs = (
        ["central towering monolith", "left orbiting satellite", "right orbiting satellite"]
        if equilibrium_geometry == "Anchor-Dominated"
        else (
            ["left pole figure", "right counter-pole figure", "luminous central bridge"]
            if equilibrium_geometry == "Polarized Axis"
            else ["apex geometric node", "left foundation node", "right foundation node"]
        )
    )

    legend = [
        {
            "concept": clean_nouns[0],
            "visual_element": role_motifs[0],
            "symbolic_function": f"Primary anchor channeled through {sig['name']} ({p_op})"
        },
        {
            "concept": clean_nouns[1],
            "visual_element": role_motifs[1],
            "symbolic_function": "Relational counterweight and inflection point"
        },
        {
            "concept": clean_nouns[2],
            "visual_element": role_motifs[2],
            "symbolic_function": (
                f"Synthesis catalyst modulated by {s_op}" if s_op else "Triadic resolution anchor"
            )
        }
    ]

    summary_snip = (core_synthesis or "").strip()
    if len(summary_snip) > 260:
        summary_snip = summary_snip[:257].rsplit(" ", 1)[0] + "..."

    undercurrent_phrase = f" with a {s_op} undercurrent" if s_op else ""
    alt_text = (
        f"Symbolic artwork in the '{sig['name']}' style ({p_op} vector{undercurrent_phrase}), "
        f"featuring {sig['visual_motif'].lower()}. "
        f"Three interconnected visual anchors represent {clean_nouns[0]} ({role_motifs[0]}), "
        f"{clean_nouns[1]} ({role_motifs[1]}), and {clean_nouns[2]} ({role_motifs[2]}). "
        + (f"Core synthesis: {summary_snip}" if summary_snip else "")
    ).strip()

    if len(alt_text) > 950:
        alt_text = alt_text[:947].rsplit(" ", 1)[0] + "..."

    return {
        "lens_name": sig["name"],
        "primary_operator": p_op,
        "secondary_operator": s_op,
        "visual_motif": sig["visual_motif"],
        "alt_text": alt_text,
        "char_count": len(alt_text),
        "iconography_legend": legend,
    }    
