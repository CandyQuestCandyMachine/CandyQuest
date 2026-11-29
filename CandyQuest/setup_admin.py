from getpass import getpass
from werkzeug.security import generate_password_hash
from database import initialize,connect

def main():
    initialize()
    username=input('Admin-Benutzername [admin]: ').strip() or 'admin'
    password=getpass('Neues Passwort (mindestens 12 Zeichen): ')
    if len(password)<12:raise SystemExit('Passwort zu kurz. Keine Änderung gespeichert.')
    if password!=getpass('Passwort wiederholen: '):raise SystemExit('Passwörter stimmen nicht überein.')
    with connect() as con:
        if con.execute('SELECT 1 FROM admin_users').fetchone():
            if input('Bestehenden Admin-Zugang ersetzen? JA: ')!='JA':raise SystemExit('Abgebrochen.')
        con.execute('DELETE FROM admin_users')
        con.execute('INSERT INTO admin_users(username,password_hash) VALUES(?,?)',(username,generate_password_hash(password)))
    print('Admin-Zugang eingerichtet. Anwendung bei Passwortwechsel neu starten.')
if __name__=='__main__':main()
