CREATE TABLE difficulty_levels(name TEXT PRIMARY KEY,display_order INTEGER NOT NULL UNIQUE);
CREATE TABLE categories(id INTEGER PRIMARY KEY,name TEXT NOT NULL UNIQUE,display_order INTEGER NOT NULL);
CREATE TABLE slots(id INTEGER PRIMARY KEY,difficulty TEXT NOT NULL UNIQUE REFERENCES difficulty_levels(name),candy TEXT NOT NULL,image TEXT NOT NULL,img_class TEXT NOT NULL,capacity INTEGER NOT NULL DEFAULT 5,display_order INTEGER NOT NULL UNIQUE,active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)));
CREATE TABLE questions(id INTEGER PRIMARY KEY,category_id INTEGER NOT NULL REFERENCES categories(id),question_text TEXT NOT NULL,slot_id INTEGER NOT NULL REFERENCES slots(id),active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),revision INTEGER NOT NULL DEFAULT 1,UNIQUE(category_id,slot_id));
CREATE TABLE answers(id INTEGER PRIMARY KEY,question_id INTEGER NOT NULL REFERENCES questions(id),answer_text TEXT NOT NULL,is_correct INTEGER NOT NULL CHECK(is_correct IN (0,1)),display_order INTEGER NOT NULL,UNIQUE(question_id,display_order));
CREATE TABLE games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_number INTEGER NOT NULL,
        started_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        ended_at DATETIME,
        active INTEGER NOT NULL DEFAULT 1
    );
CREATE TABLE results(id INTEGER PRIMARY KEY AUTOINCREMENT,timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,game_id INTEGER NOT NULL REFERENCES games(id),question_id INTEGER NOT NULL REFERENCES questions(id),topic TEXT,difficulty TEXT,selected_answer TEXT,correct_answer TEXT,success INTEGER CHECK(success IN (0,1)),candy TEXT,slot INTEGER REFERENCES slots(id),candy_image TEXT,question_slot_id INTEGER NOT NULL REFERENCES slots(id),UNIQUE(game_id,question_id));
CREATE TABLE admin_users(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL);
CREATE TABLE question_drafts(question_id INTEGER PRIMARY KEY REFERENCES questions(id),payload TEXT NOT NULL,base_revision INTEGER NOT NULL,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE question_versions(id INTEGER PRIMARY KEY,question_id INTEGER NOT NULL,revision INTEGER NOT NULL,payload TEXT NOT NULL,archived_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE game_questions(game_id INTEGER NOT NULL REFERENCES games(id),question_id INTEGER NOT NULL REFERENCES questions(id),payload TEXT NOT NULL,PRIMARY KEY(game_id,question_id));
CREATE UNIQUE INDEX one_correct_answer ON answers(question_id) WHERE is_correct=1;
CREATE TABLE schema_versions(version INTEGER PRIMARY KEY);
