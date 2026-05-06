import os
import io
import re
import base64
import logging
from datetime import datetime
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, jsonify, send_file
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user
)
import bcrypt
from PIL import Image

# ── Load environment variables ──────────────────────────────────────────────
load_dotenv()

# ── App setup ────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'fallback-dev-key-change-me')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///secure_campus.db').replace('postgres://', 'postgresql://')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB upload limit

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'warning'

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Models ───────────────────────────────────────────────────────────────────

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id            = db.Column(db.Integer, primary_key=True)
    username      = db.Column(db.String(80),  unique=True, nullable=False)
    email         = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    campus        = db.Column(db.String(10),  nullable=False)   # 'A' or 'B'
    role          = db.Column(db.String(20),  default='user')   # 'admin' or 'user'
    created_at    = db.Column(db.DateTime,    default=datetime.utcnow)
    is_active     = db.Column(db.Boolean,     default=True)

    def set_password(self, password):
        salt = bcrypt.gensalt()
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

    def check_password(self, password):
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))


class Message(db.Model):
    __tablename__ = 'messages'
    id          = db.Column(db.Integer, primary_key=True)
    sender_id   = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    content     = db.Column(db.Text,    nullable=False)
    campus_from = db.Column(db.String(10), nullable=False)
    campus_to   = db.Column(db.String(10), nullable=False)
    timestamp   = db.Column(db.DateTime, default=datetime.utcnow)
    is_read     = db.Column(db.Boolean,  default=False)

    sender   = db.relationship('User', foreign_keys=[sender_id],   backref='sent_messages')
    receiver = db.relationship('User', foreign_keys=[receiver_id], backref='received_messages')


class ActivityLog(db.Model):
    __tablename__ = 'logs'
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action     = db.Column(db.String(100), nullable=False)
    details    = db.Column(db.Text)
    ip_address = db.Column(db.String(45))
    timestamp  = db.Column(db.DateTime, default=datetime.utcnow)
    status     = db.Column(db.String(20), default='success')  # success / failed / warning

    user = db.relationship('User', backref='logs')


# ── Helpers ──────────────────────────────────────────────────────────────────

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def log_activity(action, details='', status='success', user_id=None):
    uid = user_id or (current_user.id if current_user.is_authenticated else None)
    entry = ActivityLog(
        user_id    = uid,
        action     = action,
        details    = details,
        ip_address = request.remote_addr,
        status     = status
    )
    db.session.add(entry)
    db.session.commit()


def validate_password(password):
    """Return list of unmet requirements (empty list = valid)."""
    errors = []
    if len(password) < 8:
        errors.append('At least 8 characters')
    if not re.search(r'[A-Z]', password):
        errors.append('At least one uppercase letter')
    if not re.search(r'[a-z]', password):
        errors.append('At least one lowercase letter')
    if not re.search(r'\d', password):
        errors.append('At least one number')
    if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
        errors.append('At least one special character')
    return errors


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            log_activity('Unauthorized admin access attempt', status='warning')
            flash('Admin access required.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


# ── Steganography helpers ─────────────────────────────────────────────────────

def hide_message_in_image(image_bytes: bytes, secret: str) -> bytes:
    """LSB steganography: embed secret text into PNG image bytes."""
    img = Image.open(io.BytesIO(image_bytes)).convert('RGB')
    pixels = list(img.getdata())

    # Encode secret with a delimiter
    binary_secret = ''.join(format(ord(c), '08b') for c in secret) + '1111111111111110'

    if len(binary_secret) > len(pixels) * 3:
        raise ValueError('Message too long for this image.')

    new_pixels = []
    bit_idx = 0
    for pixel in pixels:
        r, g, b = pixel
        if bit_idx < len(binary_secret):
            r = (r & ~1) | int(binary_secret[bit_idx]); bit_idx += 1
        if bit_idx < len(binary_secret):
            g = (g & ~1) | int(binary_secret[bit_idx]); bit_idx += 1
        if bit_idx < len(binary_secret):
            b = (b & ~1) | int(binary_secret[bit_idx]); bit_idx += 1
        new_pixels.append((r, g, b))

    out_img = Image.new('RGB', img.size)
    out_img.putdata(new_pixels)
    buf = io.BytesIO()
    out_img.save(buf, format='PNG')
    buf.seek(0)
    return buf.read()


def extract_message_from_image(image_bytes: bytes) -> str:
    """Extract LSB-encoded message from image bytes."""
    img = Image.open(io.BytesIO(image_bytes)).convert('RGB')
    pixels = list(img.getdata())

    bits = []
    for r, g, b in pixels:
        bits.extend([r & 1, g & 1, b & 1])

    chars = []
    for i in range(0, len(bits) - 15, 8):
        byte = bits[i:i+8]
        char_val = int(''.join(map(str, byte)), 2)
        # Check for stop delimiter (16-bit: 1111111111111110)
        if i + 16 <= len(bits):
            delimiter = bits[i:i+16]
            if delimiter == [1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,0]:
                break
        chars.append(chr(char_val))

    return ''.join(chars)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


# ── Auth ──────────────────────────────────────────────────────────────────────

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        campus   = request.form.get('campus', '')
        role     = request.form.get('role', 'user')

        # Basic validation
        if not all([username, email, password, campus]):
            flash('All fields are required.', 'danger')
            return render_template('register.html')

        if campus not in ('A', 'B'):
            flash('Invalid campus selection.', 'danger')
            return render_template('register.html')

        pw_errors = validate_password(password)
        if pw_errors:
            flash('Password requirements not met: ' + ', '.join(pw_errors), 'danger')
            return render_template('register.html')

        if User.query.filter_by(username=username).first():
            flash('Username already taken.', 'danger')
            return render_template('register.html')

        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return render_template('register.html')

        # Only allow admin role if no admin exists yet (first admin)
        if role == 'admin' and User.query.filter_by(role='admin').first():
            role = 'user'

        user = User(username=username, email=email, campus=campus, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        log_activity('User registered', f'Username: {username}, Campus: {campus}', user_id=user.id)
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = User.query.filter_by(username=username).first()

        if user and user.check_password(password):
            login_user(user)
            log_activity('Login success', f'Campus: {user.campus}', user_id=user.id)
            flash(f'Welcome back, {user.username}!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        else:
            log_activity('Login failed', f'Attempted username: {username}', status='failed')
            flash('Invalid username or password.', 'danger')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    log_activity('Logout', f'User {current_user.username} logged out')
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))


# ── Dashboard ─────────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    # Stats for the current user
    sent_count     = Message.query.filter_by(sender_id=current_user.id).count()
    received_count = Message.query.filter_by(receiver_id=current_user.id).count()
    unread_count   = Message.query.filter_by(receiver_id=current_user.id, is_read=False).count()
    recent_logs    = ActivityLog.query.filter_by(user_id=current_user.id)\
                                      .order_by(ActivityLog.timestamp.desc()).limit(5).all()
    return render_template('dashboard.html',
                           sent_count=sent_count,
                           received_count=received_count,
                           unread_count=unread_count,
                           recent_logs=recent_logs)


# ── Messaging ─────────────────────────────────────────────────────────────────

@app.route('/messaging', methods=['GET'])
@login_required
def messaging():
    users = User.query.filter(User.id != current_user.id).all()
    messages_sent = Message.query.filter_by(sender_id=current_user.id)\
                                 .order_by(Message.timestamp.desc()).all()
    messages_recv = Message.query.filter(
        (Message.receiver_id == current_user.id) |
        (Message.receiver_id == None)
    ).filter(Message.sender_id != current_user.id)\
     .order_by(Message.timestamp.desc()).all()
    # Mark received as read
    for m in messages_recv:
        if not m.is_read:
            m.is_read = True
    db.session.commit()
    return render_template('messaging.html', users=users,
                           messages_sent=messages_sent,
                           messages_recv=messages_recv)


@app.route('/send-message', methods=['POST'])
@login_required
def send_message():
    data        = request.get_json() or {}
    receiver_id = data.get('receiver_id')
    content     = data.get('content', '').strip()

    if not content:
        return jsonify({'success': False, 'error': 'Message cannot be empty.'}), 400

    receiver = User.query.get(receiver_id) if receiver_id else None

    msg = Message(
        sender_id   = current_user.id,
        receiver_id = receiver.id if receiver else None,
        content     = content,
        campus_from = current_user.campus,
        campus_to   = receiver.campus if receiver else 'ALL'
    )
    db.session.add(msg)
    db.session.commit()

    log_activity('Message sent',
                 f'To: {receiver.username if receiver else "broadcast"}, Campus: {current_user.campus}→{msg.campus_to}')
    return jsonify({'success': True, 'message': 'Message sent successfully.'})


@app.route('/get-messages', methods=['GET'])
@login_required
def get_messages():
    msgs = Message.query.filter(
        (Message.sender_id == current_user.id) |
        (Message.receiver_id == current_user.id) |
        (Message.receiver_id == None)  # broadcast messages
    ).order_by(Message.timestamp.desc()).limit(50).all()

    result = []
    for m in msgs:
        result.append({
            'id':          m.id,
            'sender':      m.sender.username,
            'receiver':    m.receiver.username if m.receiver else 'Broadcast',
            'content':     m.content,
            'campus_from': m.campus_from,
            'campus_to':   m.campus_to,
            'timestamp':   m.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            'is_read':     m.is_read,
            'is_mine':     m.sender_id == current_user.id
        })
    return jsonify(result)


# ── Steganography ─────────────────────────────────────────────────────────────

@app.route('/steganography')
@login_required
def steganography():
    return render_template('steganography.html')


@app.route('/steg-hide', methods=['POST'])
@login_required
def steg_hide():
    if 'image' not in request.files:
        return jsonify({'success': False, 'error': 'No image uploaded.'}), 400

    image_file = request.files['image']
    secret_msg = request.form.get('message', '').strip()

    if not secret_msg:
        return jsonify({'success': False, 'error': 'No message provided.'}), 400

    try:
        image_bytes = image_file.read()
        result_bytes = hide_message_in_image(image_bytes, secret_msg)
        encoded = base64.b64encode(result_bytes).decode('utf-8')

        log_activity('Steganography hide', f'Message length: {len(secret_msg)} chars')
        return jsonify({'success': True, 'image_data': encoded})
    except Exception as e:
        log_activity('Steganography hide failed', str(e), status='failed')
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/steg-extract', methods=['POST'])
@login_required
def steg_extract():
    if 'image' not in request.files:
        return jsonify({'success': False, 'error': 'No image uploaded.'}), 400

    image_file = request.files['image']
    try:
        image_bytes = image_file.read()
        message = extract_message_from_image(image_bytes)

        log_activity('Steganography extract', f'Extracted {len(message)} chars')
        return jsonify({'success': True, 'message': message})
    except Exception as e:
        log_activity('Steganography extract failed', str(e), status='failed')
        return jsonify({'success': False, 'error': str(e)}), 500


# ── Admin ─────────────────────────────────────────────────────────────────────

@app.route('/admin')
@login_required
@admin_required
def admin_dashboard():
    total_users    = User.query.count()
    total_messages = Message.query.count()
    total_logs     = ActivityLog.query.count()
    recent_logs    = ActivityLog.query.order_by(ActivityLog.timestamp.desc()).limit(20).all()
    return render_template('admin.html',
                           total_users=total_users,
                           total_messages=total_messages,
                           total_logs=total_logs,
                           recent_logs=recent_logs)


@app.route('/admin/users')
@login_required
@admin_required
def admin_users():
    users = User.query.order_by(User.created_at.desc()).all()
    return jsonify([{
        'id':         u.id,
        'username':   u.username,
        'email':      u.email,
        'campus':     u.campus,
        'role':       u.role,
        'is_active':  u.is_active,
        'created_at': u.created_at.strftime('%Y-%m-%d %H:%M:%S')
    } for u in users])


@app.route('/admin/logs')
@login_required
@admin_required
def admin_logs():
    logs = ActivityLog.query.order_by(ActivityLog.timestamp.desc()).limit(100).all()
    return jsonify([{
        'id':         l.id,
        'user':       l.user.username if l.user else 'Anonymous',
        'action':     l.action,
        'details':    l.details,
        'ip_address': l.ip_address,
        'status':     l.status,
        'timestamp':  l.timestamp.strftime('%Y-%m-%d %H:%M:%S')
    } for l in logs])


@app.route('/admin/toggle-user/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def toggle_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        return jsonify({'success': False, 'error': 'Cannot deactivate yourself.'}), 400
    user.is_active = not user.is_active
    db.session.commit()
    action = 'activated' if user.is_active else 'deactivated'
    log_activity(f'Admin {action} user', f'Target: {user.username}')
    return jsonify({'success': True, 'is_active': user.is_active})


# ── DB init & seed ────────────────────────────────────────────────────────────

def create_tables():
    with app.app_context():
        db.create_all()
        # Seed a default admin if none exists
        if not User.query.filter_by(role='admin').first():
            admin = User(
                username = 'admin',
                email    = 'admin@campus.edu',
                campus   = 'A',
                role     = 'admin'
            )
            admin.set_password('Admin@1234')
            db.session.add(admin)
            db.session.commit()
            logger.info('Default admin created: admin / Admin@1234')


# Initialize DB when module is loaded (needed for gunicorn)
create_tables()


if __name__ == '__main__':
    create_tables()
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') != 'production'
    app.run(debug=debug, host='0.0.0.0', port=port)
