from flask import Flask, render_template, request, session, redirect, flash
import sqlite3
import os
import secrets
from flask import g
from werkzeug.local import LocalProxy
from database import connect, initialize, load_questions, load_slots, snapshot_game, apply_drafts, load_levels
from mqtt_orders import initialize_orders, create_order
app = Flask(__name__)
from admin import configure_security, admin_bp, login_required
configure_security(app)
app.config["TRUSTED_HOSTS"] = [
    value.strip()
    for value in os.environ.get(
        "CANDY_TRUSTED_HOSTS",
        "localhost,127.0.0.1,[::1]",
    ).split(",")
    if value.strip()
]
app.register_blueprint(admin_bp)

def init_db():
    initialize()
    initialize_orders()

def current_questions():
    if 'questions' not in g:
        g.questions = load_questions()
    return g.questions
questions = LocalProxy(current_questions)
slot_config = LocalProxy(lambda: load_slots())
topics = LocalProxy(lambda: list(dict.fromkeys((q['topic'] for q in questions))))

def one(q, p=()):
    con = connect()
    c = con.cursor()
    c.execute(q, p)
    r = c.fetchone()
    con.close()
    return r

def all(q, p=()):
    con = connect()
    c = con.cursor()
    c.execute(q, p)
    r = c.fetchall()
    con.close()
    return r

def active_game():
    r = one('SELECT id,game_number,started_at FROM games WHERE active=1 ORDER BY id DESC LIMIT 1')
    return {'id': r[0], 'game_number': r[1], 'started_at': r[2]}

def games():
    rows = all('SELECT g.id,g.game_number,g.started_at,g.ended_at,g.active,COUNT(r.id),COALESCE(SUM(r.success),0) FROM games g LEFT JOIN results r ON r.game_id=g.id GROUP BY g.id ORDER BY g.game_number')
    out = []
    for r in rows:
        attempts = r[5]
        success = r[6] or 0
        out.append({'id': r[0], 'game_number': r[1], 'started_at': r[2], 'ended_at': r[3], 'active': r[4], 'attempts': attempts, 'success_rate': round(success / attempts * 100, 1) if attempts else 0})
    return out

def q_by_id(i):
    return next((q for q in questions if q['id'] == i), None)

def played_status(game_id=None):
    if game_id is None:
        game_id = active_game()['id']
    rows = all('SELECT question_id, success FROM results WHERE game_id=?', (game_id,))
    return {r[0]: bool(r[1]) for r in rows}

def played(game_id=None):
    return set(played_status(game_id).keys())

def stock_for_game(game_id=None):
    if game_id is None:
        game_id = active_game()['id']
    rows = all('SELECT slot,COUNT(*) FROM results WHERE game_id=? AND success=1 AND slot IS NOT NULL GROUP BY slot', (game_id,))
    used = {r[0]: r[1] for r in rows}
    stock = {}
    for p, cfg in slot_config.items():
        u = used.get(cfg['slot'], 0)
        stock[cfg['slot']] = {'capacity': cfg['capacity'], 'used': u, 'remaining': max(cfg['capacity'] - u, 0), 'percent': round(max(cfg['capacity'] - u, 0) / cfg['capacity'] * 100, 1), 'empty': u >= cfg['capacity']}
    return stock

def boarddata():
    status=played_status();st=stock_for_game();rows=[]
    for sid,cfg in slot_config.items():
        cells=[]
        for topic in topics:
            q=next((q for q in questions if q['topic']==topic and q['slot_id']==sid),None)
            cells.append(dict(q,missing=False,played=q['id'] in status,success=status.get(q['id'])) if q else dict(missing=True,played=False,difficulty=cfg['difficulty']))
        rows.append(dict(slot_info=dict(cfg,stock=st[sid]),questions=cells))
    return rows

@app.route('/')
def home():
    ag = active_game()
    st = stock_for_game(ag['id'])
    return render_template('index.html', slot_config=slot_config, stock=st, active_game=ag)

@app.route('/board')
def board():
    ag = active_game()
    return render_template('board.html', topics=topics, board=boarddata(), active_game=ag, played_count=len(played(ag['id'])), total_count=len(questions))

@app.route('/question/<int:i>')
def question(i):
    q = q_by_id(i)
    if q is None or i in played():
        return redirect('/board')
    return render_template('question.html', question=q, slot_info=slot_config[q['slot_id']], active_game=active_game())

@app.route('/answer', methods=['POST'])
def answer():
    q = q_by_id(request.form.get('question_id', type=int))
    selected = request.form.get('answer')
    if q is None or selected not in q['answers']:
        return ('Ungültige Frage oder Antwort.', 400)
    slot = slot_config[q['slot_id']]
    ok = selected == q['correct']
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        row = con.execute('SELECT id,game_number FROM games WHERE active=1 ORDER BY id DESC LIMIT 1').fetchone()
        if not row:
            return ('Kein aktives Game.', 409)
        gid, number = row
        if request.form.get('game_id', type=int) != gid:
            return ('Diese Runde ist nicht mehr aktiv.', 409)
        if con.execute('SELECT 1 FROM results WHERE game_id=? AND question_id=?', (gid, q['id'])).fetchone():
            return redirect('/board')
        result_cursor = con.execute('INSERT INTO results(game_id,question_id,topic,difficulty,question_slot_id,selected_answer,correct_answer,success,candy,slot,candy_image) VALUES(?,?,?,?,?,?,?,?,?,?,?)', (gid, q['id'], q['topic'], q['difficulty'], q['slot_id'], selected, q['correct'], int(ok), slot['candy'] if ok else 'Keine Ausgabe', slot['slot'] if ok else None, slot['image'] if ok else None))
        if ok:
            create_order(con, result_cursor.lastrowid, slot['slot'], slot['candy'])
    session['last'] = dict(game_number=number, success=ok, topic=q['topic'], difficulty=q['difficulty'], selected_answer=selected, correct_answer=q['correct'], candy=slot['candy'] if ok else 'Keine Ausgabe', slot=slot['slot'] if ok else None, image=slot['image'] if ok else None, img_class=slot['img_class'])
    return redirect('/result')

@app.route('/result')
def result():
    return render_template('result.html', result=session.get('last')) if session.get('last') else redirect('/board')


def pending_state(con):
    import hashlib,json
    rows=con.execute('SELECT question_id,payload,base_revision,updated_at FROM question_drafts ORDER BY question_id').fetchall()
    return len(rows),hashlib.sha256(json.dumps(rows,ensure_ascii=False).encode()).hexdigest()

@app.route('/reset')
@login_required
def reset():
    ag=active_game()
    with connect() as con:count,stamp=pending_state(con)
    return render_template('reset.html',active_game=ag,played_count=len(played(ag['id'])),draft_count=count,pending_stamp=stamp)

@app.route('/reset-confirm',methods=['POST'])
@login_required
def reset_confirm():
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            row=con.execute('SELECT id,game_number FROM games WHERE active=1 ORDER BY id DESC LIMIT 1').fetchone()
            if not row or request.form.get('game_id',type=int)!=row[0]:
                return ('Game bereits abgeschlossen oder Formular veraltet. Abschlussseite neu öffnen.',409)
            count,stamp=pending_state(con)
            if request.form.get('pending_stamp')!=stamp:
                return ('Entwürfe wurden inzwischen geändert. Abschlussseite neu öffnen und prüfen.',409)
            con.execute('UPDATE games SET active=0,ended_at=CURRENT_TIMESTAMP WHERE id=?',(row[0],))
            n=con.execute('SELECT COALESCE(MAX(game_number),0)+1 FROM games').fetchone()[0]
            apply_drafts(con)
            cur=con.execute('INSERT INTO games(game_number,active) VALUES(?,1)',(n,))
            snapshot_game(con,cur.lastrowid)
            if con.execute('SELECT COUNT(*) FROM question_drafts').fetchone()[0]:raise ValueError('Entwürfe nicht vollständig übernommen')
    except (ValueError,sqlite3.IntegrityError):
        flash('Abschluss abgebrochen: Entwurfskonflikt. Game und Entwürfe bleiben erhalten. Entwürfe prüfen.')
        return redirect('/admin/drafts')
    session.clear()
    flash(f'Game {row[1]} archiviert. {count} Entwürfe übernommen. Game {n} ist jetzt aktiv.')
    return redirect('/board')

@app.route('/dashboard')
@login_required
def dashboard():
    """Admin-only MES view with quiz KPIs and technically honest MQTT states."""
    sel = request.args.get('game', 'all')
    gs = games()
    if sel != 'all' and not any(str(g['id']) == sel for g in gs):
        sel = 'all'

    where = '' if sel == 'all' else 'WHERE r.game_id=?'
    params = () if sel == 'all' else (int(sel),)
    wsucc = where + ' AND' if where else 'WHERE'
    current_game_id = active_game()['id'] if sel == 'all' else int(sel)

    total_attempts = one(f'SELECT COUNT(*) FROM results r {where}', params)[0]
    total_success = one(f'SELECT COUNT(*) FROM results r {wsucc} r.success=1', params)[0]
    total_fail = one(f'SELECT COUNT(*) FROM results r {wsucc} r.success=0', params)[0]
    rate = round(total_success / total_attempts * 100, 1) if total_attempts else 0
    failr = round(total_fail / total_attempts * 100, 1) if total_attempts else 0

    ag = active_game()
    played_count = len(played(ag['id'])) if sel == 'all' else one(
        'SELECT COUNT(DISTINCT question_id) FROM results WHERE game_id=?',
        (int(sel),),
    )[0]
    progress = round(played_count / len(questions) * 100, 1) if questions else 0

    diff = all(
        f'SELECT r.difficulty,COUNT(*),SUM(r.success) FROM results r {where} GROUP BY r.difficulty',
        params,
    )
    topic = all(
        f'SELECT r.topic,COUNT(*),SUM(r.success) FROM results r {where} GROUP BY r.topic',
        params,
    )
    slot_rows = all(
        'SELECT r.slot,r.candy,r.candy_image,COUNT(*) FROM results r '
        'WHERE r.success=1 AND r.slot IS NOT NULL AND r.slot<=4 '
        + ('AND r.game_id=? ' if sel != 'all' else '')
        + 'GROUP BY r.slot,r.candy,r.candy_image ORDER BY r.slot',
        params,
    )
    last = all(
        f'SELECT r.id,r.timestamp,g.game_number,r.topic,r.difficulty,r.success,r.candy,r.slot,r.candy_image '
        f'FROM results r LEFT JOIN games g ON g.id=r.game_id {where} ORDER BY r.id DESC LIMIT 12',
        params,
    )

    # MQTT counts are joined through result_id, so game filters remain meaningful.
    mqtt_where = '' if sel == 'all' else 'WHERE r.game_id=?'
    mqtt_params = () if sel == 'all' else (int(sel),)
    mqtt_rows = all(
        'SELECT o.status,COUNT(*) FROM mqtt_orders o '
        'JOIN results r ON r.id=o.result_id '
        f'{mqtt_where} GROUP BY o.status',
        mqtt_params,
    )
    mqtt_counts = {status: count for status, count in mqtt_rows}
    mqtt_total = sum(mqtt_counts.values())
    mqtt_ack = mqtt_counts.get('broker_acknowledged', 0)
    mqtt_errors = sum(
        count for status, count in mqtt_counts.items()
        if status in {'unknown', 'blocked', 'expired'}
    )
    mqtt_pending = sum(
        count for status, count in mqtt_counts.items()
        if status in {'pending', 'sending'}
    )
    mqtt_ack_rate = round(mqtt_ack / mqtt_total * 100, 1) if mqtt_total else 0

    def chart(rows):
        maximum = max([row[1] for row in rows], default=0) or 1
        return [
            {
                'label': row[0],
                'count': row[1],
                'success': row[2] or 0,
                'success_rate': round((row[2] or 0) / row[1] * 100, 1) if row[1] else 0,
                'bar': round(row[1] / maximum * 100, 1),
            }
            for row in rows
        ]

    slot_maximum = max([row[3] for row in slot_rows], default=0) or 1
    slot_chart = [
        {
            'slot': row[0],
            'candy': row[1],
            'image': row[2],
            'count': row[3],
            'bar': round(row[3] / slot_maximum * 100, 1),
        }
        for row in slot_rows
    ]
    topic_chart = chart(topic)
    best_topic = max(topic_chart, key=lambda x: x['success_rate'], default={'label': '-', 'success_rate': 0})
    weak_topic = min(topic_chart, key=lambda x: x['success_rate'], default={'label': '-', 'success_rate': 0})
    top_slot = max(slot_chart, key=lambda x: x['count'], default={'slot': '-', 'candy': '-', 'count': 0})

    stock = stock_for_game(current_game_id)
    stock_cards = []
    for _, slot_data in slot_config.items():
        stock_cards.append({**slot_data, **stock[slot_data['slot']]})

    line_cards = [
        {'title': 'QUIZFORTSCHRITT', 'state': 'AKTIV' if played_count < len(questions) else 'ABGESCHLOSSEN', 'rate': progress, 'main': f'{played_count}/{len(questions)}', 'sub': 'beantwortete Fragen', 'style': 'green'},
        {'title': 'ERFOLGSQUOTE', 'state': 'QUIZ', 'rate': rate, 'main': f'{rate}%', 'sub': f'{total_success} richtig', 'style': 'pink'},
        {'title': 'MQTT-AUFTRÄGE', 'state': 'BROKER', 'rate': mqtt_ack_rate, 'main': str(mqtt_ack), 'sub': f'von {mqtt_total} bestätigt', 'style': 'blue'},
        {'title': 'AUFTRAGSFEHLER', 'state': 'PRÜFEN' if mqtt_errors else 'OK', 'rate': round(mqtt_errors / mqtt_total * 100, 1) if mqtt_total else 0, 'main': str(mqtt_errors), 'sub': 'unknown / blocked / expired', 'style': 'red'},
    ]

    return render_template(
        'dashboard.html',
        games=gs,
        selected_game=sel,
        active_game=ag,
        line_cards=line_cards,
        total_attempts=total_attempts,
        total_success=total_success,
        total_fail=total_fail,
        success_rate=rate,
        played_count=played_count,
        total_count=len(questions),
        difficulty_chart=chart([
            (
                level,
                next((row[1] for row in diff if row[0] == level), 0),
                next((row[2] for row in diff if row[0] == level), 0),
            )
            for level in load_levels()
        ]),
        topic_chart=topic_chart,
        slot_chart=slot_chart,
        last_results=last,
        best_topic=best_topic,
        weak_topic=weak_topic,
        top_slot=top_slot,
        stock_cards=stock_cards,
        mqtt_total=mqtt_total,
        mqtt_ack=mqtt_ack,
        mqtt_errors=mqtt_errors,
        mqtt_pending=mqtt_pending,
        simulated_stock=True,
    )

# Shared navigation: validated admin state, never only a cookie flag.
@app.context_processor
def navigation_context():
    from admin import admin_is_authenticated
    return dict(nav_admin=admin_is_authenticated(),nav_endpoints=set(app.view_functions))

@app.after_request
def navigation_cache_control(response):
    if not request.path.startswith('/static/'):
        response.headers['Cache-Control']='no-store'
    return response

init_db()
if __name__ == '__main__':
    app.run(host=os.environ.get('CANDY_WEB_HOST','127.0.0.1'), port=int(os.environ.get('CANDY_WEB_PORT','5000')), debug=False)
