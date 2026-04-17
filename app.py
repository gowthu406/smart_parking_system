from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import sqlite3
from datetime import datetime
import csv
import os
# SMS/Twilio removed
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "smart_parking_secret"

DB_NAME = "parking.db"

# ---------------- DATABASE CONNECTION ----------------
def get_db():
    conn = sqlite3.connect(DB_NAME, timeout=10.0)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

# ---------------- INITIAL SETUP (RUN ONCE) ----------------
def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS parking_slots (
        slot_id TEXT PRIMARY KEY,
        slot_type TEXT,
        status TEXT,
        park_time TEXT,
        name TEXT,
        email TEXT,
        phone TEXT,
        vehicle_no TEXT
    )
    """)

    # Insert slots only if table is empty
    cur.execute("SELECT COUNT(*) FROM parking_slots")
    if cur.fetchone()[0] == 0:

        slots = []

        # 🚌 20 Bus slots
        for i in range(1, 21):
            slots.append((f"BUS{i}", "bus", "available", None, None, None, None, None))

        # 🚲 30 Bike slots
        for i in range(1, 31):
            slots.append((f"BIKE{i}", "bike", "available", None, None, None, None, None))

        # 🚗 35 Car slots
        for i in range(1, 36):
            slots.append((f"CAR{i}", "car", "available", None, None, None, None, None))

        cur.executemany("""
        INSERT INTO parking_slots VALUES (?,?,?,?,?,?,?,?)
        """, slots)

    # users table (one user can have multiple vehicles)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        email TEXT PRIMARY KEY,
        name TEXT,
        phone TEXT,
        password TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS vehicles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT,
        vehicle_no TEXT,
        vehicle_type TEXT,
        FOREIGN KEY(email) REFERENCES users(email)
    )
    """)

    # parking history table: records each parking session
    # parking history removed — storing sessions only in DB table `parking_slots`

    # If users table exists without password column, add it (safe for existing DB)
    cur.execute("PRAGMA table_info(users)")
    cols = [r[1] for r in cur.fetchall()]
    if 'password' not in cols:
        try:
            cur.execute("ALTER TABLE users ADD COLUMN password TEXT")
        except Exception:
            pass

    conn.commit()
    conn.close()


# ---------------- HOME → LOGIN ----------------
@app.route("/")
def home():
    # Serve the new landing page
    return render_template("home.html")


# ---------------- LOGIN PAGE ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = request.form
        name = data.get("name").strip()
        email = data.get("email").strip().lower()
        # prefer full phone (+91...) if provided by client
        phone_raw = (data.get("phone_full") or data.get("phone") or "").strip()
        phone = phone_raw
        vehicle_type = (data.get("vehicle_type") or '').strip().lower()
        vehicle_no = data.get("vehicle")

        conn = get_db()
        cur = conn.cursor()
        # if user exists, redirect to signin
        cur.execute("SELECT * FROM users WHERE email=?", (email,))
        if cur.fetchone():
            conn.close()
            flash("User already exists — please sign in.", "info")
            return redirect(url_for("signin"))

        # password handling
        password = (data.get('password') or '').strip()
        password_confirm = (data.get('password_confirm') or '').strip()
        if password != password_confirm:
            conn.close()
            flash('Passwords do not match', 'error')
            return redirect(url_for('login'))
        if not password or len(password) < 6:
            conn.close()
            flash('Password must be at least 6 characters', 'error')
            return redirect(url_for('login'))

        # ensure password is unique among users (compare plaintext against stored hashes)
        cur.execute('SELECT password FROM users')
        existing = cur.fetchall()
        for (ph,) in existing:
            if ph and check_password_hash(ph, password):
                conn.close()
                flash('Password already used by another account — choose a unique password', 'error')
                return redirect(url_for('login'))

        pw_hash = generate_password_hash(password)

        # create user and vehicle
        cur.execute("INSERT INTO users (email, name, phone, password) VALUES (?,?,?,?)", (email, name, phone, pw_hash))
        cur.execute("INSERT INTO vehicles (email, vehicle_no, vehicle_type) VALUES (?,?,?)", (email, vehicle_no, vehicle_type))
        conn.commit()
        conn.close()

        # set session
        session["user_email"] = email
        session["user_name"] = name
        session["user_phone"] = phone
        # remember the vehicle type the user registered with
        if vehicle_type:
            session["vehicle_type"] = vehicle_type
        # record login time for session-based CSV logging
        session['login_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # Notifications disabled: registration notification skipped
        app.logger.info('Notifications disabled; registration notification skipped for %s', email)

        return redirect(url_for("dashboard"))
    return render_template("login.html")

@app.route('/signin', methods=['GET', 'POST'])
def signin():
    if request.method == 'POST':
        # Accept sign-in by vehicle number + phone (or name + phone)
        name = request.form.get('name','').strip()
        phone_raw = (request.form.get('phone_full') or request.form.get('phone') or '').strip()
        phone = phone_raw
        vehicle = request.form.get('vehicle','').strip()

        conn = get_db()
        cur = conn.cursor()

        user_row = None
        # try to find by vehicle number first
        if vehicle:
            cur.execute('SELECT u.email, u.name, u.phone, u.password, v.vehicle_type FROM vehicles v JOIN users u ON v.email=u.email WHERE v.vehicle_no=?', (vehicle,))
            user_row = cur.fetchone()

        # fallback: try match by name + phone
        if not user_row and name and phone:
            cur.execute('SELECT email, name, phone, password FROM users WHERE name=? AND phone=?', (name, phone))
            user_row = cur.fetchone()

        conn.close()

        if user_row:
            # user_row may include password and vehicle_type when looked up by vehicle
            # user_row may be (email, name, phone, password) or (email, name, phone, password, vehicle_type)
            email_val = user_row[0]
            name_val = user_row[1]
            phone_val = user_row[2]
            pw_hash = user_row[3] if len(user_row) > 3 else None
            vehicle_type_val = user_row[4] if len(user_row) > 4 else None
            # verify password provided in form
            provided_pw = (request.form.get('password') or '').strip()
            if not provided_pw:
                flash('Password required to sign in', 'error')
                return redirect(url_for('signin'))
            if not pw_hash or not check_password_hash(pw_hash, provided_pw):
                flash('Sign in failed: incorrect password', 'error')
                return redirect(url_for('signin'))
            if phone_val == phone:
                session['user_email'] = email_val
                session['user_name'] = name_val
                session['user_phone'] = phone
                if vehicle_type_val:
                    session['vehicle_type'] = vehicle_type_val
                # record login time for this session
                session['login_time'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                # Notifications disabled: sign-in notification skipped
                app.logger.info('Notifications disabled; sign-in notification skipped for %s', email_val)
                return redirect(url_for('dashboard'))
            else:
                flash('Sign in failed: phone number does not match our records', 'error')
        else:
            flash('Sign in failed: user/vehicle not found', 'error')
    return render_template('signin.html')


@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_email' not in session:
        return redirect(url_for('signin'))
    email = session['user_email']
    conn = get_db()
    cur = conn.cursor()
    if request.method == 'POST':
        vtype = (request.form.get('vehicle_type') or '').strip().lower()
        vno = request.form.get('vehicle')
        cur.execute('INSERT INTO vehicles (email, vehicle_no, vehicle_type) VALUES (?,?,?)', (email, vno, vtype))
        conn.commit()

    cur.execute('SELECT vehicle_no, vehicle_type FROM vehicles WHERE email=?', (email,))
    vehicles = cur.fetchall()
    conn.close()
    return render_template('profile.html', name=session.get('user_name'), email=email, phone=session.get('user_phone'), vehicles=vehicles)


@app.route('/logout')
def logout():
    # Append session login/logout to CSV ledger
    login_time = session.get('login_time')
    user_email = session.get('user_email')
    user_name = session.get('user_name')
    logout_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    duration_minutes = ''
    if login_time:
        try:
            lt = datetime.strptime(login_time, '%Y-%m-%d %H:%M:%S')
            dur = int((datetime.strptime(logout_time, '%Y-%m-%d %H:%M:%S') - lt).total_seconds() // 60)
            duration_minutes = str(dur)
        except Exception:
            duration_minutes = ''

    try:
        csv_dir = os.path.join(os.path.dirname(__file__), 'history')
        os.makedirs(csv_dir, exist_ok=True)
        csv_path = os.path.join(csv_dir, 'sessions.csv')
        write_header = not os.path.exists(csv_path)
        with open(csv_path, 'a', newline='', encoding='utf-8') as fh:
            writer = csv.writer(fh)
            if write_header:
                writer.writerow(['email', 'name', 'login_time', 'logout_time', 'duration_minutes'])
            writer.writerow([user_email or '', user_name or '', login_time or '', logout_time, duration_minutes])
    except Exception:
        pass

    session.clear()
    return redirect(url_for('login'))


# ---------------- DASHBOARD ----------------
@app.route("/dashboard")
def dashboard():
    # Prevent anonymous users from viewing the dashboard directly
    if 'user_email' not in session:
        flash('Please register or sign in before accessing the dashboard.', 'error')
        # Don't redirect anonymous users; stay on landing page and show message
        return render_template('home.html')
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM parking_slots")
    rows = cur.fetchall()
    conn.close()

    now = datetime.now()

    slots = []
    for r in rows:
        minutes = None
        if r[3]:
            park_time = datetime.strptime(r[3], "%Y-%m-%d %H:%M:%S")
            minutes = (now - park_time).seconds // 60

        slots.append({
            "slot_id": r[0],
            "slot_type": r[1],   # bus / bike / car
            "status": r[2],      # available / occupied
            "minutes": minutes,
            "vehicle": r[7]
        })

    return render_template("index.html", slots=slots)


# /history route removed — history and CSV export feature disabled


@app.route('/slots')
def slots_json():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM parking_slots")
    rows = cur.fetchall()
    conn.close()

    now = datetime.now()
    out = []
    for r in rows:
        minutes = None
        if r[3]:
            park_time = datetime.strptime(r[3], "%Y-%m-%d %H:%M:%S")
            minutes = (now - park_time).seconds // 60

        out.append({
            "slot_id": r[0],
            "slot_type": r[1],
            "status": r[2],
            "minutes": minutes,
            "vehicle": r[7]
        })

    return jsonify(out)


# SMS helpers removed


# ---------------- PARK VEHICLE ----------------
@app.route("/park", methods=["GET", "POST"])
def park_vehicle():
    conn = get_db()
    cur = conn.cursor()

    # -------- GET: Open Park Form --------
    if request.method == "GET":
        slot_id = request.args.get("slot")
        vehicles = []
        slot_type = None
        allowed = True
        if 'user_email' in session:
            cur.execute('SELECT vehicle_no, vehicle_type FROM vehicles WHERE email=?', (session['user_email'],))
            vehicles = cur.fetchall()
        # find slot type for this slot
        if slot_id:
            cur.execute('SELECT slot_type FROM parking_slots WHERE slot_id=?', (slot_id,))
            sr = cur.fetchone()
            if sr:
                slot_type = sr[0]
                user_vt = (session.get('vehicle_type') or '').strip().lower()
                if user_vt:
                    allowed = (user_vt == slot_type)
        conn.close()
        return render_template("park.html", slot_id=slot_id, vehicles=vehicles, slot_type=slot_type, allowed=allowed)

    # -------- POST: Save Parking --------

    data = request.form
    time_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if 'user_email' in session:
        name = session.get('user_name')
        email = session.get('user_email')
        phone = session.get('user_phone')
        vehicle = data.get('vehicle_select') or data.get('vehicle')
        # allow overriding/setting vehicle type from the form
        form_vt = (data.get('vehicle_type') or '').strip().lower()
        if form_vt:
            session['vehicle_type'] = form_vt
            user_vt = form_vt
        else:
            user_vt = (session.get('vehicle_type') or '').strip().lower()
    else:
        name = data.get('name')
        email = data.get('email')
        phone = data.get('phone')
        vehicle = data.get('vehicle')
        user_vt = (data.get('vehicle_type') or '').strip().lower() or (session.get('vehicle_type') or '').strip().lower()

    # Prevent the same vehicle number being parked in more than one slot at the same time
    if vehicle:
        try:
            cur.execute("SELECT slot_id FROM parking_slots WHERE UPPER(vehicle_no)=UPPER(?) AND status='occupied'", (vehicle,))
            occ = cur.fetchone()
            if occ and occ[0] != data.get('slot_id'):
                conn.close()
                flash(f'❌ Vehicle {vehicle} is already parked in slot {occ[0]}.', 'error')
                return redirect(url_for('dashboard'))
        except Exception:
            # on any DB error, proceed conservatively (allow or block?) — we'll block to be safe
            try:
                conn.close()
            except Exception:
                pass
            flash('❌ Unable to verify vehicle parking status. Please try again.', 'error')
            return redirect(url_for('dashboard'))

    # re-check availability and slot type to prevent double-booking and wrong-slot-type
    cur.execute('SELECT status, slot_type FROM parking_slots WHERE slot_id=?', (data['slot_id'],))
    row = cur.fetchone()
    if not row:
        conn.close()
        flash(f'❌ Slot {data["slot_id"]} not found.', 'error')
        return redirect(url_for('dashboard'))
    status, slot_type = row[0], row[1]
    if status != 'available':
        conn.close()
        flash(f'❌ Slot {data["slot_id"]} is no longer available. Please choose another slot.', 'error')
        return redirect(url_for('dashboard'))
    # use vehicle type from form/session
    # user_vt already set above depending on path
    if user_vt and user_vt != slot_type:
        conn.close()
        flash(f'❌ Slot {data["slot_id"]} is reserved for {slot_type} vehicles only.', 'error')
        return redirect(url_for('dashboard'))

    cur.execute("""
        UPDATE parking_slots SET
        status='occupied',
        park_time=?,
        name=?,
        email=?,
        phone=?,
        vehicle_no=?
        WHERE slot_id=?
    """, (
        time_now,
        name,
        email,
        phone,
        vehicle,
        data["slot_id"]
    ))

    conn.commit()
    # Notifications disabled: parking notification skipped
    app.logger.info('Notifications disabled; parking notification skipped for %s in slot %s', email or name, data.get('slot_id'))

    # (Previously emitted real-time update via Socket.IO here.)

    conn.close()
    flash(f'✅ Vehicle {vehicle} successfully parked in {data["slot_id"]}', 'info')
    return redirect(url_for("dashboard"))


# ---------------- EXIT VEHICLE ----------------
@app.route("/exit/<slot_id>")
def exit_vehicle(slot_id):
    conn = get_db()
    cur = conn.cursor()

    # clear the slot (no notifications)
    cur.execute("""
        UPDATE parking_slots SET
        status='available',
        park_time=NULL,
        name=NULL,
        email=NULL,
        phone=NULL,
        vehicle_no=NULL
        WHERE slot_id=?
    """, (slot_id,))
    conn.commit()
    conn.close()
    flash('Vehicle exited. Thank you!', 'success')
    return redirect(url_for('exit_done'))


@app.route('/exit_done')
def exit_done():
    # Simple page to show exit confirmation and offer logout, then redirect to login
    return render_template('exit_done.html')


# /test_sms route removed — SMS feature disabled


# ---------------- RUN SERVER ----------------
if __name__ == "__main__":
    init_db()
    app.run(debug=True)