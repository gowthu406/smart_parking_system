import sqlite3

conn = sqlite3.connect("parking.db")
cur = conn.cursor()

cur.execute("DROP TABLE IF EXISTS parking_slots")

cur.execute("""
CREATE TABLE parking_slots (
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

slots = []

# 🚌 20 BUS slots
for i in range(1, 21):
    slots.append((f"BUS{i}", "bus", "available", None, None, None, None, None))

# 🚲 30 BIKE slots
for i in range(1, 31):
    slots.append((f"BIKE{i}", "bike", "available", None, None, None, None, None))

# 🚗 35 CAR slots
for i in range(1, 36):
    slots.append((f"CAR{i}", "car", "available", None, None, None, None, None))

cur.executemany("INSERT INTO parking_slots VALUES (?,?,?,?,?,?,?,?)", slots)

conn.commit()
conn.close()

print("✅ Database reset with 20 BUS, 30 BIKE, 35 CAR slots")
