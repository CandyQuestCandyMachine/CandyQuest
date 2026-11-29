from flask import Blueprint,request,session,redirect,url_for,render_template,abort,flash
from werkzeug.security import check_password_hash
from functools import wraps
from pathlib import Path
import secrets,time,hmac,json,os,threading,ipaddress,hashlib
from database import connect,catalog,ROOT
admin_bp=Blueprint('admin',__name__,url_prefix='/admin')
_attempts={}
_lock=threading.Lock()

def csrf_token():
    if 'csrf' not in session:session['csrf']=secrets.token_urlsafe(32)
    return session['csrf']

def configure_security(app):
    keyfile=ROOT/'.session_key'
    if not keyfile.exists():
        try:
            fd=os.open(keyfile,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w') as f:f.write(secrets.token_hex(32))
        except FileExistsError:pass
    app.secret_key=os.environ.get('CANDY_QUEST_SECRET') or keyfile.read_text().strip()
    app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Strict',MAX_CONTENT_LENGTH=65536,TRUSTED_HOSTS=['localhost','127.0.0.1','[::1]'])
    app.jinja_env.globals['csrf_token']=csrf_token
    @app.before_request
    def guard():
        if request.path.startswith('/admin'):
            try:
                client_ip = ipaddress.ip_address(request.remote_addr or '')
                configured = {
                    ipaddress.ip_address(value.strip())
                    for value in os.environ.get('CANDY_ADMIN_IPS', '').split(',')
                    if value.strip()
                }
                allowed = client_ip.is_loopback or client_ip in configured
            except ValueError:
                allowed = False

            if not allowed:
                abort(403, description='Adminzugriff von diesem Gerät nicht erlaubt.')

        if request.method=='POST':
            expected=session.get('csrf','');supplied=request.form.get('csrf_token','')
            if not expected or not hmac.compare_digest(expected,supplied):abort(400,description='Formular abgelaufen. Seite neu laden.')
    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Referrer-Policy']='same-origin'
        if not request.path.startswith('/static/'):
            response.headers['Cache-Control']='no-store'
            response.headers['Pragma']='no-cache'
        return response

def admin_is_authenticated():
    if not session.get('admin_id') or time.time()-session.get('admin_seen',0)>900:
        return False
    with connect() as con:
        user=con.execute('SELECT password_hash FROM admin_users WHERE id=?',(session['admin_id'],)).fetchone()
    return bool(user and session.get('auth_tag')==hashlib.sha256(user[0].encode()).hexdigest())


def login_required(fn):
    @wraps(fn)
    def wrapped(*args,**kwargs):
        if not admin_is_authenticated():
            session.pop('admin_id',None)
            target=request.path if request.method=='GET' else '/reset' if request.path=='/reset-confirm' else '/admin/questions'
            return redirect(url_for('admin.login',next=target))
        session['admin_seen']=time.time()
        return fn(*args,**kwargs)
    return wrapped


@admin_bp.route('/login',methods=['GET','POST'])
def login():
    error=None
    with connect() as con:configured=bool(con.execute('SELECT 1 FROM admin_users').fetchone())
    if request.method=='POST':
        now=time.time();ip=request.remote_addr
        with _lock:
            recent=[t for t in _attempts.get(ip,[]) if now-t<300]
            if len(recent)>=5:return render_template('admin/login.html',error='Zu viele Versuche. Bitte fünf Minuten warten.',configured=configured),429
            _attempts[ip]=recent+[now]
        with connect() as con:row=con.execute('SELECT id,password_hash FROM admin_users WHERE username=?',(request.form.get('username',''),)).fetchone()
        if row and check_password_hash(row[1],request.form.get('password','')):
            session.clear();session['admin_id']=row[0];session['admin_seen']=now;session['auth_tag']=hashlib.sha256(row[1].encode()).hexdigest();csrf_token()
            with _lock:_attempts.pop(ip,None)
            target=request.args.get('next','')
            allowed={'/','/board','/dashboard','/reset','/admin/questions','/admin/drafts'}
            if target not in allowed:target='/admin/questions'
            return redirect(target)
        error='Anmeldung fehlgeschlagen.'
    return render_template('admin/login.html',error=error,configured=configured)


@admin_bp.post('/logout')
@login_required
def logout():
    session.clear()
    return redirect('/')


@admin_bp.get('/')
@login_required
def index():return redirect(url_for('admin.questions'))

@admin_bp.get('/questions')
@login_required
def questions():
    with connect() as con:
        items=catalog(con,True)
        drafts={r[0]:json.loads(r[1]) for r in con.execute('SELECT question_id,payload FROM question_drafts')}
        categories=con.execute('SELECT id,name FROM categories ORDER BY display_order').fetchall()
        slots=con.execute('SELECT id,difficulty,candy FROM slots ORDER BY display_order').fetchall()
    search=request.args.get('search','').casefold();category=request.args.get('category','');slot=request.args.get('slot','');state=request.args.get('state','')
    items=[q for q in items if (not search or search in q['question'].casefold()) and (not category or str(q['category_id'])==category) and (not slot or str(q['slot_id'])==slot) and (not state or str(q['active'])==state)]
    return render_template('admin/questions.html',items=items,drafts=drafts,categories=categories,slots=slots)

@admin_bp.route('/questions/<int:qid>',methods=['GET','POST'])
@login_required
def edit(qid):
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        current=next((q for q in catalog(con,True) if q['id']==qid),None)
        if current is None:abort(404)
        draft=con.execute('SELECT payload,updated_at FROM question_drafts WHERE question_id=?',(qid,)).fetchone()
        q=json.loads(draft[0]) if draft else dict(current,correct_index=current['answers'].index(current['correct']))
        categories=con.execute('SELECT id,name FROM categories ORDER BY display_order').fetchall()
        slots=con.execute('SELECT id,difficulty,candy FROM slots ORDER BY display_order').fetchall()
        error=None
        if request.method=='POST':
            q=dict(question=request.form.get('question','').strip(),category_id=request.form.get('category_id',type=int),slot_id=request.form.get('slot_id',type=int),answers=[request.form.get('answer'+str(i),'').strip() for i in range(4)],correct_index=request.form.get('correct_index',type=int),active=int(request.form.get('active')=='1'))
            if request.form.get('revision',type=int)!=current['revision'] or request.form.get('draft_stamp','')!=(draft[1] if draft else ''):error='Zwischenzeitlich geändert. Bitte Seite neu öffnen.'
            elif not q['question'] or len(q['question'])>2000:error='Fragetext muss 1 bis 2000 Zeichen enthalten.'
            elif any(not a or len(a)>500 for a in q['answers']):error='Vier Antworten mit je 1 bis 500 Zeichen erforderlich.'
            elif len({a.casefold() for a in q['answers']})!=4:error='Antworten dürfen nicht doppelt vorkommen.'
            elif q['correct_index'] not in range(4):error='Genau eine richtige Antwort auswählen.'
            elif q['category_id'] not in [x[0] for x in categories] or q['slot_id'] not in [x[0] for x in slots]:error='Ungültige Kategorie oder Schwierigkeit.'
            else:
                planned={x['id']:(x['category_id'],x['slot_id']) for x in catalog(con,True)}
                for other,payload in con.execute('SELECT question_id,payload FROM question_drafts'):
                    d=json.loads(payload);planned[other]=(d['category_id'],d['slot_id'])
                if any(other!=qid and pair==(q['category_id'],q['slot_id']) for other,pair in planned.items()):error='Kategorie und Schwierigkeit sind bereits durch eine andere Frage belegt.'
            if not error:
                stamp=secrets.token_hex(16)
                con.execute('INSERT INTO question_drafts VALUES(?,?,?,?) ON CONFLICT(question_id) DO UPDATE SET payload=excluded.payload,base_revision=excluded.base_revision,updated_at=excluded.updated_at',(qid,json.dumps(q,ensure_ascii=False),current['revision'],stamp))
                flash(f'Entwurf für Frage {qid} gespeichert. Sichtbar unter Entwürfe; Übernahme beim nächsten Game-Abschluss.')
                return redirect(url_for('admin.questions'))
        return render_template('admin/edit.html',q=q,current=current,categories=categories,slots=slots,error=error,draft_stamp=draft[1] if draft else ''),422 if error else 200

@admin_bp.post('/questions/<int:qid>/discard')
@login_required
def discard(qid):
    with connect() as con:con.execute('DELETE FROM question_drafts WHERE question_id=?',(qid,))
    flash('Entwurf verworfen.')
    return redirect(url_for('admin.questions'))


@admin_bp.get('/drafts')
@login_required
def drafts():
    with connect() as con:
        current={q['id']:q for q in catalog(con,True)}
        category_names=dict(con.execute('SELECT id,name FROM categories'))
        slot_names=dict(con.execute('SELECT id,difficulty FROM slots'))
        rows=[]
        for qid,payload,revision in con.execute('SELECT question_id,payload,base_revision FROM question_drafts ORDER BY question_id'):
            q=json.loads(payload)
            q['topic']=category_names.get(q['category_id'],'Unbekannte Kategorie')
            q['difficulty']=slot_names.get(q['slot_id'],'Unbekannte Schwierigkeit')
            rows.append(dict(id=qid,current=current[qid],draft=q,conflict=current[qid]['revision']!=revision))
        game=con.execute('SELECT game_number FROM games WHERE active=1 ORDER BY id DESC LIMIT 1').fetchone()
    return render_template('admin/drafts.html',rows=rows,game_number=game[0] if game else None)
