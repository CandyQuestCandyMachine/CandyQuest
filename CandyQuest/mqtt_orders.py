"""Persistent MQTT orders. No automatic retries of ambiguous sends."""
import json
from database import connect, ROOT

CONFIG = ROOT / 'mqtt_config.json'

def config():
    return json.loads(CONFIG.read_text(encoding='utf-8'))

def initialize_orders():
    with connect() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS mqtt_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            result_id INTEGER NOT NULL UNIQUE REFERENCES results(id),
            slot_id INTEGER NOT NULL REFERENCES slots(id),
            candy TEXT NOT NULL,
            payload TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            error TEXT
        )""")

def create_order(con, result_id, slot_id, candy):
    if slot_id not in range(1, 5):
        raise ValueError('Slot must be between 1 and 4')
    cur = con.execute(
        'INSERT INTO mqtt_orders(result_id,slot_id,candy,payload) VALUES(?,?,?,?)',
        (result_id, slot_id, candy, ''))
    number = cur.lastrowid
    payload = f'OrderNumber_{number} Slot_ID{slot_id} {json.dumps(candy, ensure_ascii=False)}'
    con.execute('UPDATE mqtt_orders SET payload=? WHERE id=?', (payload, number))
    return number

def claim_order(allowed_slots, max_age):
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute("UPDATE mqtt_orders SET status='expired',updated_at=CURRENT_TIMESTAMP WHERE status='pending' AND (julianday('now')-julianday(created_at))*86400 > ?", (max_age,))
        row = con.execute("SELECT id,slot_id,payload FROM mqtt_orders WHERE status='pending' ORDER BY id LIMIT 1").fetchone()
        if not row:
            return None
        if row[1] not in allowed_slots:
            con.execute("UPDATE mqtt_orders SET status='blocked',error='Slot not enabled',updated_at=CURRENT_TIMESTAMP WHERE id=?", (row[0],))
            return None
        con.execute("UPDATE mqtt_orders SET status='sending',updated_at=CURRENT_TIMESTAMP WHERE id=?", (row[0],))
        return row

def finish_order(number, status, error=None):
    with connect() as con:
        con.execute('UPDATE mqtt_orders SET status=?,error=?,updated_at=CURRENT_TIMESTAMP WHERE id=?', (status, error, number))
