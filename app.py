import sys
import subprocess
import importlib.util

# ============================================================
#  AUTO MODULE INSTALLER (শুধু app.py রান করলেই কাজ করবে)
# ============================================================
def install_missing_modules():
    required = {
        'flask': 'flask',
        'flask_cors': 'flask-cors',
        'werkzeug': 'werkzeug',
        'pexpect': 'pexpect'
    }
    
    print("[System] Checking required modules...")
    for module_name, pip_name in required.items():
        if importlib.util.find_spec(module_name) is None:
            print(f"[System] Missing '{module_name}'. Installing...")
            try:
                subprocess.check_call([sys.executable, "-m", "pip", "install", pip_name])
                print(f"[System] '{pip_name}' installed successfully!")
            except Exception as e:
                print(f"[Error] Failed to install '{pip_name}': {e}")
                sys.exit(1)
    print("[System] All modules are ready.\n")

# রান করার আগেই চেক ও ইনস্টল করে নেবে
install_missing_modules()

# ============================================================
#  APP CODE STARTS HERE
# ============================================================
import os, uuid, shutil, threading, zipfile, sqlite3, re
from pathlib import Path, PurePosixPath
from functools import wraps
import pexpect
from flask import Flask, request, jsonify, send_from_directory, redirect, session
from flask_cors import CORS
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__, static_folder='static', static_url_path='/static')
app.secret_key = os.environ.get('SECRET_KEY', uuid.uuid4().hex)
CORS(app, supports_credentials=True)
app.config['MAX_CONTENT_LENGTH'] = 200 * 1024 * 1024

HOST = '0.0.0.0'
PORT = int(os.environ.get('PORT', '8080'))
ROOT = Path.home().resolve()
DB_PATH = ROOT / '.rony_glory_users.db'

sessions = {}
lock = threading.RLock()


# ============================================================
#  DATABASE
# ============================================================
def db_conn():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db_conn() as c:
        c.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

def email_valid(email):
    return bool(re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email))


# ============================================================
#  AUTH DECORATOR
# ============================================================
def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not session.get('user_id'):
            if request.path.startswith('/api/'):
                return jsonify(ok=False, error='Unauthorized'), 401
            return redirect('/login')
        return f(*a, **kw)
    return wrapper

def current_uid():
    return session.get('user_id')


# ============================================================
#  AUTH ROUTES
# ============================================================
@app.route('/login')
def login_page():
    if session.get('user_id'):
        return redirect('/')
    return send_from_directory('.', 'login.html')

@app.post('/api/auth/register')
def auth_register():
    d = request.get_json(silent=True) or {}
    email = str(d.get('email', '')).strip().lower()
    password = str(d.get('password', ''))

    if not email_valid(email):
        return jsonify(ok=False, error='Valid email din'), 400
    if len(password) < 6:
        return jsonify(ok=False, error='Password minimum 6 characters'), 400

    try:
        with db_conn() as c:
            c.execute(
                'INSERT INTO users (email, password_hash) VALUES (?, ?)',
                (email, generate_password_hash(password))
            )
            row = c.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()
        session['user_id'] = row['id']
        session['email'] = email
        return jsonify(ok=True, email=email)
    except sqlite3.IntegrityError:
        return jsonify(ok=False, error='Ei email diye account already ache'), 409
    except Exception as e:
        app.logger.exception('register failed')
        return jsonify(ok=False, error=str(e)), 500

@app.post('/api/auth/login')
def auth_login():
    d = request.get_json(silent=True) or {}
    email = str(d.get('email', '')).strip().lower()
    password = str(d.get('password', ''))

    with db_conn() as c:
        row = c.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()

    if not row or not check_password_hash(row['password_hash'], password):
        return jsonify(ok=False, error='Email/password bhul'), 401

    session['user_id'] = row['id']
    session['email'] = row['email']
    return jsonify(ok=True, email=row['email'])

@app.post('/api/auth/logout')
def auth_logout():
    uid = session.get('user_id')
    if uid:
        with lock:
            to_close = [sid for sid, v in sessions.items() if v.get('owner_id') == uid]
            for sid in to_close:
                item = sessions.pop(sid, None)
                if item:
                    try:
                        item['shell'].close(force=True)
                    except Exception:
                        pass
    session.clear()
    return jsonify(ok=True)

@app.get('/api/auth/me')
def auth_me():
    if session.get('user_id'):
        return jsonify(ok=True, email=session.get('email'))
    return jsonify(ok=False), 401


# ============================================================
#  SHELL / TERMINAL
# ============================================================
def shell_path():
    p = '/data/data/com.termux/files/usr/bin/bash'
    return p if os.path.exists(p) else (shutil.which('bash') or '/bin/sh')

def reader(sid):
    while True:
        with lock:
            item = sessions.get(sid)
            if not item: return
            sh = item['shell']
        if not sh.isalive(): return
        try:
            out = sh.read_nonblocking(4096, timeout=1)
            if out:
                with lock:
                    if sid in sessions:
                        sessions[sid]['buffer'].append(out)
                        sessions[sid]['buffer'] = sessions[sid]['buffer'][-2000:]
        except pexpect.TIMEOUT: continue
        except (pexpect.EOF, OSError): return
        except Exception: continue

def create_session(owner_id):
    sid, cmd = str(uuid.uuid4()), shell_path()
    try:
        env = os.environ.copy()
        env.update(PS1='', PROMPT_COMMAND='', TERM='dumb')
        args = ['--noprofile', '--norc', '-i'] if Path(cmd).name == 'bash' else []
        
        # টার্মিনাল ইউজারের নিজের ফোল্ডার থেকে শুরু হবে
        user_dir = ROOT / 'users' / str(owner_id)
        user_dir.mkdir(parents=True, exist_ok=True)
        
        sh = pexpect.spawn(
            cmd, args=args, encoding='utf-8', timeout=None,
            dimensions=(40, 120), echo=False, env=env, cwd=str(user_dir)
        )
        with lock:
            used = {v['name'] for v in sessions.values() if v.get('owner_id') == owner_id}
            n = 1
            while f'bot{n}' in used: n += 1
            sessions[sid] = {
                'shell': sh,
                'name': f'bot{n}',
                'buffer': [],
                'owner_id': owner_id,
            }
        threading.Thread(target=reader, args=(sid,), daemon=True).start()
        return sid
    except Exception:
        app.logger.exception('Terminal creation failed')
        return None

def get_user_session(sid, uid):
    with lock:
        item = sessions.get(sid)
        if item and item.get('owner_id') == uid:
            return item
    return None


# ============================================================
#  MAIN PAGE
# ============================================================
@app.route('/')
@login_required
def index():
    return send_from_directory('.', 'index.html')


# ============================================================
#  TERMINAL API
# ============================================================
@app.get('/api/sessions')
@login_required
def get_sessions():
    uid = current_uid()
    with lock:
        data = [
            {'id': k, 'name': v['name']}
            for k, v in sessions.items()
            if v.get('owner_id') == uid and v['shell'].isalive()
        ]
    return jsonify(sessions=data)

@app.post('/api/session/create')
@login_required
def api_create():
    uid = current_uid()
    sid = create_session(uid)
    if not sid:
        return jsonify(ok=False, error='Shell start hoyni'), 500
    with lock:
        name = sessions[sid]['name']
    return jsonify(ok=True, id=sid, name=name)

@app.post('/api/session/close')
@login_required
def api_close():
    uid = current_uid()
    sid = (request.get_json(silent=True) or {}).get('id')
    with lock:
        item = sessions.get(sid)
        if not item or item.get('owner_id') != uid:
            return jsonify(ok=False, error='Session not found'), 404
        sessions.pop(sid, None)
        try:
            item['shell'].close(force=True)
        except Exception:
            pass
    return jsonify(ok=True)

@app.post('/api/run')
@login_required
def api_run():
    uid = current_uid()
    d = request.get_json(silent=True) or {}
    sid = d.get('session_id')
    cmd = str(d.get('cmd', '')).strip()
    item = get_user_session(sid, uid)
    if not item or not cmd:
        return jsonify(ok=False, error='Session/command missing'), 400
    try:
        item['shell'].sendline(cmd)
        return jsonify(ok=True)
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500

@app.get('/api/output')
@login_required
def api_output():
    uid = current_uid()
    sid = request.args.get('session_id')
    item = get_user_session(sid, uid)
    if not item:
        return jsonify(error='Session expired'), 404
    with lock:
        out = ''.join(item['buffer'])
        item['buffer'].clear()
    return jsonify(output=out)


# ============================================================
#  FILE MANAGER API
# ============================================================
def user_root():
    uid = current_uid()
    base = ROOT / 'users' / str(uid)
    base.mkdir(parents=True, exist_ok=True)
    return base

def safe_user_path(value=''):
    base = user_root()
    p = (base / str(value or '').replace('\\', '/').lstrip('/')).resolve()
    if p != base and base not in p.parents:
        raise ValueError('নিজের folder এর বাইরে access নিষিদ্ধ')
    return p

@app.get('/api/files')
@login_required
def files_list():
    try:
        base = user_root()
        folder = safe_user_path(request.args.get('path', ''))
        if not folder.is_dir():
            return jsonify(ok=False, error='Folder not found'), 404
        items = []
        for p in sorted(folder.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            items.append({
                'name': p.name,
                'is_dir': p.is_dir(),
                'size': p.stat().st_size if p.is_file() else None
            })
        rel = str(folder.relative_to(base))
        parent = str(folder.parent.relative_to(base)) if folder != base else None
        return jsonify(ok=True, path=rel, parent=parent, items=items)
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 403

@app.post('/api/files/upload')
@login_required
def files_upload():
    try:
        folder = safe_user_path(request.form.get('path', ''))
        if not folder.is_dir():
            return jsonify(ok=False, error='Folder not found'), 404
        saved = []
        for f in request.files.getlist('files'):
            name = secure_filename(f.filename or '')
            if name:
                f.save(str(folder / name))
                saved.append(name)
        return jsonify(ok=True, saved=saved)
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 403

@app.post('/api/files/unzip')
@login_required
def files_unzip():
    d = request.get_json(silent=True) or {}
    try:
        base = user_root()
        zpath = safe_user_path(d.get('file', ''))
        dest = safe_user_path(d.get('path', ''))
        if not zpath.is_file() or zpath.suffix.lower() != '.zip':
            return jsonify(ok=False, error='Valid ZIP file select korun'), 400
        with zipfile.ZipFile(zpath) as z:
            for m in z.infolist():
                name = m.filename.replace('\\', '/')
                target = (dest / name).resolve()
                if (name.startswith('/') or '..' in PurePosixPath(name).parts
                        or (target != dest and base not in target.parents and target != base)):
                    return jsonify(ok=False, error='ZIP-er moddhe unsafe path ache'), 400
            z.extractall(dest)
        return jsonify(ok=True, message=f'{len(z.infolist())} item extract hoyeche')
    except zipfile.BadZipFile:
        return jsonify(ok=False, error='ZIP file invalid/damaged'), 400
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 403

@app.post('/api/files/mkdir')
@login_required
def files_mkdir():
    d = request.get_json(silent=True) or {}
    try:
        folder = safe_user_path(d.get('path', ''))
        name = str(d.get('name', '')).strip()
        if not name or name in ('.', '..') or '/' in name or '\\' in name:
            return jsonify(ok=False, error='Valid folder name দিন'), 400
        target = (folder / name).resolve()
        if target.parent != folder:
            return jsonify(ok=False, error='Invalid folder name'), 400
        target.mkdir()
        return jsonify(ok=True, name=name)
    except FileExistsError:
        return jsonify(ok=False, error='এই নামে ফাইল/ফোল্ডার আগে থেকেই আছে'), 409
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 403
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500

@app.post('/api/files/rename')
@login_required
def files_rename():
    d = request.get_json(silent=True) or {}
    try:
        folder = safe_user_path(d.get('path', ''))
        old_name = str(d.get('old_name', '')).strip()
        new_name = str(d.get('new_name', '')).strip()
        if (not old_name or not new_name
                or old_name in ('.', '..') or new_name in ('.', '..')
                or '/' in old_name or '\\' in old_name
                or '/' in new_name or '\\' in new_name):
            return jsonify(ok=False, error='Valid old/new name দিন'), 400
        source = (folder / old_name).resolve()
        target = (folder / new_name).resolve()
        if source.parent != folder or target.parent != folder:
            return jsonify(ok=False, error='Invalid path'), 400
        if not source.exists():
            return jsonify(ok=False, error='File/folder পাওয়া যায়নি'), 404
        if target.exists():
            return jsonify(ok=False, error='এই নামে অন্য ফাইল/ফোল্ডার আছে'), 409
        source.rename(target)
        return jsonify(ok=True, name=new_name)
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 403
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500

@app.post('/api/files/delete')
@login_required
def files_delete():
    d = request.get_json(silent=True) or {}
    try:
        folder = safe_user_path(d.get('path', ''))
        name = str(d.get('name', '')).strip()
        if not name or name in ('.', '..') or '/' in name or '\\' in name:
            return jsonify(ok=False, error='Valid name দিন'), 400
        target = (folder / name).resolve()
        if target.parent != folder:
            return jsonify(ok=False, error='Invalid path'), 400
        if not target.exists():
            return jsonify(ok=False, error='File/folder পাওয়া যায়নি'), 404
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return jsonify(ok=True, name=name)
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 403
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500


# ============================================================
#  IMPORT (ম্যানুয়াল বাটনের জন্য)
# ============================================================
@app.post('/api/import')
@login_required
def import_modules():
    req = ROOT / 'requirements.txt'
    if not req.is_file():
        return jsonify(ok=False, output='requirements.txt home folder-e nei')
    try:
        pip = shutil.which('pip') or shutil.which('pip3') or 'pip'
        p = subprocess.run(
            [pip, 'install', '-r', str(req)],
            cwd=str(ROOT), capture_output=True, text=True, timeout=600
        )
        return jsonify(ok=p.returncode == 0, output=(p.stdout or '') + (p.stderr or ''))
    except Exception as e:
        return jsonify(ok=False, output=str(e)), 500


# ============================================================
#  RUN
# ============================================================
if __name__ == '__main__':
    init_db()
    print(f'RONY GLORY server: http://{HOST}:{PORT}')
    print(f'Login page       : http://localhost:{PORT}/login')
    app.run(host=HOST, port=PORT, threaded=True, debug=False)