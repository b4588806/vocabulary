"""
TOEIC 萬字學習系統 v5.0 - Flask API 後端
SQLite 資料庫 + RESTful API + 多用戶進度
部署：Render + Persistent Disk
"""
from flask import Flask, jsonify, request, send_from_directory, g
import sqlite3, os, random, time

app = Flask(__name__, static_folder='static')

DISK_PATH = '/data'
LOCAL_DB  = os.path.join(os.path.dirname(__file__), 'toeic.db')

def get_db_path():
    if os.path.isdir(DISK_PATH):
        return os.path.join(DISK_PATH, 'toeic.db')
    return LOCAL_DB

DB_PATH = get_db_path()

@app.after_request
def add_cors(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    response.headers['Access-Control-Allow-Methods'] = 'GET,POST,PUT,OPTIONS'
    return response

@app.route('/api/<path:p>', methods=['OPTIONS'])
def options(p): return '', 204

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db: db.close()

def get_user():
    uid = request.args.get('uid', '').strip()[:32]
    return uid if uid else 'default'

def ensure_schema(db):
    # 先做遷移（必須在 CREATE TABLE IF NOT EXISTS 之前）
    try:
        cols = [r[1] for r in db.execute("PRAGMA table_info(progress)").fetchall()]
        if cols and 'user_id' not in cols:
            db.executescript("""
            ALTER TABLE progress RENAME TO progress_old;
            CREATE TABLE progress (
                user_id  TEXT    NOT NULL DEFAULT 'default',
                word_id  INTEGER NOT NULL,
                level    INTEGER DEFAULT 0,
                reps     INTEGER DEFAULT 0,
                ef       REAL    DEFAULT 2.5,
                interval INTEGER DEFAULT 1,
                next_at  INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, word_id),
                FOREIGN KEY(word_id) REFERENCES words(id)
            );
            INSERT INTO progress (user_id,word_id,level,reps,ef,interval,next_at)
            SELECT 'default',word_id,level,reps,ef,interval,next_at FROM progress_old;
            DROP TABLE progress_old;
            """)
            db.commit()
            print("[TOEIC] 已遷移 progress 表 → 支援多用戶")
    except Exception as ex:
        print(f"[TOEIC] migration note: {ex}")

    db.executescript("""
    CREATE TABLE IF NOT EXISTS words (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        en          TEXT NOT NULL,
        zh          TEXT NOT NULL,
        pos         TEXT,
        cat         TEXT,
        cefr        TEXT,
        phonetic    TEXT,
        example_en  TEXT,
        example_zh  TEXT,
        pron_tip    TEXT
    );
    CREATE TABLE IF NOT EXISTS progress (
        user_id     TEXT    NOT NULL DEFAULT 'default',
        word_id     INTEGER NOT NULL,
        level       INTEGER DEFAULT 0,
        reps        INTEGER DEFAULT 0,
        ef          REAL    DEFAULT 2.5,
        interval    INTEGER DEFAULT 1,
        next_at     INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, word_id),
        FOREIGN KEY(word_id) REFERENCES words(id)
    );
    CREATE INDEX IF NOT EXISTS idx_cat       ON words(cat);
    CREATE INDEX IF NOT EXISTS idx_cefr      ON words(cefr);
    CREATE INDEX IF NOT EXISTS idx_next      ON progress(next_at);
    CREATE INDEX IF NOT EXISTS idx_prog_user ON progress(user_id);
    """)
    # 補習班欄位
    for col, td in [("collocations","TEXT DEFAULT ''"),("prepositions","TEXT DEFAULT ''"),
                    ("synonyms","TEXT DEFAULT ''"),("antonyms","TEXT DEFAULT ''"),
                    ("grammar_note","TEXT DEFAULT ''"),("toeic_tip","TEXT DEFAULT ''"),
                    ("word_family","TEXT DEFAULT ''"),("common_mistakes","TEXT DEFAULT ''")]:
        try: db.execute(f"ALTER TABLE words ADD COLUMN {col} {td}")
        except: pass
    db.commit()

def copy_db_to_disk():
    disk_db = os.path.join(DISK_PATH, 'toeic.db')
    if not os.path.isdir(DISK_PATH): return
    if os.path.exists(disk_db):
        try:
            conn = sqlite3.connect(disk_db)
            n = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
            conn.close()
            if n > 0: print(f"[TOEIC] Disk DB 已有 {n} 字，跳過複製"); return
        except: pass
    if os.path.exists(LOCAL_DB):
        import shutil; shutil.copy2(LOCAL_DB, disk_db)
        print(f"[TOEIC] 已將本地 DB 複製到 {disk_db}")

DB_PATH = get_db_path()
with app.app_context():
    copy_db_to_disk()
    DB_PATH = get_db_path()
    conn = sqlite3.connect(DB_PATH)
    ensure_schema(conn)
    total = conn.execute("SELECT COUNT(*) FROM words").fetchone()[0]
    conn.commit(); conn.close()
    print(f"[TOEIC] DB ready — {total} words @ {DB_PATH}")

@app.route('/')
def index(): return send_from_directory('static', 'index.html')

@app.route('/api/health')
def health():
    db = get_db()
    return jsonify({"ok": True, "words": db.execute("SELECT COUNT(*) FROM words").fetchone()[0], "db": DB_PATH})

@app.route('/api/users')
def list_users():
    db = get_db()
    rows = db.execute("""
        SELECT user_id, COUNT(*) as learned,
               SUM(CASE WHEN level=1 THEN 1 ELSE 0 END) as mastered,
               MAX(next_at) as last_active
        FROM progress WHERE reps>0 GROUP BY user_id ORDER BY learned DESC
    """).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route('/api/stats')
def stats():
    db=get_db(); uid=get_user()
    total    = db.execute("SELECT COUNT(*) FROM words").fetchone()[0]
    learned  = db.execute("SELECT COUNT(*) FROM progress WHERE user_id=? AND reps>0",(uid,)).fetchone()[0]
    mastered = db.execute("SELECT COUNT(*) FROM progress WHERE user_id=? AND level=1",(uid,)).fetchone()[0]
    due      = db.execute("SELECT COUNT(*) FROM progress WHERE user_id=? AND next_at<=? AND reps>0",(uid,int(time.time()*1000))).fetchone()[0]
    cats  = db.execute("SELECT w.cat,COUNT(*) as total,SUM(CASE WHEN p.reps>0 THEN 1 ELSE 0 END) as learned FROM words w LEFT JOIN progress p ON p.word_id=w.id AND p.user_id=? GROUP BY w.cat ORDER BY w.cat",(uid,)).fetchall()
    cefrs = db.execute("SELECT w.cefr,COUNT(*) as total,SUM(CASE WHEN p.reps>0 THEN 1 ELSE 0 END) as learned FROM words w LEFT JOIN progress p ON p.word_id=w.id AND p.user_id=? GROUP BY w.cefr ORDER BY w.cefr",(uid,)).fetchall()
    return jsonify({"total":total,"learned":learned,"mastered":mastered,"due":due,
                    "cats":[dict(r) for r in cats],"cefrs":[dict(r) for r in cefrs]})

@app.route('/api/words')
def words():
    db=get_db(); uid=get_user()
    cat=request.args.get('cat','all'); cefr=request.args.get('cefr','all')
    q=request.args.get('q',''); status=request.args.get('status','all')
    limit=int(request.args.get('limit',50)); offset=int(request.args.get('offset',0))
    where,params=["1=1"],[]
    if cat!='all': where.append("w.cat=?"); params.append(cat)
    if cefr!='all': where.append("w.cefr=?"); params.append(cefr)
    if q: where.append("(w.en LIKE ? OR w.zh LIKE ?)"); params+=[f'%{q}%',f'%{q}%']
    now_ms=int(time.time()*1000)
    if status=='learned': where.append("p.reps>0")
    elif status=='unlearned': where.append("(p.reps IS NULL OR p.reps=0)")
    elif status=='due': where.append(f"p.next_at<={now_ms} AND p.reps>0")
    elif status=='mastered': where.append("p.level=1")
    cond=' AND '.join(where)
    rows=db.execute(f"SELECT w.*,COALESCE(p.level,0) level,COALESCE(p.reps,0) reps,COALESCE(p.ef,2.5) ef,COALESCE(p.interval,1) interval,COALESCE(p.next_at,0) next_at FROM words w LEFT JOIN progress p ON p.word_id=w.id AND p.user_id=? WHERE {cond} ORDER BY COALESCE(p.reps,0) ASC,w.id ASC LIMIT ? OFFSET ?",[uid]+params+[limit,offset]).fetchall()
    total=db.execute(f"SELECT COUNT(*) FROM words w LEFT JOIN progress p ON p.word_id=w.id AND p.user_id=? WHERE {cond}",[uid]+params).fetchone()[0]
    return jsonify({"total":total,"words":[dict(r) for r in rows]})

@app.route('/api/flashcard')
def flashcard():
    db=get_db(); uid=get_user()
    cat=request.args.get('cat','all'); cefr=request.args.get('cefr','all')
    mode=request.args.get('mode','smart'); limit=int(request.args.get('limit',20))
    where,params=["1=1"],[]
    if cat!='all': where.append("w.cat=?"); params.append(cat)
    if cefr!='all': where.append("w.cefr=?"); params.append(cefr)
    now_ms=int(time.time()*1000)
    if mode=='new': where.append("(p.reps IS NULL OR p.reps=0)")
    elif mode=='due': where.append(f"p.next_at<={now_ms} AND p.reps>0")
    rows=db.execute(f"SELECT w.*,COALESCE(p.level,0) level,COALESCE(p.reps,0) reps,COALESCE(p.ef,2.5) ef,COALESCE(p.interval,1) interval,COALESCE(p.next_at,0) next_at FROM words w LEFT JOIN progress p ON p.word_id=w.id AND p.user_id=? WHERE {' AND '.join(where)} ORDER BY COALESCE(p.next_at,0) ASC,RANDOM() LIMIT ?",[uid]+params+[limit]).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route('/api/progress/<int:word_id>', methods=['POST'])
def update_progress(word_id):
    data=request.get_json(); rating=int(data.get('rating',3))
    uid=data.get('uid','default').strip()[:32] or 'default'
    db=get_db()
    row=db.execute("SELECT * FROM progress WHERE user_id=? AND word_id=?",(uid,word_id)).fetchone()
    if not row:
        db.execute("INSERT OR IGNORE INTO progress (user_id,word_id) VALUES (?,?)",(uid,word_id)); db.commit()
        row=db.execute("SELECT * FROM progress WHERE user_id=? AND word_id=?",(uid,word_id)).fetchone()
    reps,ef,interval=row['reps'],row['ef'],row['interval']; reps+=1
    if rating==1: reps=0;interval=1;level=3
    elif rating==2: interval=max(1,round(interval*0.7));level=2
    elif rating==3: interval=round(interval*ef);level=2 if reps<5 else 1
    else: interval=round(interval*ef*1.3);level=1
    ef=max(1.3,ef+(0.1-(4-rating)*(0.08+(4-rating)*0.02)))
    next_at=int(time.time()*1000)+interval*86400000
    db.execute("UPDATE progress SET reps=?,ef=?,interval=?,level=?,next_at=? WHERE user_id=? AND word_id=?",(reps,ef,interval,level,next_at,uid,word_id)); db.commit()
    return jsonify({"ok":True,"reps":reps,"interval":interval,"next_at":next_at})

@app.route('/api/quiz')
def quiz():
    db=get_db(); cat=request.args.get('cat','all'); cefr=request.args.get('cefr','all'); n=int(request.args.get('n',20))
    where,params=["1=1"],[]
    if cat!='all': where.append("w.cat=?"); params.append(cat)
    if cefr!='all': where.append("w.cefr=?"); params.append(cefr)
    rows=db.execute(f"SELECT w.* FROM words w WHERE {' AND '.join(where)} ORDER BY RANDOM() LIMIT ?",params+[n]).fetchall()
    all_zh=[r['zh'] for r in db.execute("SELECT zh FROM words ORDER BY RANDOM() LIMIT 100").fetchall()]
    all_en=[r['en'] for r in db.execute("SELECT en FROM words ORDER BY RANDOM() LIMIT 100").fetchall()]
    questions=[]
    for r in rows:
        d_zh=[x for x in random.sample(all_zh,min(6,len(all_zh))) if x!=r['zh']][:3]
        d_en=[x for x in random.sample(all_en,min(6,len(all_en))) if x!=r['en']][:3]
        questions.append({"id":r['id'],"en":r['en'],"zh":r['zh'],"pos":r['pos'],"cat":r['cat'],"cefr":r['cefr'],
            "example_en":r['example_en'],"example_zh":r['example_zh'],"pron_tip":r['pron_tip'],
            "opts_zh":random.sample([r['zh']]+d_zh,len([r['zh']]+d_zh)),
            "opts_en":random.sample([r['en']]+d_en,len([r['en']]+d_en))})
    return jsonify(questions)

@app.route('/api/search')
def search():
    db=get_db(); uid=get_user(); q=request.args.get('q','')
    if not q: return jsonify([])
    rows=db.execute("SELECT w.en,w.zh,w.pos,w.cat,w.cefr,COALESCE(p.reps,0) reps FROM words w LEFT JOIN progress p ON p.word_id=w.id AND p.user_id=? WHERE w.en LIKE ? OR w.zh LIKE ? ORDER BY COALESCE(p.reps,0) DESC LIMIT 10",(uid,f'{q}%',f'%{q}%')).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route('/api/reset', methods=['POST'])
def reset():
    db=get_db(); uid=get_user()
    db.execute("UPDATE progress SET level=0,reps=0,ef=2.5,interval=1,next_at=0 WHERE user_id=?",(uid,)); db.commit()
    return jsonify({"ok":True,"msg":f"用戶 {uid} 的進度已重置"})

@app.route('/api/words/<int:word_id>')
def get_word(word_id):
    db=get_db(); uid=get_user()
    row=db.execute("SELECT w.*,COALESCE(p.level,0) level,COALESCE(p.reps,0) reps,COALESCE(p.ef,2.5) ef,COALESCE(p.interval,1) interval,COALESCE(p.next_at,0) next_at FROM words w LEFT JOIN progress p ON p.word_id=w.id AND p.user_id=? WHERE w.id=?",(uid,word_id)).fetchone()
    if not row: return jsonify({"error":"not found"}),404
    return jsonify(dict(row))

@app.route('/api/words/<int:word_id>/detail')
def word_detail(word_id):
    db=get_db(); row=db.execute("SELECT * FROM words WHERE id=?",(word_id,)).fetchone()
    if not row: return jsonify({"error":"not found"}),404
    d=dict(row); family_words=[]
    if d.get('word_family'):
        for part in d['word_family'].split('→'):
            term=part.strip().split('(')[0].strip()
            if term and term.lower()!=d['en'].lower():
                hit=db.execute("SELECT id,en,zh,pos FROM words WHERE LOWER(en)=LOWER(?) LIMIT 1",(term,)).fetchone()
                if hit: family_words.append(dict(hit))
    d['family_words']=family_words; syn_words=[]
    if d.get('synonyms'):
        for syn in d['synonyms'].split(',')[:4]:
            syn=syn.strip()
            if syn:
                hit=db.execute("SELECT id,en,zh,pos FROM words WHERE LOWER(en)=LOWER(?) LIMIT 1",(syn,)).fetchone()
                if hit: syn_words.append(dict(hit))
    d['syn_words']=syn_words
    return jsonify(d)

@app.route('/api/context')
def context():
    db=get_db(); cat=request.args.get('cat','all'); n=int(request.args.get('n',10))
    where,params=["w.example_en!='' AND w.example_en IS NOT NULL"],[]
    if cat!='all': where.append("w.cat=?"); params.append(cat)
    rows=db.execute(f"SELECT w.id,w.en,w.zh,w.pos,w.cat,w.cefr,w.example_en,w.example_zh,w.collocations,w.synonyms FROM words w WHERE {' AND '.join(where)} ORDER BY RANDOM() LIMIT ?",params+[n]).fetchall()
    all_en=[r['en'] for r in db.execute("SELECT en FROM words ORDER BY RANDOM() LIMIT 60").fetchall()]
    questions=[]
    for r in rows:
        rd=dict(r); distractors=[x for x in random.sample(all_en,min(10,len(all_en))) if x!=rd['en']][:3]
        opts=random.sample([rd['en']]+distractors,len([rd['en']]+distractors))
        questions.append({'id':rd['id'],'en':rd['en'],'zh':rd['zh'],'pos':rd['pos'],'cat':rd['cat'],'cefr':rd['cefr'],'sentence':rd['example_en'],'translation':rd['example_zh'],'options':opts})
    return jsonify(questions)

@app.route('/api/collocations')
def collocations():
    q=request.args.get('q','')
    if not q: return jsonify([])
    db=get_db()
    rows=db.execute("SELECT w.id,w.en,w.zh,w.pos,w.cat,w.cefr,w.collocations,w.prepositions,w.grammar_note,w.toeic_tip,w.word_family,w.synonyms,w.common_mistakes FROM words w WHERE (w.en LIKE ? OR w.collocations LIKE ? OR w.synonyms LIKE ?) AND w.collocations!='' LIMIT 10",(f'{q}%',f'%{q}%',f'%{q}%')).fetchall()
    return jsonify([dict(r) for r in rows])

@app.route('/api/toeic_drill')
def toeic_drill():
    db=get_db(); cat=request.args.get('cat','all'); mode=request.args.get('mode','mixed'); n=int(request.args.get('n',10))
    where="w.collocations!='' AND w.collocations IS NOT NULL"; params=[]
    if cat!='all': where+=" AND w.cat=?"; params.append(cat)
    rows=db.execute(f"SELECT w.*,COALESCE(p.reps,0) reps FROM words w LEFT JOIN progress p ON p.word_id=w.id WHERE {where} ORDER BY RANDOM() LIMIT ?",params+[n]).fetchall()
    all_col=[r['collocations'] for r in db.execute("SELECT collocations FROM words WHERE collocations!='' ORDER BY RANDOM() LIMIT 60").fetchall()]
    all_prep=['with','to','for','on','of','in','at','about','from','into']
    questions=[]
    for r in rows:
        rd=dict(r); qtype=mode if mode!='mixed' else random.choice(['collocation','preposition','synonym'])
        if qtype=='collocation' and rd.get('collocations'):
            correct=rd['collocations'].split('/')[0].strip()
            distractors=[c.split('/')[0].strip() for c in random.sample(all_col,min(6,len(all_col))) if c.split('/')[0].strip()!=correct][:3]
            opts=random.sample([correct]+distractors,len([correct]+distractors))
            questions.append({'id':rd['id'],'en':rd['en'],'zh':rd['zh'],'type':'collocation','question':f'Which collocation is correct with "{rd["en"]}"?','correct':correct,'options':opts,'grammar_note':rd.get('grammar_note',''),'toeic_tip':rd.get('toeic_tip','')})
        elif qtype=='preposition' and rd.get('prepositions'):
            prep_info=rd['prepositions']; parts=[p.strip() for p in prep_info.split('/')]; correct_prep=None
            for p in parts:
                for prep in all_prep:
                    if p.startswith(prep+' ') or p==prep: correct_prep=prep; break
                if correct_prep: break
            if correct_prep:
                wrong_preps=[p for p in all_prep if p!=correct_prep][:3]; opts=random.sample([correct_prep]+wrong_preps,4)
                questions.append({'id':rd['id'],'en':rd['en'],'zh':rd['zh'],'type':'preposition','question':f'Fill in the blank: {rd["en"]} ___ ?','hint':prep_info,'correct':correct_prep,'options':opts,'grammar_note':rd.get('grammar_note',''),'common_mistakes':rd.get('common_mistakes','')})
        elif qtype=='synonym' and rd.get('synonyms'):
            syns=[s.strip() for s in rd['synonyms'].split(',')]
            if syns:
                correct_syn=syns[0]; wrong=[r2['en'] for r2 in db.execute("SELECT en FROM words WHERE cat=? ORDER BY RANDOM() LIMIT 6",(rd['cat'],)).fetchall() if r2['en'] not in syns][:3]
                opts=random.sample([correct_syn]+wrong,min(4,len([correct_syn]+wrong)))
                questions.append({'id':rd['id'],'en':rd['en'],'zh':rd['zh'],'type':'synonym','question':f'Which word is the closest in meaning to "{rd["en"]}"?','correct':correct_syn,'options':opts,'word_family':rd.get('word_family',''),'toeic_tip':rd.get('toeic_tip','')})
    return jsonify(questions)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5050, debug=False)
