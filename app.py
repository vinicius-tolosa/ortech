from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
import psycopg2
from psycopg2.extras import RealDictCursor
import sqlite3
import os
import re
import io

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'ortech_secure_secret_key_change_in_production')
DB_NAME = 'database.db'
DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()

# Configurações de Upload de Imagens
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
DRIVE_FOLDER_ID = os.environ.get('GOOGLE_DRIVE_FOLDER_ID', '')
SCOPES = ['https://www.googleapis.com/auth/drive.file']

DEFAULT_HERO_TITLE = 'Ortech Quantum'
DEFAULT_HERO_HIGHLIGHT = 'Series'
DEFAULT_HERO_SUBTITLE = (
    'Precisão absoluta em cada segundo. Conheça nossa nova linha de relógios '
    'inteligentes desenvolvida para o seu estilo de vida dinâmico.'
)
DEFAULT_BADGE_1_TITLE = 'QUALIDADE PREMIUM'
DEFAULT_BADGE_1_SUB = 'Materiais selecionados'
DEFAULT_BADGE_2_TITLE = 'BATERIA DE LONGA DURAÇÃO'
DEFAULT_BADGE_2_SUB = 'Até 7 dias de autonomia'
DEFAULT_BADGE_3_TITLE = 'RESISTENTE À ÁGUA'
DEFAULT_BADGE_3_SUB = 'Proteção IP68'
DEFAULT_BADGE_4_TITLE = 'MONITORAMENTO COMPLETO'
DEFAULT_BADGE_4_SUB = 'Saúde e bem-estar'


def use_postgres():
    return bool(DATABASE_URL)


def get_db_connection():
    if use_postgres():
        return psycopg2.connect(DATABASE_URL, sslmode='require')
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def get_cursor(conn, dictionary=False):
    if use_postgres():
        return conn.cursor(cursor_factory=RealDictCursor) if dictionary else conn.cursor()
    return conn.cursor()


def sql_query(query):
    if use_postgres():
        return query.replace('?', '%s')
    return query


def fetch_all_rows(cursor):
    if use_postgres():
        return cursor.fetchall()
    return [dict(row) for row in cursor.fetchall()]


def fetch_one_row(cursor):
    if use_postgres():
        return cursor.fetchone()
    row = cursor.fetchone()
    return dict(row) if row else None


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_drive_service():
    client_id = os.environ.get('GOOGLE_CLIENT_ID')
    client_secret = os.environ.get('GOOGLE_CLIENT_SECRET')
    refresh_token = os.environ.get('GOOGLE_REFRESH_TOKEN')

    if not all([client_id, client_secret, refresh_token]):
        raise RuntimeError(
            'Variáveis OAuth do Google Drive em falta. Configure GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET e GOOGLE_REFRESH_TOKEN.'
        )

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri='https://oauth2.googleapis.com/token',
        client_id=client_id,
        client_secret=client_secret,
        scopes=SCOPES,
    )
    return build('drive', 'v3', credentials=creds)


def upload_to_drive(file_storage):
    service = get_drive_service()
    filename = secure_filename(file_storage.filename)
    mimetype = file_storage.mimetype or 'image/jpeg'

    file_metadata = {
        'name': filename,
        'parents': [DRIVE_FOLDER_ID]
    }

    file_bytes = io.BytesIO(file_storage.read())
    media = MediaIoBaseUpload(file_bytes, mimetype=mimetype, resumable=True)

    uploaded_file = service.files().create(
        body=file_metadata,
        media_body=media,
        fields='id'
    ).execute()

    file_id = uploaded_file.get('id')

    service.permissions().create(
        fileId=file_id,
        body={'type': 'anyone', 'role': 'reader'}
    ).execute()

    return f"https://lh3.googleusercontent.com/d/{file_id}"


def get_hero_banner(conn=None):
    close_after = False
    if conn is None:
        conn = get_db_connection()
        close_after = True

    cursor = get_cursor(conn, dictionary=True)
    cursor.execute(sql_query("SELECT * FROM hero_banner WHERE id = ?"), (1,))
    banner = fetch_one_row(cursor)

    if close_after:
        conn.close()

    if not banner:
        return {
            'id': 1,
            'title': DEFAULT_HERO_TITLE,
            'highlight': DEFAULT_HERO_HIGHLIGHT,
            'subtitle': DEFAULT_HERO_SUBTITLE,
            'image_url': '',
            'badge_1_title': DEFAULT_BADGE_1_TITLE,
            'badge_1_sub': DEFAULT_BADGE_1_SUB,
            'badge_2_title': DEFAULT_BADGE_2_TITLE,
            'badge_2_sub': DEFAULT_BADGE_2_SUB,
            'badge_3_title': DEFAULT_BADGE_3_TITLE,
            'badge_3_sub': DEFAULT_BADGE_3_SUB,
            'badge_4_title': DEFAULT_BADGE_4_TITLE,
            'badge_4_sub': DEFAULT_BADGE_4_SUB,
        }

    return {
        'id': banner.get('id', 1),
        'title': banner.get('title') or DEFAULT_HERO_TITLE,
        'highlight': banner.get('highlight') if banner.get('highlight') is not None else DEFAULT_HERO_HIGHLIGHT,
        'subtitle': banner.get('subtitle') or DEFAULT_HERO_SUBTITLE,
        'image_url': banner.get('image_url') or '',
        'badge_1_title': banner.get('badge_1_title') or DEFAULT_BADGE_1_TITLE,
        'badge_1_sub': banner.get('badge_1_sub') or DEFAULT_BADGE_1_SUB,
        'badge_2_title': banner.get('badge_2_title') or DEFAULT_BADGE_2_TITLE,
        'badge_2_sub': banner.get('badge_2_sub') or DEFAULT_BADGE_2_SUB,
        'badge_3_title': banner.get('badge_3_title') or DEFAULT_BADGE_3_TITLE,
        'badge_3_sub': banner.get('badge_3_sub') or DEFAULT_BADGE_3_SUB,
        'badge_4_title': banner.get('badge_4_title') or DEFAULT_BADGE_4_TITLE,
        'badge_4_sub': banner.get('badge_4_sub') or DEFAULT_BADGE_4_SUB,
    }


def init_db():
    conn = get_db_connection()
    cursor = get_cursor(conn)

    if use_postgres():
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                subtitle TEXT,
                sku TEXT UNIQUE NOT NULL,
                description TEXT,
                price DOUBLE PRECISION NOT NULL,
                discount DOUBLE PRECISION DEFAULT 0,
                warranty TEXT,
                installments_interest_free INTEGER DEFAULT 0,
                installments_with_interest INTEGER DEFAULT 0,
                colors TEXT,
                total_stock INTEGER DEFAULT 0,
                color_stock TEXT,
                image_url TEXT,
                category TEXT,
                subcategory TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        for col_sql in [
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS subtitle TEXT",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS description TEXT",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS warranty TEXT",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS installments_interest_free INTEGER DEFAULT 0",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS installments_with_interest INTEGER DEFAULT 0",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS category TEXT",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS subcategory TEXT",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
        ]:
            cursor.execute(col_sql)

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS hero_banner (
                id INTEGER PRIMARY KEY,
                title TEXT,
                highlight TEXT,
                subtitle TEXT,
                image_url TEXT,
                badge_1_title TEXT,
                badge_1_sub TEXT,
                badge_2_title TEXT,
                badge_2_sub TEXT,
                badge_3_title TEXT,
                badge_3_sub TEXT,
                badge_4_title TEXT,
                badge_4_sub TEXT
            )
        ''')

        for hero_col_sql in [
            "ALTER TABLE hero_banner ADD COLUMN IF NOT EXISTS badge_1_title TEXT",
            "ALTER TABLE hero_banner ADD COLUMN IF NOT EXISTS badge_1_sub TEXT",
            "ALTER TABLE hero_banner ADD COLUMN IF NOT EXISTS badge_2_title TEXT",
            "ALTER TABLE hero_banner ADD COLUMN IF NOT EXISTS badge_2_sub TEXT",
            "ALTER TABLE hero_banner ADD COLUMN IF NOT EXISTS badge_3_title TEXT",
            "ALTER TABLE hero_banner ADD COLUMN IF NOT EXISTS badge_3_sub TEXT",
            "ALTER TABLE hero_banner ADD COLUMN IF NOT EXISTS badge_4_title TEXT",
            "ALTER TABLE hero_banner ADD COLUMN IF NOT EXISTS badge_4_sub TEXT",
        ]:
            cursor.execute(hero_col_sql)

        cursor.execute('''
            INSERT INTO hero_banner (
                id, title, highlight, subtitle, image_url,
                badge_1_title, badge_1_sub, badge_2_title, badge_2_sub,
                badge_3_title, badge_3_sub, badge_4_title, badge_4_sub
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
        ''', (
            1, DEFAULT_HERO_TITLE, DEFAULT_HERO_HIGHLIGHT, DEFAULT_HERO_SUBTITLE, '',
            DEFAULT_BADGE_1_TITLE, DEFAULT_BADGE_1_SUB, DEFAULT_BADGE_2_TITLE, DEFAULT_BADGE_2_SUB,
            DEFAULT_BADGE_3_TITLE, DEFAULT_BADGE_3_SUB, DEFAULT_BADGE_4_TITLE, DEFAULT_BADGE_4_SUB
        ))
    else:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                subtitle TEXT,
                sku TEXT UNIQUE NOT NULL,
                description TEXT,
                price REAL NOT NULL,
                discount REAL DEFAULT 0,
                warranty TEXT,
                installments_interest_free INTEGER DEFAULT 0,
                installments_with_interest INTEGER DEFAULT 0,
                colors TEXT,
                total_stock INTEGER DEFAULT 0,
                color_stock TEXT,
                image_url TEXT,
                category TEXT,
                subcategory TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        for col_sql in [
            "ALTER TABLE products ADD COLUMN subtitle TEXT",
            "ALTER TABLE products ADD COLUMN description TEXT",
            "ALTER TABLE products ADD COLUMN warranty TEXT",
            "ALTER TABLE products ADD COLUMN installments_interest_free INTEGER DEFAULT 0",
            "ALTER TABLE products ADD COLUMN installments_with_interest INTEGER DEFAULT 0",
            "ALTER TABLE products ADD COLUMN category TEXT",
            "ALTER TABLE products ADD COLUMN subcategory TEXT",
            "ALTER TABLE products ADD COLUMN created_at TIMESTAMP DEFAULT ''",
        ]:
            try:
                cursor.execute(col_sql)
            except sqlite3.OperationalError:
                pass

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS hero_banner (
                id INTEGER PRIMARY KEY,
                title TEXT,
                highlight TEXT,
                subtitle TEXT,
                image_url TEXT,
                badge_1_title TEXT,
                badge_1_sub TEXT,
                badge_2_title TEXT,
                badge_2_sub TEXT,
                badge_3_title TEXT,
                badge_3_sub TEXT,
                badge_4_title TEXT,
                badge_4_sub TEXT
            )
        ''')

        for hero_col_sql in [
            "ALTER TABLE hero_banner ADD COLUMN badge_1_title TEXT",
            "ALTER TABLE hero_banner ADD COLUMN badge_1_sub TEXT",
            "ALTER TABLE hero_banner ADD COLUMN badge_2_title TEXT",
            "ALTER TABLE hero_banner ADD COLUMN badge_2_sub TEXT",
            "ALTER TABLE hero_banner ADD COLUMN badge_3_title TEXT",
            "ALTER TABLE hero_banner ADD COLUMN badge_3_sub TEXT",
            "ALTER TABLE hero_banner ADD COLUMN badge_4_title TEXT",
            "ALTER TABLE hero_banner ADD COLUMN badge_4_sub TEXT",
        ]:
            try:
                cursor.execute(hero_col_sql)
            except sqlite3.OperationalError:
                pass

        cursor.execute('''
            INSERT OR IGNORE INTO hero_banner (
                id, title, highlight, subtitle, image_url,
                badge_1_title, badge_1_sub, badge_2_title, badge_2_sub,
                badge_3_title, badge_3_sub, badge_4_title, badge_4_sub
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            1, DEFAULT_HERO_TITLE, DEFAULT_HERO_HIGHLIGHT, DEFAULT_HERO_SUBTITLE, '',
            DEFAULT_BADGE_1_TITLE, DEFAULT_BADGE_1_SUB, DEFAULT_BADGE_2_TITLE, DEFAULT_BADGE_2_SUB,
            DEFAULT_BADGE_3_TITLE, DEFAULT_BADGE_3_SUB, DEFAULT_BADGE_4_TITLE, DEFAULT_BADGE_4_SUB
        ))

    conn.commit()
    conn.close()


# Inicializa a base de dados ao iniciar
init_db()


def is_valid_password(password):
    if len(password) < 8:
        return False
    if not re.search(r'[A-Z]', password):
        return False
    if not re.search(r'[a-z]', password):
        return False
    if not re.search(r'\d', password):
        return False
    if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
        return False
    return True


# Rota Pública (Home)
@app.route('/')
def index():
    conn = get_db_connection()
    cursor = get_cursor(conn, dictionary=True)

    search = request.args.get('search', '')
    if search:
        cursor.execute(
            sql_query("SELECT * FROM products WHERE name LIKE ? OR sku LIKE ?"),
            ('%' + search + '%', '%' + search + '%')
        )
    else:
        cursor.execute("SELECT * FROM products")

    products = fetch_all_rows(cursor)
    hero_banner = get_hero_banner(conn)
    conn.close()
    return render_template('index.html', products=products, hero_banner=hero_banner)


# Rotas Dedicadas para Categorias e Subcategorias
@app.route('/categoria/<category_name>')
def listar_categoria(category_name):
    conn = get_db_connection()
    cursor = get_cursor(conn, dictionary=True)
    cursor.execute(sql_query("SELECT * FROM products WHERE category = ?"), (category_name,))
    products = fetch_all_rows(cursor)
    conn.close()
    return render_template('categoria.html', products=products, category_name=category_name, subcategory_name=None)


@app.route('/categoria/<category_name>/<subcategory_name>')
def listar_subcategoria(category_name, subcategory_name):
    conn = get_db_connection()
    cursor = get_cursor(conn, dictionary=True)
    cursor.execute(
        sql_query("SELECT * FROM products WHERE category = ? AND subcategory = ?"),
        (category_name, subcategory_name)
    )
    products = fetch_all_rows(cursor)
    conn.close()
    return render_template('categoria.html', products=products, category_name=category_name, subcategory_name=subcategory_name)


# Rota de Login do Colaborador
@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = get_db_connection()
        cursor = get_cursor(conn, dictionary=False)
        cursor.execute(sql_query("SELECT * FROM users WHERE username = ?"), (username,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user[2], password):
            session['collaborator'] = user[1]
            return redirect(url_for('admin'))
        else:
            error = 'Usuário ou senha inválidos.'

    return render_template('login.html', error=error)


@app.route('/produto/<int:product_id>')
def detalhe_produto(product_id):
    conn = get_db_connection()
    cursor = get_cursor(conn, dictionary=True)
    cursor.execute(sql_query('SELECT * FROM products WHERE id = ?'), (product_id,))
    product = fetch_one_row(cursor)
    conn.close()

    if not product:
        return "Produto não encontrado", 404

    return render_template('produto.html', product=product)


@app.route('/logout')
def logout():
    session.pop('collaborator', None)
    return redirect(url_for('login'))


@app.route('/admin')
def admin():
    if 'collaborator' not in session:
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = get_cursor(conn, dictionary=True)
    cursor.execute("SELECT * FROM products")
    products = fetch_all_rows(cursor)

    cursor.execute("SELECT id, username FROM users")
    users = fetch_all_rows(cursor)

    hero_banner = get_hero_banner(conn)

    conn.close()
    return render_template('admin_2.html', products=products, users=users, hero_banner=hero_banner)


@app.route('/admin/save_hero', methods=['POST'])
def save_hero():
    if 'collaborator' not in session:
        return redirect(url_for('login'))

    title = request.form.get('hero_title', '').strip() or DEFAULT_HERO_TITLE
    highlight = request.form.get('hero_highlight', '').strip()
    subtitle = request.form.get('hero_subtitle', '').strip() or DEFAULT_HERO_SUBTITLE
    badge_1_title = request.form.get('badge_1_title', '').strip() or DEFAULT_BADGE_1_TITLE
    badge_1_sub = request.form.get('badge_1_sub', '').strip() or DEFAULT_BADGE_1_SUB
    badge_2_title = request.form.get('badge_2_title', '').strip() or DEFAULT_BADGE_2_TITLE
    badge_2_sub = request.form.get('badge_2_sub', '').strip() or DEFAULT_BADGE_2_SUB
    badge_3_title = request.form.get('badge_3_title', '').strip() or DEFAULT_BADGE_3_TITLE
    badge_3_sub = request.form.get('badge_3_sub', '').strip() or DEFAULT_BADGE_3_SUB
    badge_4_title = request.form.get('badge_4_title', '').strip() or DEFAULT_BADGE_4_TITLE
    badge_4_sub = request.form.get('badge_4_sub', '').strip() or DEFAULT_BADGE_4_SUB
    existing_image = request.form.get('existing_hero_image', '').strip()
    reset_default_image = request.form.get('reset_hero_image') == '1'

    image_url = '' if reset_default_image else existing_image
    hero_file = request.files.get('hero_image_file')

    if hero_file and hero_file.filename != '':
        if not allowed_file(hero_file.filename):
            flash('Erro: Formato de imagem do banner inválido. Use PNG, JPG, JPEG ou WEBP.', 'error')
            return redirect(url_for('admin'))
        try:
            image_url = upload_to_drive(hero_file)
        except Exception as e:
            flash(f'Erro ao enviar imagem do banner para o Google Drive: {str(e)}', 'error')
            return redirect(url_for('admin'))

    conn = get_db_connection()
    cursor = get_cursor(conn)

    if use_postgres():
        cursor.execute('''
            INSERT INTO hero_banner (
                id, title, highlight, subtitle, image_url,
                badge_1_title, badge_1_sub, badge_2_title, badge_2_sub,
                badge_3_title, badge_3_sub, badge_4_title, badge_4_sub
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                title = EXCLUDED.title,
                highlight = EXCLUDED.highlight,
                subtitle = EXCLUDED.subtitle,
                image_url = EXCLUDED.image_url,
                badge_1_title = EXCLUDED.badge_1_title,
                badge_1_sub = EXCLUDED.badge_1_sub,
                badge_2_title = EXCLUDED.badge_2_title,
                badge_2_sub = EXCLUDED.badge_2_sub,
                badge_3_title = EXCLUDED.badge_3_title,
                badge_3_sub = EXCLUDED.badge_3_sub,
                badge_4_title = EXCLUDED.badge_4_title,
                badge_4_sub = EXCLUDED.badge_4_sub
        ''', (
            1, title, highlight, subtitle, image_url,
            badge_1_title, badge_1_sub, badge_2_title, badge_2_sub,
            badge_3_title, badge_3_sub, badge_4_title, badge_4_sub
        ))
    else:
        cursor.execute(sql_query("SELECT id FROM hero_banner WHERE id = ?"), (1,))
        existing_row = cursor.fetchone()
        if existing_row:
            cursor.execute(sql_query('''
                UPDATE hero_banner
                SET title = ?, highlight = ?, subtitle = ?, image_url = ?,
                    badge_1_title = ?, badge_1_sub = ?, badge_2_title = ?, badge_2_sub = ?,
                    badge_3_title = ?, badge_3_sub = ?, badge_4_title = ?, badge_4_sub = ?
                WHERE id = ?
            '''), (
                title, highlight, subtitle, image_url,
                badge_1_title, badge_1_sub, badge_2_title, badge_2_sub,
                badge_3_title, badge_3_sub, badge_4_title, badge_4_sub, 1
            ))
        else:
            cursor.execute(sql_query('''
                INSERT INTO hero_banner (
                    id, title, highlight, subtitle, image_url,
                    badge_1_title, badge_1_sub, badge_2_title, badge_2_sub,
                    badge_3_title, badge_3_sub, badge_4_title, badge_4_sub
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            '''), (
                1, title, highlight, subtitle, image_url,
                badge_1_title, badge_1_sub, badge_2_title, badge_2_sub,
                badge_3_title, badge_3_sub, badge_4_title, badge_4_sub
            ))

    conn.commit()
    conn.close()
    flash('Banner principal atualizado com sucesso!', 'success')
    return redirect(url_for('admin'))


@app.route('/save_product', methods=['POST'])
def save_product():
    if 'collaborator' not in session:
        return redirect(url_for('login'))

    product_id = request.form.get('product_id')
    name = request.form.get('name')
    subtitle = request.form.get('subtitle', '').strip()
    sku = request.form.get('sku')
    description = request.form.get('description', '')
    price = float(request.form.get('price', 0) or 0)
    discount = float(request.form.get('discount', 0) or 0)
    warranty = request.form.get('warranty', '').strip()
    installments_interest_free = int(request.form.get('installments_interest_free', 0) or 0)
    installments_with_interest = int(request.form.get('installments_with_interest', 0) or 0)
    colors = request.form.get('colors', '')
    total_stock = int(request.form.get('total_stock', 0) or 0)
    color_stock = request.form.get('color_stock', '')
    category = request.form.get('category')
    subcategory = request.form.get('subcategory')

    uploaded_images = []
    if 'image_file' in request.files:
        files = request.files.getlist('image_file')
        for file in files:
            if file and file.filename != '' and allowed_file(file.filename):
                try:
                    drive_url = upload_to_drive(file)
                    uploaded_images.append(drive_url)
                except Exception as e:
                    flash(f'Erro ao enviar imagem para o Google Drive: {str(e)}', 'error')
                    return redirect(url_for('admin'))

    kept_images = request.form.getlist('kept_existing_images')

    conn = get_db_connection()
    cursor = get_cursor(conn)

    final_images_list = []
    if product_id:
        final_images_list.extend(kept_images)
        final_images_list.extend(uploaded_images)
    else:
        if uploaded_images:
            final_images_list.extend(uploaded_images)

    if final_images_list:
        image_url = ",".join(list(dict.fromkeys([img.strip() for img in final_images_list if img.strip()])))
    else:
        image_url = 'https://images.unsplash.com/photo-1523275335684-37898b6baf30'

    try:
        if product_id:
            cursor.execute(sql_query('''
                UPDATE products SET name=?, subtitle=?, sku=?, description=?, price=?, discount=?, warranty=?, installments_interest_free=?, installments_with_interest=?, colors=?, total_stock=?, color_stock=?, image_url=?, category=?, subcategory=?
                WHERE id=?
            '''), (name, subtitle, sku, description, price, discount, warranty, installments_interest_free, installments_with_interest, colors, total_stock, color_stock, image_url, category, subcategory, product_id))
        else:
            created_expr = "NOW()" if use_postgres() else "datetime('now', 'localtime')"
            cursor.execute(sql_query(f'''
                INSERT INTO products (name, subtitle, sku, description, price, discount, warranty, installments_interest_free, installments_with_interest, colors, total_stock, color_stock, image_url, category, subcategory, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {created_expr})
            '''), (name, subtitle, sku, description, price, discount, warranty, installments_interest_free, installments_with_interest, colors, total_stock, color_stock, image_url, category, subcategory))

        conn.commit()
    except (sqlite3.IntegrityError, psycopg2.IntegrityError):
        conn.rollback()
        flash('Erro: Já existe um produto cadastrado com este SKU.', 'error')
        conn.close()
        return redirect(url_for('admin'))

    conn.close()
    flash('Produto salvo com sucesso!', 'success')
    return redirect(url_for('admin'))


@app.route('/delete_product/<int:id>', methods=['POST'])
def delete_product(id):
    if 'collaborator' not in session:
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = get_cursor(conn)
    cursor.execute(sql_query("DELETE FROM products WHERE id = ?"), (id,))
    conn.commit()
    conn.close()
    flash('Produto excluído com sucesso!', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/add_user', methods=['POST'])
def add_user():
    if 'collaborator' not in session:
        return redirect(url_for('login'))

    username = request.form.get('new_username').strip()
    password = request.form.get('new_password')

    if not is_valid_password(password):
        flash('Erro: A senha deve ter pelo menos 8 caracteres, conter letra maiúscula, minúscula, número e caractere especial.', 'error')
        return redirect(url_for('admin'))

    hashed_password = generate_password_hash(password)

    conn = get_db_connection()
    cursor = get_cursor(conn)
    try:
        cursor.execute(sql_query("INSERT INTO users (username, password) VALUES (?, ?)"), (username, hashed_password))
        conn.commit()
        flash('Colaborador cadastrado com sucesso!', 'success')
    except (sqlite3.IntegrityError, psycopg2.IntegrityError):
        conn.rollback()
        flash('Erro: Nome de usuário já cadastrado no sistema.', 'error')
    finally:
        conn.close()

    return redirect(url_for('admin'))


@app.route('/admin/change_password/<int:id>', methods=['POST'])
def change_password(id):
    if 'collaborator' not in session:
        return redirect(url_for('login'))

    new_password = request.form.get('updated_password', '')
    confirm_password = request.form.get('confirm_updated_password', '')

    if new_password != confirm_password:
        flash('Erro: As senhas digitadas não coincidem.', 'error')
        return redirect(url_for('admin'))

    if not is_valid_password(new_password):
        flash('Erro: A senha deve ter pelo menos 8 caracteres, conter letra maiúscula, minúscula, número e caractere especial.', 'error')
        return redirect(url_for('admin'))

    hashed_password = generate_password_hash(new_password)

    conn = get_db_connection()
    cursor = get_cursor(conn)
    cursor.execute(sql_query("UPDATE users SET password = ? WHERE id = ?"), (hashed_password, id))
    conn.commit()
    conn.close()

    flash('Senha alterada com sucesso!', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/delete_user/<int:id>', methods=['POST'])
def delete_user(id):
    if 'collaborator' not in session:
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = get_cursor(conn)
    cursor.execute(sql_query("DELETE FROM users WHERE id = ?"), (id,))
    conn.commit()
    conn.close()
    flash('Colaborador removido com sucesso!', 'success')
    return redirect(url_for('admin'))


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
