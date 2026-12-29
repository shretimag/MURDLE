import json
import random
import itertools
import uuid
from collections import deque, OrderedDict
from pathlib import Path
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

DATA_PATH = Path(__file__).parent / "data.json"
with open(DATA_PATH, "r", encoding="utf-8") as f:
    DB = json.load(f)

RECENT_USED = {
    "suspects": deque(maxlen=6),
    "weapons": deque(maxlen=5),
    "locations": deque(maxlen=5),
    "motives": deque(maxlen=4),
}

# Bounded dict so Render's free-tier memory never grows indefinitely
MAX_ACTIVE_PUZZLES = 200
ACTIVE_PUZZLES = OrderedDict()


def store_puzzle(puzzle_id: str, solution: dict):
    ACTIVE_PUZZLES[puzzle_id] = solution
    while len(ACTIVE_PUZZLES) > MAX_ACTIVE_PUZZLES:
        ACTIVE_PUZZLES.popitem(last=False)


def sample_unique(category: str, k: int):
    pool = DB[category]
    recent = RECENT_USED[category]
    fresh = [item for item in pool if item["id"] not in recent]
    if len(fresh) < k:
        chosen = random.sample(pool, k)
    else:
        chosen = random.sample(fresh, k)
    for item in chosen:
        recent.append(item["id"])
    return chosen


def eval_relation(perm_w, perm_l, perm_m, clue):
    t = clue["type"]
    if t == "EQ_SW":
        return perm_w[clue["s"]] == clue["w"]
    if t == "NEQ_SW":
        return perm_w[clue["s"]] != clue["w"]
    if t == "EQ_SL":
        return perm_l[clue["s"]] == clue["l"]
    if t == "NEQ_SL":
        return perm_l[clue["s"]] != clue["l"]
    if t == "EQ_WL":
        s = perm_w.index(clue["w"])
        return perm_l[s] == clue["l"]
    if t == "NEQ_WL":
        s = perm_w.index(clue["w"])
        return perm_l[s] != clue["l"]
    if t == "EQ_SM":
        return perm_m[clue["s"]] == clue["m"]
    if t == "NEQ_SM":
        return perm_m[clue["s"]] != clue["m"]
    if t == "ATTR_SL":
        s = perm_l.index(clue["l"])
        return clue["suspect_attr"][s] == clue["val"]
    if t == "ATTR_SW":
        s = perm_w.index(clue["w"])
        return clue["suspect_attr"][s] == clue["val"]
    if t == "ATTR_WL":
        s = perm_l.index(clue["l"])
        w = perm_w[s]
        return clue["weapon_attr"][w] == clue["val"]
    if t == "ATTR_SETTING_S":
        l = perm_l[clue["s"]]
        return clue["loc_attr"][l] == clue["val"]
    if t == "ATTR_SW_TRAIT":
        # Suspect with s_val has weapon with w_val
        for s_idx, sv in enumerate(clue["suspect_attr"]):
            if sv == clue["s_val"]:
                if clue["weapon_attr"][perm_w[s_idx]] == clue["w_val"]:
                    return True
        return False
    if t == "ATTR_SL_TRAIT":
        # Suspect with s_val was in a location with l_val (setting or vibe)
        for s_idx, sv in enumerate(clue["suspect_attr"]):
            if sv == clue["s_val"]:
                if clue["loc_attr"][perm_l[s_idx]] == clue["l_val"]:
                    return True
        return False
    if t == "ATTR_WL_TRAIT":
        # Weapon with w_val was found in a location with l_val (setting or vibe)
        for s_idx in range(len(perm_w)):
            if clue["weapon_attr"][perm_w[s_idx]] == clue["w_val"]:
                if clue["loc_attr"][perm_l[s_idx]] == clue["l_val"]:
                    return True
        return False
    if t == "ATTR_SM_TRAIT":
        # Suspect with s_val had motive m
        for s_idx, sv in enumerate(clue["suspect_attr"]):
            if sv == clue["s_val"] and perm_m[s_idx] == clue["m"]:
                return True
        return False
    if t == "SAME_HEIGHT_LOC":
        # One of the two same-height suspects was in location l
        return perm_l[clue["s1"]] == clue["l"] or perm_l[clue["s2"]] == clue["l"]
    return True


def count_solutions(n, use_motives, clues, statements=None, max_count=2):
    """Fast permutation solver with early clue-type filtering."""
    all_w = list(itertools.permutations(range(n)))
    all_l = list(itertools.permutations(range(n)))
    all_m = list(itertools.permutations(range(n))) if use_motives else [tuple(range(n))]

    # Split clues that only depend on a single permutation for massive speedup
    w_only = [c for c in clues if c["type"] in ("EQ_SW", "NEQ_SW", "ATTR_SW")]
    l_only = [c for c in clues if c["type"] in ("EQ_SL", "NEQ_SL", "ATTR_SL", "ATTR_SETTING_S", "SAME_HEIGHT_LOC")]
    m_only = [c for c in clues if c["type"] in ("EQ_SM", "NEQ_SM", "ATTR_SM_TRAIT")]
    cross = [c for c in clues if c not in w_only and c not in l_only and c not in m_only]

    dummy = tuple(range(n))
    filt_w = [pw for pw in all_w if all(eval_relation(pw, dummy, dummy, c) for c in w_only)]
    filt_l = [pl for pl in all_l if all(eval_relation(dummy, pl, dummy, c) for c in l_only)]
    filt_m = [pm for pm in all_m if all(eval_relation(dummy, dummy, pm, c) for c in m_only)]

    if not filt_w or not filt_l or not filt_m:
        return 0

    if statements is None:
        count = 0
        for pw in filt_w:
            for pl in filt_l:
                for pm in filt_m:
                    if all(eval_relation(pw, pl, pm, c) for c in cross):
                        count += 1
                        if count >= max_count:
                            return count
        return count

    valid_pairs = 0
    for liar in range(n):
        for pw in filt_w:
            for pl in filt_l:
                for pm in filt_m:
                    if not all(eval_relation(pw, pl, pm, c) for c in cross):
                        continue
                    ok = True
                    for s_idx, stmt in enumerate(statements):
                        val = eval_relation(pw, pl, pm, stmt["logic"])
                        if s_idx == liar and val is True:
                            ok = False
                            break
                        if s_idx != liar and val is False:
                            ok = False
                            break
                    if ok:
                        valid_pairs += 1
                        if valid_pairs >= max_count:
                            return valid_pairs
    return valid_pairs


def reverse_cipher(text: str) -> str:
    return text[::-1].upper()


def format_clue_text(clue, suspects, weapons, locations, motives, use_cipher=False):
    t = clue["type"]
    if t == "EQ_SW":
        templates = [
            f"{suspects[clue['s']]['name']} was seen carrying the {weapons[clue['w']]['name']}.",
            f"Fingerprints belonging to {suspects[clue['s']]['name']} were found on the {weapons[clue['w']]['name']}.",
        ]
        txt = random.choice(templates)
    elif t == "NEQ_SW":
        txt = f"{suspects[clue['s']]['name']} never touched the {weapons[clue['w']]['name']}."
    elif t == "EQ_SL":
        txt = f"{suspects[clue['s']]['name']} spent the evening in {locations[clue['l']]['name']}."
    elif t == "NEQ_SL":
        txt = f"{suspects[clue['s']]['name']} was nowhere near {locations[clue['l']]['name']}."
    elif t == "EQ_WL":
        txt = f"The {weapons[clue['w']]['name']} was discovered inside {locations[clue['l']]['name']}."
    elif t == "NEQ_WL":
        txt = f"The {weapons[clue['w']]['name']} was not brought to {locations[clue['l']]['name']}."
    elif t == "EQ_SM":
        txt = f"{suspects[clue['s']]['name']} acted purely {motives[clue['m']]['text']} ({motives[clue['m']]['sentiment']})."
    elif t == "NEQ_SM":
        txt = f"{suspects[clue['s']]['name']} had no desire {motives[clue['m']]['text']}."
    elif t == "ATTR_SL":
        attr = clue["attr"]
        val = clue["val"].lower()
        if attr == "handed":
            txt = f"A witness saw a {val}-handed suspect in {locations[clue['l']]['name']}."
        elif attr == "height":
            txt = f"A {val} suspect was spotted inside {locations[clue['l']]['name']}."
        else:
            txt = f"A witness saw someone with {val} {attr} in {locations[clue['l']]['name']}."
    elif t == "ATTR_SW":
        attr = clue["attr"]
        val = clue["val"].lower()
        if attr == "handed":
            txt = f"A {val}-handed suspect was seen carrying the {weapons[clue['w']]['name']}."
        elif attr == "height":
            txt = f"A {val} suspect was seen with the {weapons[clue['w']]['name']}."
        else:
            txt = f"Someone with {val} {attr} handled the {weapons[clue['w']]['name']}."
    elif t == "ATTR_WL":
        txt = f"Forensics detected a {clue['val'].lower()} {clue['attr']} item inside {locations[clue['l']]['name']}."
    elif t == "ATTR_SETTING_S":
        txt = f"{suspects[clue['s']]['name']} was spotted {clue['val'].lower()}."
    elif t == "ATTR_SW_TRAIT":
        s_desc = f"{clue['s_val'].lower()} {clue['s_attr']}" if clue["s_attr"] in ("hair", "eyes") else f"{clue['s_val'].lower()}"
        txt = f"The suspect with {s_desc} had a {clue['w_val'].lower()} {clue['w_attr']} weapon."
    elif t == "ATTR_SL_TRAIT":
        s_desc = f"{clue['s_val'].lower()} {clue['s_attr']}" if clue["s_attr"] in ("hair", "eyes") else f"{clue['s_val'].lower()}"
        if clue["l_attr"] == "setting":
            txt = f"Someone with {s_desc} was spotted {clue['l_val'].lower()}."
        else:
            txt = f"Someone with {s_desc} was in a place described as {clue['l_val'].lower()}."
    elif t == "ATTR_WL_TRAIT":
        if clue["l_attr"] == "setting":
            txt = f"A {clue['w_val'].lower()} {clue['w_attr']} weapon was found {clue['l_val'].lower()}."
        else:
            txt = f"A {clue['w_val'].lower()} {clue['w_attr']} weapon turned up in a place described as {clue['l_val'].lower()}."
    elif t == "ATTR_SM_TRAIT":
        s_desc = f"{clue['s_val'].lower()} {clue['s_attr']}" if clue["s_attr"] in ("hair", "eyes") else f"{clue['s_val'].lower()}"
        txt = f"The suspect with {s_desc} was driven by {motives[clue['m']]['sentiment']}."
    elif t == "SAME_HEIGHT_LOC":
        n1 = suspects[clue["s1"]]["name"]
        n2 = suspects[clue["s2"]]["name"]
        loc_name = locations[clue["l"]]["name"]
        txt = f"The suspects of the same height ({clue['height']}) were {n1} and {n2}; one of them was in {loc_name}."
    else:
        txt = ""

    if use_cipher:
        return f'Coded scrap found (read backwards): "{reverse_cipher(txt)}"'
    return txt


def generate_story(victim, locations, difficulty):
    loc = random.choice(locations)
    openers = {
        "easy": (
            f"A sudden scream cut through the quiet evening! {victim} was found lifeless near {loc['name']} ({loc['vibe']}). "
            f"Three suspects were on the grounds. Every clue below is true—use the deduction grid to expose the killer."
        ),
        "medium": (
            f"Disaster struck during tonight's gathering when {victim} collapsed without warning. "
            f"Four suspects, four potential weapons, and four hidden motives are tangled together. "
            f"Check the suspects' dossiers and weapons carefully to crack the case."
        ),
        "hard": (
            f"Storm clouds rolled in just as {victim} met a grim fate. With the phone lines cut, "
            f"the four suspects have begun pointing fingers. Remember the golden rule: "
            f"ALL innocent suspects tell the truth, while the MURDERER always lies."
        ),
    }
    return openers[difficulty]


def generate_puzzle(difficulty="easy"):
    if difficulty == "easy":
        n, use_motives, use_liar = 3, False, False
    elif difficulty == "medium":
        n, use_motives, use_liar = 4, True, False
    else:
        n, use_motives, use_liar = 4, True, True

    suspects = sample_unique("suspects", n)
    weapons = sample_unique("weapons", n)
    locations = sample_unique("locations", n)
    motives = sample_unique("motives", n) if use_motives else []
    victim = random.choice(DB["victims"])

    gt_w = list(range(n))
    gt_l = list(range(n))
    gt_m = list(range(n))
    random.shuffle(gt_w)
    random.shuffle(gt_l)
    random.shuffle(gt_m)
    murderer = random.randrange(n)

    direct_candidates = []
    for s in range(n):
        for w in range(n):
            direct_candidates.append({"type": "EQ_SW" if gt_w[s] == w else "NEQ_SW", "s": s, "w": w})
        for l in range(n):
            direct_candidates.append({"type": "EQ_SL" if gt_l[s] == l else "NEQ_SL", "s": s, "l": l})
        if use_motives:
            for m in range(n):
                direct_candidates.append({"type": "EQ_SM" if gt_m[s] == m else "NEQ_SM", "s": s, "m": m})
    for w in range(n):
        for l in range(n):
            s_owner = gt_w.index(w)
            direct_candidates.append({"type": "EQ_WL" if gt_l[s_owner] == l else "NEQ_WL", "w": w, "l": l})

    # Trait & meta clue candidates
    trait_candidates = []
    hair_vals = [s["hair"] for s in suspects]
    eye_vals = [s["eyes"] for s in suspects]
    height_vals = [s["height"] for s in suspects]
    hand_vals = [s["handed"] for s in suspects]
    mat_vals = [w["material"] for w in weapons]
    wtype_vals = [w["type"] for w in weapons]
    weight_vals = [w["weight"] for w in weapons]
    setting_vals = [l["setting"] for l in locations]
    vibe_vals = [l["vibe"] for l in locations]

    s_attrs = [
        ("hair", hair_vals),
        ("eyes", eye_vals),
        ("height", height_vals),
        ("handed", hand_vals),
    ]
    w_attrs = [
        ("material", mat_vals),
        ("type", wtype_vals),
        ("weight", weight_vals),
    ]

    for l in range(n):
        s_at_l = gt_l.index(l)
        w_at_l = gt_w[s_at_l]
        for attr_name, vals in s_attrs:
            if vals.count(vals[s_at_l]) in (1, 2):
                trait_candidates.append({
                    "type": "ATTR_SL", "attr": attr_name, "val": vals[s_at_l],
                    "l": l, "suspect_attr": vals
                })
        for attr_name, vals in w_attrs:
            if vals.count(vals[w_at_l]) in (1, 2):
                trait_candidates.append({
                    "type": "ATTR_WL", "attr": attr_name, "val": vals[w_at_l],
                    "l": l, "weapon_attr": vals
                })

    for s in range(n):
        w_s = gt_w[s]
        l_s = gt_l[s]
        # Suspect trait -> weapon name
        for attr_name, vals in s_attrs:
            if vals.count(vals[s]) in (1, 2):
                trait_candidates.append({
                    "type": "ATTR_SW", "attr": attr_name, "val": vals[s],
                    "w": w_s, "suspect_attr": vals
                })
        # Suspect name -> location setting
        if setting_vals.count(setting_vals[l_s]) in (1, 2):
            trait_candidates.append({
                "type": "ATTR_SETTING_S", "s": s, "val": setting_vals[l_s],
                "loc_attr": setting_vals
            })
        # Suspect trait -> weapon trait (e.g. hazel eyes + metal weapon)
        for sa_name, svals in s_attrs[:2]:  # hair, eyes
            for wa_name, wvals in w_attrs[:2]:  # material, type
                if svals.count(svals[s]) == 1 and wvals.count(wvals[w_s]) == 1:
                    trait_candidates.append({
                        "type": "ATTR_SW_TRAIT",
                        "s_attr": sa_name, "s_val": svals[s], "suspect_attr": svals,
                        "w_attr": wa_name, "w_val": wvals[w_s], "weapon_attr": wvals,
                    })
        # Suspect trait -> location setting/vibe
        for sa_name, svals in s_attrs[:2]:
            if svals.count(svals[s]) == 1 and setting_vals.count(setting_vals[l_s]) in (1, 2):
                trait_candidates.append({
                    "type": "ATTR_SL_TRAIT",
                    "s_attr": sa_name, "s_val": svals[s], "suspect_attr": svals,
                    "l_attr": "setting", "l_val": setting_vals[l_s], "loc_attr": setting_vals,
                })
        # Weapon trait -> location vibe
        if wtype_vals.count(wtype_vals[w_s]) == 1 and vibe_vals.count(vibe_vals[l_s]) == 1:
            trait_candidates.append({
                "type": "ATTR_WL_TRAIT",
                "w_attr": "type", "w_val": wtype_vals[w_s], "weapon_attr": wtype_vals,
                "l_attr": "vibe", "l_val": vibe_vals[l_s], "loc_attr": vibe_vals,
            })
        # Suspect trait -> motive (Medium & Hard)
        if use_motives:
            for sa_name, svals in s_attrs[:2]:
                if svals.count(svals[s]) == 1:
                    trait_candidates.append({
                        "type": "ATTR_SM_TRAIT",
                        "s_attr": sa_name, "s_val": svals[s], "suspect_attr": svals,
                        "m": gt_m[s],
                    })

    # Same-height meta clue when 2+ suspects share a height
    by_height = {}
    for s_idx, h in enumerate(height_vals):
        by_height.setdefault(h, []).append(s_idx)
    for h, group in by_height.items():
        if len(group) >= 2:
            s1, s2 = group[0], group[1]
            trait_candidates.append({
                "type": "SAME_HEIGHT_LOC",
                "s1": s1, "s2": s2,
                "height": h,
                "l": gt_l[s1],
            })

    statements = None
    if use_liar:
        statements = []
        for s in range(n):
            is_murderer = (s == murderer)
            target_l = gt_l[s] if not is_murderer else (gt_l[s] + 1) % n
            stmt_logic = {"type": "EQ_SL", "s": s, "l": target_l}
            stmt_text = f"I was in {locations[target_l]['name']} the whole time."
            statements.append({"suspect": suspects[s]["name"], "text": stmt_text, "logic": stmt_logic})

    # Seed with a few trait clues first so puzzles always have a mix of direct + indirect clues
    random.shuffle(trait_candidates)
    random.shuffle(direct_candidates)
    candidates = trait_candidates[:4] + direct_candidates + trait_candidates[4:]

    selected = []
    sol_count = 0
    for c in candidates:
        selected.append(c)
        if len(selected) >= (6 if n == 3 else 10):
            sol_count = count_solutions(n, use_motives, selected, statements)
            if sol_count == 1:
                break

    # Safety net: if this random batch still had >1 solution, regenerate cleanly
    if sol_count != 1:
        return generate_puzzle(difficulty)

    # Try removing direct clues before trait clues so trait clues survive minimization
    direct_in_sel = [c for c in selected if c in direct_candidates]
    trait_in_sel = [c for c in selected if c not in direct_candidates]
    random.shuffle(direct_in_sel)
    minimized = selected[:]
    for c in direct_in_sel + trait_in_sel:
        trial = [x for x in minimized if x is not c]
        if count_solutions(n, use_motives, trial, statements) == 1:
            minimized = trial

    random.shuffle(minimized)
    clue_texts = []
    for idx, c in enumerate(minimized):
        use_cipher = (difficulty in ("medium", "hard") and idx == len(minimized) - 1)
        clue_texts.append(format_clue_text(c, suspects, weapons, locations, motives, use_cipher))

    if not use_liar:
        m_loc = locations[gt_l[murderer]]["name"]
        clue_texts.append(f"Final Evidence: The murder took place in {m_loc}.")

    puzzle_id = str(uuid.uuid4())
    solution = {
        "murderer": suspects[murderer]["name"],
        "weapon": weapons[gt_w[murderer]]["name"],
        "location": locations[gt_l[murderer]]["name"],
        "motive": motives[gt_m[murderer]]["text"] if use_motives else None,
        "sentiment": motives[gt_m[murderer]]["sentiment"] if use_motives else None,
    }
    store_puzzle(puzzle_id, solution)

    return {
        "id": puzzle_id,
        "difficulty": difficulty,
        "size": n,
        "use_motives": use_motives,
        "use_liar": use_liar,
        "victim": victim,
        "story": generate_story(victim, locations, difficulty),
        "suspects": suspects,
        "weapons": weapons,
        "locations": locations,
        "motives": motives,
        "clues": clue_texts,
        "statements": [{"suspect": s["suspect"], "text": s["text"]} for s in statements] if statements else [],
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/puzzle")
def api_puzzle():
    difficulty = request.args.get("difficulty", "easy").lower()
    if difficulty not in ("easy", "medium", "hard"):
        difficulty = "easy"
    return jsonify(generate_puzzle(difficulty))


@app.route("/api/check", methods=["POST"])
def api_check():
    payload = request.get_json() or {}
    pid = payload.get("id")
    sol = ACTIVE_PUZZLES.get(pid)
    if not sol:
        return jsonify({"error": "Puzzle expired or not found."}), 404

    correct = (
        payload.get("murderer") == sol["murderer"]
        and payload.get("weapon") == sol["weapon"]
        and payload.get("location") == sol["location"]
        and (sol["motive"] is None or payload.get("motive") == sol["motive"])
    )
    return jsonify({"correct": correct, "solution": sol})


if __name__ == "__main__":
    app.run(debug=True, port=5050)