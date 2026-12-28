import json
import random
import itertools
import uuid
from collections import deque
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

ACTIVE_PUZZLES = {}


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
    if t == "ATTR_WL":
        s = perm_l.index(clue["l"])
        w = perm_w[s]
        return clue["weapon_attr"][w] == clue["val"]
    return True


def count_solutions(n, use_motives, clues, statements=None, max_count=2):
    all_w = list(itertools.permutations(range(n)))
    all_l = list(itertools.permutations(range(n)))
    all_m = list(itertools.permutations(range(n))) if use_motives else [tuple(range(n))]

    if statements is None:
        count = 0
        for pw in all_w:
            for pl in all_l:
                for pm in all_m:
                    if all(eval_relation(pw, pl, pm, c) for c in clues):
                        count += 1
                        if count >= max_count:
                            return count
        return count

    valid_pairs = 0
    for liar in range(n):
        for pw in all_w:
            for pl in all_l:
                for pm in all_m:
                    if not all(eval_relation(pw, pl, pm, c) for c in clues):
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
        txt = f"A witness saw someone with {clue['val'].lower()} {clue['attr']} in {locations[clue['l']]['name']}."
    elif t == "ATTR_WL":
        txt = f"Forensics detected a {clue['val'].lower()} {clue['attr']} item inside {locations[clue['l']]['name']}."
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

    candidates = []
    for s in range(n):
        for w in range(n):
            candidates.append({"type": "EQ_SW" if gt_w[s] == w else "NEQ_SW", "s": s, "w": w})
        for l in range(n):
            candidates.append({"type": "EQ_SL" if gt_l[s] == l else "NEQ_SL", "s": s, "l": l})
        if use_motives:
            for m in range(n):
                candidates.append({"type": "EQ_SM" if gt_m[s] == m else "NEQ_SM", "s": s, "m": m})
    for w in range(n):
        for l in range(n):
            s_owner = gt_w.index(w)
            candidates.append({"type": "EQ_WL" if gt_l[s_owner] == l else "NEQ_WL", "w": w, "l": l})

    hair_vals = [s["hair"] for s in suspects]
    mat_vals = [w["material"] for w in weapons]
    for l in range(n):
        s_at_l = gt_l.index(l)
        w_at_l = gt_w[s_at_l]
        if hair_vals.count(hair_vals[s_at_l]) in (1, 2):
            candidates.append({
                "type": "ATTR_SL", "attr": "hair", "val": hair_vals[s_at_l],
                "l": l, "suspect_attr": hair_vals
            })
        if mat_vals.count(mat_vals[w_at_l]) in (1, 2):
            candidates.append({
                "type": "ATTR_WL", "attr": "material", "val": mat_vals[w_at_l],
                "l": l, "weapon_attr": mat_vals
            })

    statements = None
    if use_liar:
        statements = []
        for s in range(n):
            is_murderer = (s == murderer)
            target_l = gt_l[s] if not is_murderer else (gt_l[s] + 1) % n
            stmt_logic = {"type": "EQ_SL", "s": s, "l": target_l}
            if is_murderer:
                stmt_text = f"I was in {locations[target_l]['name']} the whole time!"
            else:
                stmt_text = f"I was in {locations[target_l]['name']} the whole time."
            statements.append({"suspect": suspects[s]["name"], "text": stmt_text, "logic": stmt_logic})

    random.shuffle(candidates)
    selected = []
    for c in candidates:
        selected.append(c)
        if len(selected) >= (10 if n == 3 else 18):
            if count_solutions(n, use_motives, selected, statements) == 1:
                break

    random.shuffle(selected)
    minimized = selected[:]
    for c in list(minimized):
        trial = [x for x in minimized if x is not c]
        if count_solutions(n, use_motives, trial, statements) == 1:
            minimized = trial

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
    ACTIVE_PUZZLES[puzzle_id] = solution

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