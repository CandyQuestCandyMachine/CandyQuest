"""Bereinigtes Datenmodell Messe-Release mit vier aktiven Slots, ohne alte Punkte- und Migrationslogik."""
from pathlib import Path
import sqlite3,json,os
ROOT=Path(__file__).resolve().parent
DB_PATH=Path(os.environ.get('CANDY_QUEST_DB',str(ROOT/'candyquest.db')))

def connect():
    con=sqlite3.connect(DB_PATH,timeout=15)
    con.execute('PRAGMA foreign_keys=ON')
    return con

def initialize():
    with connect() as con:
        exists=con.execute("SELECT 1 FROM sqlite_master WHERE name='schema_versions'").fetchone()
        if exists:
            if not con.execute('SELECT 1 FROM schema_versions WHERE version=100').fetchone():
                raise RuntimeError('Diese bereinigte Version benötigt die mitgelieferte Messe-Release mit vier aktiven Slots-Datenbank. Alte Datenbank nicht hineinkopieren.')
        else:
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone():
                raise RuntimeError('Unbekannte Datenbank. Keine automatische Änderung vorgenommen.')
            schema=(ROOT/'data/schema.sql').read_text(encoding='utf-8')
            con.executescript('BEGIN IMMEDIATE;\n'+schema)
            seed=json.loads((ROOT/'data/catalog_seed.json').read_text(encoding='utf-8'))
            for table in ('difficulty_levels','categories','slots','questions','answers'):
                rows=seed[table]
                if rows:con.executemany('INSERT INTO '+table+' VALUES('+','.join('?' for _ in rows[0])+')',rows)
            con.execute('INSERT INTO schema_versions VALUES(100)')
        if not con.execute('SELECT 1 FROM games WHERE active=1').fetchone():
            number=con.execute('SELECT COALESCE(MAX(game_number),0)+1 FROM games').fetchone()[0]
            cur=con.execute('INSERT INTO games(game_number,active) VALUES(?,1)',(number,))
            snapshot_game(con,cur.lastrowid)
        else:
            gid=con.execute('SELECT id FROM games WHERE active=1 ORDER BY id DESC LIMIT 1').fetchone()[0]
            if not con.execute('SELECT 1 FROM game_questions WHERE game_id=?',(gid,)).fetchone():snapshot_game(con,gid)
        if con.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('Ungültige Datenbankbeziehungen')

def load_levels():
    """Return only difficulty levels that have an active output slot."""
    with connect() as con:
        return [
            row[0]
            for row in con.execute(
                """SELECT d.name
                   FROM difficulty_levels d
                   JOIN slots s ON s.difficulty=d.name
                   WHERE s.active=1
                   ORDER BY d.display_order"""
            )
        ]


def catalog(con, include_inactive=False):
    out=[]
    sql='SELECT q.id,c.id,c.name,q.question_text,q.slot_id,s.difficulty,q.active,q.revision FROM questions q JOIN categories c ON c.id=q.category_id JOIN slots s ON s.id=q.slot_id WHERE s.active=1'
    if not include_inactive:sql+=' AND q.active=1'
    sql+=' ORDER BY c.display_order,s.display_order'
    for row in con.execute(sql).fetchall():
        a=con.execute('SELECT answer_text,is_correct FROM answers WHERE question_id=? ORDER BY display_order',(row[0],)).fetchall()
        correct=[x[0] for x in a if x[1]]
        if len(a)!=4 or len(correct)!=1:raise ValueError('Ungültige Antworten')
        out.append(dict(id=row[0],category_id=row[1],topic=row[2],question=row[3],slot_id=row[4],difficulty=row[5],active=row[6],revision=row[7],answers=[x[0] for x in a],correct=correct[0]))
    return out


def snapshot_game(con,gid):
    for q in catalog(con):con.execute('INSERT OR IGNORE INTO game_questions VALUES(?,?,?)',(gid,q['id'],json.dumps(q,ensure_ascii=False)))


def load_questions():
    with connect() as con:
        row=con.execute('SELECT id FROM games WHERE active=1 ORDER BY id DESC LIMIT 1').fetchone()
        return [json.loads(r[0]) for r in con.execute('SELECT payload FROM game_questions WHERE game_id=? ORDER BY question_id',(row[0],))] if row else []


def load_slots():
    with connect() as con:
        return {r[0]:dict(slot=r[0],difficulty=r[1],candy=r[2],image=r[3],img_class=r[4],capacity=r[5]) for r in con.execute('SELECT id,difficulty,candy,image,img_class,capacity FROM slots WHERE active=1 ORDER BY display_order')}


def apply_drafts(con):
    for qid,payload,base_revision in con.execute('SELECT question_id,payload,base_revision FROM question_drafts').fetchall():
        previous=next(q for q in catalog(con,True) if q['id']==qid)
        if previous['revision']!=base_revision:raise ValueError('Entwurfskonflikt')
        con.execute('INSERT INTO question_versions(question_id,revision,payload) VALUES(?,?,?)',(qid,base_revision,json.dumps(previous,ensure_ascii=False)))
        q=json.loads(payload)
        con.execute('UPDATE questions SET category_id=?,question_text=?,slot_id=?,active=?,revision=revision+1 WHERE id=?',(q['category_id'],q['question'],q['slot_id'],q['active'],qid))
        con.execute('DELETE FROM answers WHERE question_id=?',(qid,))
        for i,a in enumerate(q['answers']):con.execute('INSERT INTO answers(question_id,answer_text,is_correct,display_order) VALUES(?,?,?,?)',(qid,a,int(i==q['correct_index']),i+1))
    con.execute('DELETE FROM question_drafts')


