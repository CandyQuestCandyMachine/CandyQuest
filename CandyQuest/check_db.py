from database import initialize,connect
if __name__=='__main__':
    initialize()
    with connect() as c:
        print(c.execute('PRAGMA integrity_check').fetchone()[0])
        print(c.execute('PRAGMA foreign_key_check').fetchall())
        for t in ('questions','answers','games','results','question_drafts'):
            print(t,c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0])
