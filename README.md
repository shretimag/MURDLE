# 🕵️ Murdle Local Generator

A murder mystery logic puzzle game inspired by *Murdle*! Every click generates a brand-new mystery with unique suspects, weapons, locations, and motives—complete with a clickable deduction grid and dossier cards.

## 🎮 How to Play (No Coding Needed!)

> **Live Link:** `[https://your-app-name.onrender.com](https://murdle-ggqr.onrender.com)` *(Replace this with your Render link once deployed!)*

1. **Pick a difficulty** at the top: **Easy**, **Medium**, or **Hard**.
2. **Read the Case File & Clues** on the right. Click any clue to cross it off once you've used it.
3. **Check the Dossiers:** Click the **Suspects**, **Weapons**, **Locations**, or **Motives** tabs to view each card's details (hair color, weapon material, indoor/outdoor, etc.). You can click any card to mark it **RULED OUT**.
4. **Use the Deduction Grid** on the left:
   - Hover over any icon to see its full name.
   - Click a square to cycle: **Blank → `✕` → `✓`**.
   - Placing a **`✓`** automatically crosses out the rest of that row and column for you!
5. **Make Your Accusation** using the dropdowns at the bottom of the screen and hit **Make Accusation** to see if you cracked the case!
6. Hit **New Mystery** anytime for a fresh puzzle.

### Difficulty Levels
- **Easy:** 3 suspects, 3 weapons, 3 locations. All clues are true.
- **Medium:** 4 suspects, 4 weapons, 4 locations, 4 motives + a reversed cipher clue.
- **Hard:** Same 4-category mystery, plus the **Truth-Tellers & Liars** twist—innocent suspects tell the truth, and only the murderer lies.

---

## 💻 How to Run It on Your Own Computer (Optional)

If you want to run it locally instead of using the live link:

1. Install **Python 3** from [python.org](https://www.python.org/downloads/) if you don't have it.
2. Download this project (click the green **`<> Code`** button above → **Download ZIP**, then unzip it).
3. Open **Terminal** (Mac) or **Command Prompt** (Windows) inside the unzipped folder.
4. Run these two commands one after the other:
   ```bash
   pip install -r requirements.txt
   python3 app.py
   ```
5. Open your web browser and go to **`http://localhost:5050`**.
