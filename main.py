from flask import Flask, render_template, session, request, redirect, url_for, flash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from models import db, User
from forms import RegistrationForm, LoginForm
import os
import uuid
import json
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here-change-this'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///clicker.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'

# Инициализация
db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Пожалуйста, войдите для доступа'

# Создаём папку для загрузок
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def calculate_price(base_price, quantity):
    return int(base_price * (2 ** quantity))


def calculate_background_price(quantity):
    return int(1000 * (2 ** quantity))


# ГЛАВНОЕ ИСПРАВЛЕНИЕ - функция инициализации сессии
def init_session():
    """Инициализирует сессию для текущего пользователя"""
    if 'counter' not in session:
        session['counter'] = 0

    if 'upgrades' not in session:
        session['upgrades'] = {
            'base_power': {'quantity': 0, 'base_price': 100},
            'multiplayer': {'quantity': 0, 'base_price': 200}
        }
    else:
        # Проверяем наличие base_power
        if 'base_power' not in session['upgrades']:
            session['upgrades']['base_power'] = {'quantity': 0, 'base_price': 100}
        if 'multiplayer' not in session['upgrades']:
            session['upgrades']['multiplayer'] = {'quantity': 0, 'base_price': 200}

    if 'background' not in session:
        session['background'] = {
            'quantity': 0,
            'image': None,
            'filename': None,
            'can_change': True
        }
    else:
        if 'quantity' not in session['background']:
            session['background']['quantity'] = 0
        if 'image' not in session['background']:
            session['background']['image'] = None
        if 'filename' not in session['background']:
            session['background']['filename'] = None
        if 'can_change' not in session['background']:
            session['background']['can_change'] = True


def save_user_progress(user):
    if user and user.is_authenticated:
        user.total_clicks = session.get('counter', 0)
        user.upgrades_data = json.dumps(session.get('upgrades', {}))
        user.background_data = json.dumps(session.get('background', {}))
        user.last_active = datetime.utcnow()
        db.session.commit()


def load_user_progress(user):
    if user and user.is_authenticated:
        session['counter'] = user.total_clicks

        # Загружаем улучшения
        if user.upgrades_data:
            upgrades = json.loads(user.upgrades_data)
            # Проверяем наличие всех ключей
            if 'base_power' not in upgrades:
                upgrades['base_power'] = {'quantity': 0, 'base_price': 100}
            if 'multiplayer' not in upgrades:
                upgrades['multiplayer'] = {'quantity': 0, 'base_price': 200}
            session['upgrades'] = upgrades
        else:
            session['upgrades'] = {
                'base_power': {'quantity': 0, 'base_price': 100},
                'multiplayer': {'quantity': 0, 'base_price': 200}
            }

        # Загружаем фон
        if user.background_data:
            background = json.loads(user.background_data)
            if 'quantity' not in background:
                background['quantity'] = 0
            if 'image' not in background:
                background['image'] = None
            if 'filename' not in background:
                background['filename'] = None
            if 'can_change' not in background:
                background['can_change'] = True
            session['background'] = background
        else:
            session['background'] = {
                'quantity': 0,
                'image': None,
                'filename': None,
                'can_change': True
            }


@app.context_processor
def utility_processor():
    return dict(request=request, current_user=current_user)


@app.route('/')
def index():
    init_session()  # ВАЖНО: вызываем инициализацию

    base = 1 + session['upgrades']['base_power']['quantity']
    multiplier = 1 + session['upgrades']['multiplayer']['quantity']
    click_power = base * multiplier

    background_image = session['background'].get('image')
    background_style = "background: linear-gradient(135deg, #0095ff 0%, #ff2f00 90%);"

    if background_image:
        background_style = f"background-image: url('{background_image}'); background-size: cover; background-attachment: fixed;"

    return render_template('index.html',
                           counter=int(session['counter']),
                           click_power=click_power,
                           background_style=background_style)


@app.route('/increment', methods=['POST'])
@login_required
def increment():
    init_session()

    base = 1 + session['upgrades']['base_power']['quantity']
    multiplier = 1 + session['upgrades']['multiplayer']['quantity']
    click_power = base * multiplier

    session['counter'] = session['counter'] + click_power
    save_user_progress(current_user)

    return redirect('/')


@app.route('/shop')
@login_required
def shop():
    init_session()

    upgrades = {
        'base_power': {
            'quantity': session['upgrades']['base_power']['quantity'],
            'price': calculate_price(100, session['upgrades']['base_power']['quantity'])
        },
        'multiplayer': {
            'quantity': session['upgrades']['multiplayer']['quantity'],
            'price': calculate_price(200, session['upgrades']['multiplayer']['quantity'])
        }
    }

    base = 1 + session['upgrades']['base_power']['quantity']
    mult = 1 + session['upgrades']['multiplayer']['quantity']
    click_power = base * mult

    return render_template('shop.html',
                           total_clicks=session['counter'],
                           upgrades=upgrades,
                           click_power=click_power,
                           background_price=calculate_background_price(session['background']['quantity']),
                           background_quantity=session['background']['quantity'],
                           background_purchased=session['background']['quantity'] > 0,
                           background_image=session['background']['image'],
                           can_change_background=session['background']['can_change'])


@app.route('/buy', methods=['POST'])
@login_required
def buy():
    init_session()
    upgrade_type = request.form.get('upgrade')

    if upgrade_type == 'background':
        price = calculate_background_price(session['background']['quantity'])

        if session['counter'] >= price:
            session['counter'] -= price
            session['background']['quantity'] += 1
            session['background']['can_change'] = True
            flash(f'Куплен уровень фона {session["background"]["quantity"]}!', 'success')
        else:
            flash(f'Не хватает кликов! Нужно {price}', 'danger')

        save_user_progress(current_user)
        return redirect('/shop')

    if upgrade_type in session['upgrades']:
        price = calculate_price(session['upgrades'][upgrade_type]['base_price'],
                                session['upgrades'][upgrade_type]['quantity'])

        if session['counter'] >= price:
            session['counter'] -= price
            session['upgrades'][upgrade_type]['quantity'] += 1
            name = 'Базовую силу' if upgrade_type == 'base_power' else 'Множитель'
            flash(f'Куплено: {name}!', 'success')
        else:
            flash('Не хватает кликов!', 'danger')

    save_user_progress(current_user)
    return redirect('/shop')


@app.route('/upload_background', methods=['POST'])
@login_required
def upload_background():
    init_session()

    if session['background']['quantity'] == 0:
        flash('Сначала купите фон в магазине!', 'danger')
        return redirect('/shop')

    if not session['background']['can_change']:
        flash(f'Купите уровень {session["background"]["quantity"] + 1} чтобы сменить фон!', 'warning')
        return redirect('/shop')

    if 'background_image' not in request.files:
        flash('Файл не выбран!', 'danger')
        return redirect('/shop')

    file = request.files['background_image']
    if file.filename == '':
        flash('Файл не выбран!', 'danger')
        return redirect('/shop')

    if file and allowed_file(file.filename):
        if 'user_id' not in session:
            session['user_id'] = str(uuid.uuid4())

        # Удаляем старый фон
        if session['background']['filename']:
            try:
                os.remove(os.path.join(app.config['UPLOAD_FOLDER'], session['background']['filename']))
            except:
                pass

        # Сохраняем новый
        ext = file.filename.rsplit('.', 1)[1].lower()
        filename = f"bg_{session['user_id']}_{session['background']['quantity']}.{ext}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        session['background']['image'] = f"/static/uploads/{filename}"
        session['background']['filename'] = filename
        session['background']['can_change'] = False

        flash('Фон загружен!', 'success')
        save_user_progress(current_user)
    else:
        flash('Неподдерживаемый формат!', 'danger')

    return redirect('/shop')


@app.route('/reset_background')
@login_required
def reset_background():
    init_session()

    if session['background']['filename']:
        try:
            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], session['background']['filename']))
        except:
            pass

    session['background']['image'] = None
    session['background']['filename'] = None
    flash('Фон сброшен!', 'info')
    save_user_progress(current_user)
    return redirect('/shop')


@app.route('/leaderboard')
def leaderboard():
    top_users = User.query.order_by(User.total_clicks.desc()).limit(10).all()
    return render_template('leaderboard.html', top_users=top_users)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect('/')

    form = RegistrationForm()
    if form.validate_on_submit():
        import bcrypt
        hashed = bcrypt.hashpw(form.password.data.encode('utf-8'), bcrypt.gensalt())

        user = User(
            username=form.username.data,
            email=form.email.data,
            password_hash=hashed.decode('utf-8')
        )
        db.session.add(user)
        db.session.commit()

        flash('Регистрация успешна!', 'success')
        return redirect('/login')

    return render_template('register.html', form=form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect('/')

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()

        if user:
            import bcrypt
            if bcrypt.checkpw(form.password.data.encode('utf-8'), user.password_hash.encode('utf-8')):
                login_user(user, remember=form.remember.data)
                load_user_progress(user)
                flash('Добро пожаловать!', 'success')
                return redirect('/')

        flash('Неверный email или пароль', 'danger')

    return render_template('login.html', form=form)


@app.route('/logout')
@login_required
def logout():
    save_user_progress(current_user)
    logout_user()
    session.clear()
    flash('Вы вышли', 'info')
    return redirect('/')


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/reset')
def reset():
    session.clear()
    return redirect('/')


# Создание таблиц БД
with app.app_context():
    db.create_all()

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)