# Smart Parking Slot Management System — Evaluator Summary

Purpose
- A minimal Flask web application for registering users, managing vehicles, and booking parking slots (bus, car, bike). Focus: correct server-side booking logic, simple auth, and a clear UI.

Architecture (high level)
- `app.py`: Flask app with routes for landing, registration, signin, dashboard, park, exit, and logout. Contains DB init and booking logic.
- `templates/`: Jinja2 HTML templates for the landing page and UI screens.
- `static/`: CSS and image assets (including animated SVGs used on landing).
- `parking.db` (SQLite): persistent store for `parking_slots`, `users`, `vehicles`.
- `history/sessions.csv`: appended login/logout ledger for session auditing.

Key routes & how they map to user actions
- `/` — Landing page (hero, animated vehicles, CTA). Shows modal when a user tries to access the dashboard while logged out.
- `/login` — Registration (creates `users` and `vehicles`). Hashes passwords.
- `/signin` — Sign-in, validates password and sets session values.
- `/dashboard` — Visual grid of slots (reads `parking_slots`). If not authenticated, re-renders landing with a modal asking to register/sign in.
- `/park` — GET shows form; POST performs server-side checks (vehicle not already parked, re-reads slot status right before UPDATE) and marks slot occupied.
- `/exit/<slot_id>` — Clears the slot and marks it available.
- `/logout` — Appends session row to `history/sessions.csv` and clears the session.

Data model
- `parking_slots(slot_id, slot_type, status, park_time, name, email, phone, vehicle_no)` — current slot occupancy state.
- `users(email, name, phone, password)` — user accounts (password hashed).
- `vehicles(id, email, vehicle_no, vehicle_type)` — vehicles linked to users.

Important engineering choices
- Server-side validation: every critical check (double-booking prevention, slot-type matching) happens on the server to avoid client-side tampering.
- Passwords hashed with `werkzeug.security`.
- Simple session ledger in CSV for easy auditability.
- No external notification (email/SMS) code is active — removed per user preference.

Known limitations & improvement opportunities
- No CSRF protection, secret management is local (improve with env vars), not production hardened (no HTTPS/secure cookie flags). Add unit tests and input sanitization.

How to present this to an evaluator
- Demonstrate safety: try to double-book a slot, show server prevents it. Show a vehicle cannot be parked in two places.
- Walk through `app.py` focusing on `park` POST (re-check-before-update) to explain race-condition mitigation.
- Show the session ledger (`history/sessions.csv`) after logout to prove auditing.
- Point out clean separation: routes (app.py), templates (presentation), static (assets).

Contact
- Files to open quickly: `app.py`, `templates/index.html`, `templates/home.html`, `static/style.css`, `parking.db`.
