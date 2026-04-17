# Demo Script — Quick verification steps

Prerequisites
- Python 3.8+ available on PATH.
- Run from project root (where `app.py` lives).

Start the app
```bash
python app.py
```
Open http://127.0.0.1:5000

1) Landing page
- Observe the hero with animated vehicles and the top navigation (Register, Sign in, Dashboard).

2) Try Dashboard while logged out
- Click `Dashboard` → you should remain on the landing page and see a modal: "Please register or sign in before accessing the dashboard." Close modal.

3) Register a new user
- Go to `Register`.
- Fill name, phone (include +91 prefix if desired), email, password (>=6 chars), vehicle type and number.
- Submit → app redirects to the Dashboard as a logged-in user.

4) Park a vehicle
- In Dashboard click any `Park` button on an available slot.
- Fill/choose vehicle and submit. You should see confirmation and the slot becomes `occupied` with a running minutes counter.

5) Verify double-book protection
- Open a new browser/incognito, sign in as the same user or try to park the same vehicle in another slot — the server will block and flash an error.

6) Exit a vehicle
- Click `Exit` on an occupied slot. Slot becomes available again and `exit_done` confirmation appears.

7) Logout & session ledger
- Click `Logout`. Then open `history/sessions.csv` — it should contain a row with email, name, login_time, logout_time, and duration (minutes).

Notes for testing
- To test vehicle uniqueness: try parking with the same vehicle number (case-insensitive) into two places — server prevents it.
- To test race conditions quickly: attempt two near-simultaneous `POST /park` for same slot (tooling required) — backend re-checks status before UPDATE.

If you want, I can create a short shell script to automate steps (register → park → attempt double-book) for a reproducible demo.
