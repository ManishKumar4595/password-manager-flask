import os
import io
import random
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, send_file
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from cryptography.fernet import Fernet
from models import db, User, Credential
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont
from datetime import timedelta

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY') or 'dev-secret-please-change'
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///passwords.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
# session lifetime for reset code
app.permanent_session_lifetime = timedelta(minutes=15)

db.init_app(app)
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

FERNET_KEY = os.getenv('FERNET_KEY')
if not FERNET_KEY:
    raise RuntimeError("Set FERNET_KEY in .env")
fernet = Fernet(FERNET_KEY.encode())

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ensure DB created (Flask 3.x compatible)
with app.app_context():
    db.create_all()


# ---------- Auth routes ----------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']
        if User.query.filter_by(email=email).first():
            flash('User already exists', 'danger')
            return redirect(url_for('register'))
        user = User(email=email, password_hash=generate_password_hash(password))
        db.session.add(user)
        db.session.commit()
        flash('Account created. Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out', 'info')
    return redirect(url_for('login'))


# ---------- Forgot / Reset password ----------
@app.route('/forgot', methods=['GET','POST'])
def forgot():
    # Step 1: Ask for email -> generate 4-digit code and show image
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        user = User.query.filter_by(email=email).first()
        if not user:
            flash('No account found with that email', 'danger')
            return redirect(url_for('forgot'))
        # generate 4-digit code and store in session
        code = f"{random.randint(0,9999):04d}"
        session.permanent = True
        session['reset_email'] = email
        session['reset_code'] = code
        # optionally store timestamp if needed
        flash('A 4-digit verification image has been generated below. Enter the code and new password.', 'info')
        return render_template('forgot.html', show_captcha=True)
    return render_template('forgot.html', show_captcha=False)

@app.route('/captcha.png')
def captcha_image():
    # serve PNG of the code stored in session
    code = session.get('reset_code')
    if not code:
        # return a blank/placeholder
        code = "----"
    # create image
    width, height = 200, 70
    img = Image.new('RGB', (width, height), color=(255,255,255))
    draw = ImageDraw.Draw(img)
    # use a basic truetype font if available, else default
    try:
        font_path = os.path.join(os.path.dirname(__file__), 'static', 'fonts', 'arial.ttf')
        font = ImageFont.truetype(font_path, 42)
    except Exception:
        font = ImageFont.load_default()
    # draw digits with slight random offset
    for i, ch in enumerate(code):
        x = 10 + i*45 + random.randint(-5,5)
        y = 10 + random.randint(-5,5)
        draw.text((x,y), ch, fill=(0,0,0), font=font)
    # small noise lines
    for _ in range(6):
        x1 = random.randint(0,width); y1 = random.randint(0,height)
        x2 = random.randint(0,width); y2 = random.randint(0,height)
        draw.line(((x1,y1),(x2,y2)), fill=(100,100,100))
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return send_file(buf, mimetype='image/png')

@app.route('/reset', methods=['POST'])
def reset_password():
    # verify code and set new password
    email = session.get('reset_email')
    expected = session.get('reset_code')
    if not email or not expected:
        flash('Session expired or invalid. Start forgot process again.', 'danger')
        return redirect(url_for('forgot'))

    code = request.form.get('code','').strip()
    new_password = request.form.get('new_password','')
    if code != expected:
        flash('Invalid code', 'danger')
        return redirect(url_for('forgot'))
    if not new_password:
        flash('Please provide a new password', 'danger')
        return redirect(url_for('forgot'))
    user = User.query.filter_by(email=email).first()
    if not user:
        flash('User not found', 'danger')
        return redirect(url_for('forgot'))
    user.password_hash = generate_password_hash(new_password)
    db.session.commit()
    # clear reset session data
    session.pop('reset_code', None)
    session.pop('reset_email', None)
    flash('Password reset successful. Please login.', 'success')
    return redirect(url_for('login'))


# ---------- Dashboard / API ----------
@app.route('/')
@login_required
def dashboard():
    return render_template('dashboard.html')

@app.route('/api/credentials', methods=['GET','POST'])
@login_required
def credentials_api():
    if request.method == 'POST':
        data = request.get_json()
        site = data.get('site','').strip()
        username = data.get('username','').strip()
        password = data.get('password','')
        if not site or not password:
            return jsonify({'error':'site and password required'}), 400
        encrypted = fernet.encrypt(password.encode())
        cred = Credential(site=site, username=username, encrypted_password=encrypted, user_id=current_user.id)
        db.session.add(cred)
        db.session.commit()
        return jsonify({'id': cred.id, 'site': cred.site, 'username': cred.username}), 201

    q = request.args.get('q','').strip()
    query = Credential.query.filter_by(user_id=current_user.id)
    if q:
        query = query.filter(Credential.site.ilike(f'%{q}%') | Credential.username.ilike(f'%{q}%'))
    creds = query.order_by(Credential.id.desc()).all()
    result = []
    for c in creds:
        result.append({'id': c.id, 'site': c.site, 'username': c.username})
    return jsonify(result)

@app.route('/api/credentials/<int:cred_id>', methods=['GET','PUT','DELETE'])
@login_required
def credential_detail(cred_id):
    cred = Credential.query.filter_by(id=cred_id, user_id=current_user.id).first_or_404()
    if request.method == 'GET':
        pw = fernet.decrypt(cred.encrypted_password).decode()
        return jsonify({'id': cred.id, 'site': cred.site, 'username': cred.username, 'password': pw})
    if request.method == 'PUT':
        data = request.get_json()
        cred.site = data.get('site', cred.site)
        cred.username = data.get('username', cred.username)
        if 'password' in data and data['password']:
            cred.encrypted_password = fernet.encrypt(data['password'].encode())
        db.session.commit()
        return jsonify({'status':'updated'})
    if request.method == 'DELETE':
        db.session.delete(cred)
        db.session.commit()
        return jsonify({'status':'deleted'})

@app.route('/api/health')
def health():
    return jsonify({'status':'ok'})

if __name__ == '__main__':
    app.run(debug=True)
