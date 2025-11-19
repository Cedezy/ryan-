from flask import Flask, render_template, url_for, abort, request, redirect, session, flash, g, make_response
import os
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import sqlite3

app = Flask(__name__)
app.secret_key = "dev-secret-change-me"
UPLOAD_FOLDER = os.path.join(app.root_path, 'static', 'uploads')
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "svg"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
DB_PATH = os.path.join(app.root_path, 'data.sqlite')


def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db


def init_db():
    db = sqlite3.connect(DB_PATH)
    cur = db.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user'
    )''')
    cur.execute('''CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        username TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (post_id) REFERENCES posts(id)
    )''')
    db.commit()
    db.close()


def create_user(username: str, password: str):
    db = get_db()
    try:
        db.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)',
                   (username, generate_password_hash(password), 'user'))
        db.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def find_user(username: str):
    db = get_db()
    cur = db.execute('SELECT id, username, password, role FROM users WHERE username = ?', (username,))
    row = cur.fetchone()
    return row


def get_post_comments(post_id: int):
    db = get_db()
    cur = db.execute('SELECT id, post_id, username, content, created_at FROM comments WHERE post_id = ? ORDER BY created_at DESC', (post_id,))
    return cur.fetchall()


def add_comment(post_id: int, username: str, content: str):
    db = get_db()
    db.execute('INSERT INTO comments (post_id, username, content) VALUES (?, ?, ?)', (post_id, username, content))
    db.commit()
    return True


def delete_comment(comment_id: int):
    db = get_db()
    db.execute('DELETE FROM comments WHERE id = ?', (comment_id,))
    db.commit()


def get_comment(comment_id: int):
    db = get_db()
    cur = db.execute('SELECT id, post_id, username, content FROM comments WHERE id = ?', (comment_id,))
    return cur.fetchone()


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

# Ensure DB and default user exist
init_db()
# create default admin if not present
try:
    # connect directly to avoid get_db() before app context
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute('SELECT username FROM users WHERE username = ?', ('admin',))
    if cur.fetchone() is None:
        conn.execute('INSERT INTO users (username, password, role) VALUES (?, ?, ?)', ('admin', generate_password_hash('icecream'), 'admin'))
        conn.commit()
    conn.close()
except Exception:
    pass

# Ensure legacy databases have role column
try:
    conn = sqlite3.connect(DB_PATH)
    # Add role column if it doesn't exist
    conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")
    conn.commit()
    conn.close()
except Exception:
    # ignore if column exists or other issues
    pass

# In-memory sample posts data
posts = []

# Simple hard-coded user for demo auth
USER_CREDENTIALS = {"username": "admin", "password": "icecream"}


def search_posts(query: str):
    if not query:
        return posts
    q = query.lower()
    return [p for p in posts if q in p["title"].lower() or q in p.get("summary", "").lower() or q in p.get("content", "").lower()]


def allowed_file(filename: str):
    if not filename:
        return False
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload(file_storage):
    if not file_storage or file_storage.filename == '':
        return None
    if not allowed_file(file_storage.filename):
        return None
    filename = secure_filename(file_storage.filename)
    ts = datetime.utcnow().strftime('%Y%m%d%H%M%S')
    filename = f"{ts}_{filename}"
    path = os.path.join(UPLOAD_FOLDER, filename)
    file_storage.save(path)
    return filename


@app.route("/")
def index():
    # Redirect home to blog to consolidate views
    return redirect(url_for("blog"))


@app.route("/blog")
def blog():
    all_posts = sorted(posts, key=lambda p: p["id"], reverse=True)
    return render_template("blog.html", posts=all_posts)


@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    results = search_posts(q)
    return render_template("blog.html", posts=results, query=q)


@app.route("/post/<int:post_id>")
def post_view(post_id: int):
    post = next((p for p in posts if p["id"] == post_id), None)
    if not post:
        abort(404)
    comments = get_post_comments(post_id)
    return render_template(post["template"], post=post, comments=comments)


@app.route('/post/create', methods=['GET', 'POST'])
def create_post():
    if not session.get('user'):
        flash('Please login to create posts.', 'warning')
        return redirect(url_for('login'))
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        summary = request.form.get('summary', '').strip()
        content = request.form.get('content', '').strip()
        author = session.get('user')
        image_file = request.files.get('image')
        image_name = save_upload(image_file)
        new_id = max([p['id'] for p in posts]) + 1 if posts else 1
        post = {
            'id': new_id,
            'title': title,
            'date': datetime.utcnow().strftime('%Y-%m-%d'),
            'author': author,
            'summary': summary,
            'template': 'post_form_show.html',
            'content': content,
            'image': image_name,
        }
        posts.append(post)
        flash('Post created.', 'success')
        return redirect(url_for('post_view', post_id=new_id))
    return render_template('post_form.html', action='Create', post=None)


@app.route('/post/<int:post_id>/edit', methods=['GET', 'POST'])
def edit_post(post_id: int):
    if not session.get('user'):
        flash('Please login to edit posts.', 'warning')
        return redirect(url_for('login'))
    post = next((p for p in posts if p['id'] == post_id), None)
    if not post:
        abort(404)
    # only allow the post author or admin to edit
    user = session.get('user')
    role = session.get('role')
    if not (user == post.get('author') or role == 'admin'):
        flash('You are not allowed to edit this post.', 'danger')
        return redirect(url_for('post_view', post_id=post_id))
    if request.method == 'POST':
        post['title'] = request.form.get('title', '').strip()
        post['summary'] = request.form.get('summary', '').strip()
        post['content'] = request.form.get('content', '').strip()
        image_file = request.files.get('image')
        image_name = save_upload(image_file)
        if image_name:
            post['image'] = image_name
        flash('Post updated.', 'success')
        return redirect(url_for('post_view', post_id=post_id))
    return render_template('post_form.html', action='Edit', post=post)


@app.route('/post/<int:post_id>/delete', methods=['POST'])
def delete_post(post_id: int):
    if not session.get('user'):
        flash('Please login to delete posts.', 'warning')
        return redirect(url_for('login'))
    global posts
    post = next((p for p in posts if p['id'] == post_id), None)
    if not post:
        abort(404)
    # only allow the post author or admin to delete
    user = session.get('user')
    role = session.get('role')
    if not (user == post.get('author') or role == 'admin'):
        flash('You are not allowed to delete this post.', 'danger')
        return redirect(url_for('post_view', post_id=post_id))
    # remove associated image
    if post.get('image'):
        try:
            os.remove(os.path.join(UPLOAD_FOLDER, post['image']))
        except Exception:
            pass
    posts = [p for p in posts if p['id'] != post_id]
    flash('Post deleted.', 'info')
    return redirect(url_for('blog'))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        # check database first
        user = find_user(username)
        if user and check_password_hash(user['password'], password):
            session["user"] = username
            session["role"] = user['role'] if 'role' in user.keys() else 'user'
            flash("Logged in successfully.")
            return redirect(url_for("index"))
        # fallback to legacy hard-coded credential
        if username == USER_CREDENTIALS["username"] and password == USER_CREDENTIALS["password"]:
            session["user"] = username
            session["role"] = 'admin'
            flash("Logged in successfully.")
            return redirect(url_for("index"))
        flash("Invalid credentials", "danger")
    # render login page with no-cache headers
    resp = make_response(render_template("login.html"))
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = '0'
    return resp


@app.route("/logout")
def logout():
    session.pop("user", None)
    flash("Logged out.")
    return redirect(url_for("index"))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm', '')
        if not username or not password:
            flash('Username and password are required.', 'danger')
            return render_template('register.html')
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')
        # try to create user
        ok = create_user(username, password)
        if not ok:
            flash('Username already taken.', 'danger')
            return render_template('register.html')
        flash('Registration successful. Please log in.', 'success')
        return redirect(url_for('login'))
    resp = make_response(render_template('register.html'))
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = '0'
    return resp


@app.route('/post/<int:post_id>/comment', methods=['POST'])
def add_post_comment(post_id: int):
    if not session.get('user'):
        flash('Please login to comment.', 'warning')
        return redirect(url_for('login'))
    post = next((p for p in posts if p["id"] == post_id), None)
    if not post:
        abort(404)
    content = request.form.get('content', '').strip()
    if content:
        add_comment(post_id, session.get('user'), content)
        flash('Comment added.', 'success')
    return redirect(url_for('post_view', post_id=post_id))


@app.route('/comment/<int:comment_id>/delete', methods=['POST'])
def delete_post_comment(comment_id: int):
    if not session.get('user'):
        flash('Please login.', 'warning')
        return redirect(url_for('login'))
    comment = get_comment(comment_id)
    if not comment:
        abort(404)
    # only allow comment author or admin to delete
    if comment['username'] != session.get('user') and session.get('role') != 'admin':
        flash('You can only delete your own comments.', 'danger')
        return redirect(url_for('post_view', post_id=comment['post_id']))
    post_id = comment['post_id']
    delete_comment(comment_id)
    flash('Comment deleted.', 'info')
    return redirect(url_for('post_view', post_id=post_id))


@app.errorhandler(404)
def not_found(e):
    return render_template("layout.html", title="Not Found", content="<h2>404 - Not Found</h2>"), 404


if __name__ == "__main__":
    # For development only. Use a WSGI server for production.
    app.run(debug=True)
