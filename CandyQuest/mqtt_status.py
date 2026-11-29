from mqtt_orders import initialize_orders
from database import connect
initialize_orders()
with connect() as con:
    for row in con.execute('SELECT id,slot_id,status,payload,error FROM mqtt_orders ORDER BY id DESC LIMIT 20'):
        print(row)
