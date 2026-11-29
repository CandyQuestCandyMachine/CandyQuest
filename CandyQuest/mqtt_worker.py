"""Start separately from the website. Broker acknowledgement is not motor feedback."""
import json
import subprocess
import sys
import time
from mqtt_orders import config, initialize_orders, claim_order, finish_order

def send(payload):
    import paho.mqtt.publish as publish
    cfg = config()
    if not cfg.get('enabled'):
        raise RuntimeError('MQTT disabled')
    if cfg['topic'] != 'Order':
        raise ValueError('Expected topic Order without spaces')
    auth = None
    if cfg.get('username'):
        import os
        password = os.environ.get('CANDY_MQTT_PASSWORD', '')
        if not password:
            raise RuntimeError('CANDY_MQTT_PASSWORD is not set')
        auth = {'username': cfg['username'], 'password': password}
    publish.single(cfg['topic'], payload=payload, hostname=cfg['host'],
                   port=int(cfg['port']), qos=1, retain=False, auth=auth,
                   keepalive=10)

def main():
    initialize_orders()
    if len(sys.argv) == 3 and sys.argv[1] == '--send':
        send(sys.argv[2])
        return
    cfg = config()
    if not cfg.get('enabled') or not cfg.get('allowed_slots'):
        raise SystemExit('MQTT disabled or no slots enabled. Read MQTT_README.md first.')
    print('MQTT sender active. Ctrl+C to stop. No automatic retry after send errors.', flush=True)
    while True:
        cfg = config()
        if not cfg.get('enabled'):
            break
        row = claim_order(cfg.get('allowed_slots', []), int(cfg.get('max_age_seconds', 60)))
        if row:
            try:
                result = subprocess.run([sys.executable, __file__, '--send', row[2]],
                                        capture_output=True, text=True, timeout=12)
                if result.returncode:
                    finish_order(row[0], 'unknown', result.stderr[-1000:])
                    print(f'Order {row[0]}: unknown; inspect before any manual retry.', flush=True)
                else:
                    finish_order(row[0], 'broker_acknowledged')
                    print(f'Order {row[0]}: broker acknowledged (NOT physical output).', flush=True)
            except subprocess.TimeoutExpired:
                finish_order(row[0], 'unknown', 'Timeout; delivery may have occurred')
                print(f'Order {row[0]}: timeout, no automatic retry.', flush=True)
        time.sleep(0.5)

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Sender stopped. Interrupted sending orders require manual inspection.')
