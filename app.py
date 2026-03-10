import os
import re
from dataclasses import dataclass
from markupsafe import Markup
from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from dotenv import load_dotenv
from models import db, AdminUser, BlogPost

load_dotenv()

POSTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'posts')

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-change-me')
default_db = 'sqlite:////data/site.db' if os.path.isdir('/data') else 'sqlite:///site.db'
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', default_db)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'


@app.template_filter('paragraphs')
def paragraphs_filter(text):
    if not text:
        return ''
    paras = re.split(r'\n\s*\n', text.strip())
    html = ''.join(f'<p>{p.strip().replace(chr(10), "<br>")}</p>' for p in paras if p.strip())
    return Markup(html)


ADMIN_USER = os.environ.get('ADMIN_USER', 'admin')
ADMIN_PASS = os.environ.get('ADMIN_PASS', 'changeme')


def _slugify(text):
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    return re.sub(r'[\s_-]+', '-', text).strip('-')


@dataclass
class FilePost:
    title: str
    slug: str
    content: str


def load_file_posts():
    posts = []
    if not os.path.isdir(POSTS_DIR):
        return posts
    for fname in sorted(os.listdir(POSTS_DIR)):
        if not fname.endswith('.txt'):
            continue
        title = fname[:-4]
        filepath = os.path.join(POSTS_DIR, fname)
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        posts.append(FilePost(title=title, slug=_slugify(title), content=content))
    return posts


def get_file_post(slug):
    for p in load_file_posts():
        if p.slug == slug:
            return p
    return None


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(AdminUser, int(user_id))


@app.context_processor
def inject_posts():
    file_posts = load_file_posts()
    db_posts = BlogPost.query.order_by(BlogPost.created_at.desc()).all()
    all_posts = file_posts + db_posts
    return dict(nav_posts=all_posts, is_admin=current_user.is_authenticated)


# ── Public routes ──

@app.route('/')
def cv():
    return render_template('cv.html')


@app.route('/more')
def more():
    return render_template('more.html')


@app.route('/post/<slug>')
def post(slug):
    fp = get_file_post(slug)
    if fp:
        return render_template('post.html', post=fp)
    entry = BlogPost.query.filter_by(slug=slug).first_or_404()
    return render_template('post.html', post=entry)


# ── Auth routes ──

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin'))

    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')

        if username == ADMIN_USER and password == ADMIN_PASS:
            user = AdminUser.query.filter_by(username=ADMIN_USER).first()
            if not user:
                user = AdminUser(username=ADMIN_USER)
                db.session.add(user)
                db.session.commit()
            login_user(user)
            return redirect(url_for('admin'))

        flash('Invalid credentials.', 'error')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('cv'))


# ── Admin routes ──

@app.route('/admin')
@login_required
def admin():
    file_posts = load_file_posts()
    db_posts = BlogPost.query.order_by(BlogPost.created_at.desc()).all()
    return render_template('admin.html', posts=db_posts, file_posts=file_posts)


@app.route('/admin/new', methods=['GET', 'POST'])
@login_required
def admin_new():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        if title:
            post = BlogPost(title=title, content=content)
            db.session.add(post)
            db.session.commit()
            flash('Post created.', 'success')
            return redirect(url_for('admin'))
        flash('Title is required.', 'error')

    return render_template('admin_edit.html', post=None)


@app.route('/admin/edit/<int:post_id>', methods=['GET', 'POST'])
@login_required
def admin_edit(post_id):
    entry = BlogPost.query.get_or_404(post_id)

    if request.method == 'POST':
        entry.title = request.form.get('title', '').strip()
        entry.content = request.form.get('content', '').strip()
        if entry.title:
            db.session.commit()
            flash('Post updated.', 'success')
            return redirect(url_for('admin'))
        flash('Title is required.', 'error')

    return render_template('admin_edit.html', post=entry)


@app.route('/admin/delete/<int:post_id>', methods=['POST'])
@login_required
def admin_delete(post_id):
    entry = BlogPost.query.get_or_404(post_id)
    db.session.delete(entry)
    db.session.commit()
    flash('Post deleted.', 'success')
    return redirect(url_for('admin'))


# ── Bootstrap DB ──

with app.app_context():
    db.create_all()


if __name__ == '__main__':
    app.run(debug=True, port=5000)
