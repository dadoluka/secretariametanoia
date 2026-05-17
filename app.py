from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'metanoia-dev-key-2024')

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Faça login para acessar esta página.'

DB = os.environ.get('DATABASE_URL', 'metanoia.db')


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS usuarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        senha TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS membros (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        contato TEXT,
        nascimento TEXT,
        endereco TEXT,
        observacoes TEXT,
        ativo INTEGER DEFAULT 1,
        data_cadastro TEXT DEFAULT (date('now'))
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS lista_cursos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS membros_cursos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        membro_id INTEGER,
        curso_id INTEGER,
        status TEXT DEFAULT 'Nao',
        FOREIGN KEY(membro_id) REFERENCES membros(id),
        FOREIGN KEY(curso_id) REFERENCES lista_cursos(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS batismo (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        membro_id INTEGER UNIQUE,
        feito INTEGER DEFAULT 0,
        data TEXT,
        FOREIGN KEY(membro_id) REFERENCES membros(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS imersao (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        membro_id INTEGER UNIQUE,
        feito INTEGER DEFAULT 0,
        data TEXT,
        FOREIGN KEY(membro_id) REFERENCES membros(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS liderancas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        tipo TEXT DEFAULT 'Liderança',
        contato TEXT
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS jejum (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        dia TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS escala_kids (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        data TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS escala_lanche (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        data TEXT NOT NULL
    )''')

    cursos_base = ['Descubra', 'Cresça', 'Start', 'Síntese', 'Aconselhamento Cristão']
    for curso in cursos_base:
        existe = c.execute("SELECT id FROM lista_cursos WHERE nome=?", (curso,)).fetchone()
        if not existe:
            c.execute("INSERT INTO lista_cursos (nome) VALUES (?)", (curso,))

    admin = c.execute("SELECT * FROM usuarios WHERE email='admin@metanoia.com'").fetchone()
    if not admin:
        c.execute("INSERT INTO usuarios (nome, email, senha) VALUES (?, ?, ?)",
                  ('Admin', 'admin@metanoia.com', generate_password_hash('admin123')))

    conn.commit()
    conn.close()


class User(UserMixin):
    def __init__(self, id, nome, email):
        self.id = id
        self.nome = nome
        self.email = email


@app.context_processor
def inject_now():
    return {'now': datetime.now()}


@login_manager.user_loader
def load_user(user_id):
    conn = get_db()
    u = conn.execute("SELECT * FROM usuarios WHERE id=?", (user_id,)).fetchone()
    conn.close()
    if u:
        return User(u['id'], u['nome'], u['email'])
    return None


# ─── LOGIN ────────────────────────────────────────────────────────────────────

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        senha = request.form['senha']
        conn = get_db()
        u = conn.execute("SELECT * FROM usuarios WHERE email=?", (email,)).fetchone()
        conn.close()
        if u and check_password_hash(u['senha'], senha):
            login_user(User(u['id'], u['nome'], u['email']))
            return redirect(url_for('index'))
        flash('Email ou senha incorretos!', 'danger')
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))


# ─── DASHBOARD ────────────────────────────────────────────────────────────────

@app.route('/')
@login_required
def index():
    conn = get_db()

    total_membros = conn.execute("SELECT COUNT(*) FROM membros WHERE ativo=1").fetchone()[0]
    total_inativos = conn.execute("SELECT COUNT(*) FROM membros WHERE ativo=0").fetchone()[0]
    total_liderancas = conn.execute("SELECT COUNT(*) FROM liderancas").fetchone()[0]

    total_batizados = conn.execute("SELECT COUNT(*) FROM batismo WHERE feito=1").fetchone()[0]
    total_imersao = conn.execute("SELECT COUNT(*) FROM imersao WHERE feito=1").fetchone()[0]

    mes_atual = datetime.now().strftime('%m')
    ano_atual = datetime.now().strftime('%Y')
    hoje_md = datetime.now().strftime('%m-%d')

    aniversariantes_hoje = conn.execute(
        "SELECT nome FROM membros WHERE strftime('%m-%d', nascimento)=? AND ativo=1", (hoje_md,)
    ).fetchall()

    aniversariantes_mes = conn.execute(
        "SELECT nome, nascimento FROM membros WHERE strftime('%m', nascimento)=? AND strftime('%m-%d', nascimento)!=? AND ativo=1 ORDER BY strftime('%d', nascimento)",
        (mes_atual, hoje_md)
    ).fetchall()

    cursos = conn.execute("SELECT * FROM lista_cursos ORDER BY id").fetchall()
    stats_cursos = []
    for curso in cursos:
        feitos = conn.execute(
            "SELECT COUNT(*) FROM membros_cursos WHERE curso_id=? AND status='Sim'", (curso['id'],)
        ).fetchone()[0]
        stats_cursos.append({'nome': curso['nome'], 'feitos': feitos, 'total': total_membros})

    membros_sem_batismo = conn.execute(
        """SELECT COUNT(*) FROM membros m WHERE ativo=1 AND
           NOT EXISTS (SELECT 1 FROM batismo b WHERE b.membro_id=m.id AND b.feito=1)"""
    ).fetchone()[0]

    membros_sem_imersao = conn.execute(
        """SELECT COUNT(*) FROM membros m WHERE ativo=1 AND
           NOT EXISTS (SELECT 1 FROM imersao i WHERE i.membro_id=m.id AND i.feito=1)"""
    ).fetchone()[0]

    ultimos_membros = conn.execute(
        "SELECT nome, data_cadastro FROM membros WHERE ativo=1 ORDER BY id DESC LIMIT 5"
    ).fetchall()

    conn.close()

    pct_batismo = round((total_batizados / total_membros * 100) if total_membros > 0 else 0)
    pct_imersao = round((total_imersao / total_membros * 100) if total_membros > 0 else 0)

    return render_template('index.html',
        total_membros=total_membros,
        total_inativos=total_inativos,
        total_liderancas=total_liderancas,
        total_batizados=total_batizados,
        total_imersao=total_imersao,
        pct_batismo=pct_batismo,
        pct_imersao=pct_imersao,
        aniversariantes_hoje=aniversariantes_hoje,
        aniversariantes_mes=aniversariantes_mes,
        stats_cursos=stats_cursos,
        membros_sem_batismo=membros_sem_batismo,
        membros_sem_imersao=membros_sem_imersao,
        ultimos_membros=ultimos_membros,
    )


# ─── MEMBROS ──────────────────────────────────────────────────────────────────

@app.route('/membros')
@login_required
def membros():
    busca = request.args.get('busca', '').strip()
    filtro = request.args.get('filtro', 'ativo')
    conn = get_db()
    query = "SELECT * FROM membros WHERE 1=1"
    params = []
    if filtro == 'ativo':
        query += " AND ativo=1"
    elif filtro == 'inativo':
        query += " AND ativo=0"
    if busca:
        query += " AND nome LIKE ?"
        params.append(f'%{busca}%')
    query += " ORDER BY nome"
    lista = conn.execute(query, params).fetchall()
    conn.close()
    return render_template('membros.html', membros=lista, busca=busca, filtro=filtro)


@app.route('/membros/novo', methods=['GET', 'POST'])
@login_required
def novo_membro():
    if request.method == 'POST':
        nome = request.form['nome'].strip()
        contato = request.form.get('contato', '').strip()
        nascimento = request.form.get('nascimento', '')
        endereco = request.form.get('endereco', '').strip()
        observacoes = request.form.get('observacoes', '').strip()
        conn = get_db()
        conn.execute(
            "INSERT INTO membros (nome, contato, nascimento, endereco, observacoes) VALUES (?,?,?,?,?)",
            (nome, contato, nascimento, endereco, observacoes)
        )
        conn.commit()
        conn.close()
        flash('Membro cadastrado com sucesso!', 'success')
        return redirect(url_for('membros'))
    return render_template('form_membro.html', membro=None)


@app.route('/membros/editar/<int:id>', methods=['GET', 'POST'])
@login_required
def editar_membro(id):
    conn = get_db()
    if request.method == 'POST':
        nome = request.form['nome'].strip()
        contato = request.form.get('contato', '').strip()
        nascimento = request.form.get('nascimento', '')
        endereco = request.form.get('endereco', '').strip()
        observacoes = request.form.get('observacoes', '').strip()
        ativo = 1 if request.form.get('ativo') else 0
        conn.execute(
            "UPDATE membros SET nome=?, contato=?, nascimento=?, endereco=?, observacoes=?, ativo=? WHERE id=?",
            (nome, contato, nascimento, endereco, observacoes, ativo, id)
        )
        conn.commit()
        conn.close()
        flash('Membro atualizado!', 'success')
        return redirect(url_for('membros'))
    membro = conn.execute("SELECT * FROM membros WHERE id=?", (id,)).fetchone()
    conn.close()
    return render_template('form_membro.html', membro=membro)


@app.route('/membros/deletar/<int:id>')
@login_required
def deletar_membro(id):
    conn = get_db()
    conn.execute("DELETE FROM membros WHERE id=?", (id,))
    conn.execute("DELETE FROM batismo WHERE membro_id=?", (id,))
    conn.execute("DELETE FROM imersao WHERE membro_id=?", (id,))
    conn.execute("DELETE FROM membros_cursos WHERE membro_id=?", (id,))
    conn.commit()
    conn.close()
    flash('Membro removido!', 'success')
    return redirect(url_for('membros'))


# ─── CURSOS ───────────────────────────────────────────────────────────────────

@app.route('/cursos')
@login_required
def cursos():
    conn = get_db()
    lista_cursos = conn.execute("SELECT * FROM lista_cursos ORDER BY id").fetchall()
    membros = conn.execute("SELECT id, nome FROM membros WHERE ativo=1 ORDER BY nome").fetchall()
    membros_cursos = {}
    for m in membros:
        mc = conn.execute("SELECT * FROM membros_cursos WHERE membro_id=?", (m['id'],)).fetchall()
        membros_cursos[m['id']] = {c['curso_id']: c['status'] for c in mc}
    conn.close()
    return render_template('cursos.html', membros=membros, lista_cursos=lista_cursos, membros_cursos=membros_cursos)


@app.route('/cursos/novo_curso', methods=['POST'])
@login_required
def novo_curso():
    nome = request.form['nome'].strip()
    if nome:
        conn = get_db()
        conn.execute("INSERT INTO lista_cursos (nome) VALUES (?)", (nome,))
        conn.commit()
        conn.close()
        flash('Curso adicionado!', 'success')
    return redirect(url_for('cursos'))


@app.route('/cursos/deletar_curso/<int:id>')
@login_required
def deletar_curso(id):
    conn = get_db()
    conn.execute("DELETE FROM lista_cursos WHERE id=?", (id,))
    conn.execute("DELETE FROM membros_cursos WHERE curso_id=?", (id,))
    conn.commit()
    conn.close()
    flash('Curso removido!', 'success')
    return redirect(url_for('cursos'))


@app.route('/cursos/salvar/<int:membro_id>', methods=['POST'])
@login_required
def salvar_curso(membro_id):
    conn = get_db()
    cursos = conn.execute("SELECT * FROM lista_cursos").fetchall()
    for curso in cursos:
        status = request.form.get(f'curso_{curso["id"]}', 'Nao')
        existe = conn.execute(
            "SELECT id FROM membros_cursos WHERE membro_id=? AND curso_id=?", (membro_id, curso['id'])
        ).fetchone()
        if existe:
            conn.execute(
                "UPDATE membros_cursos SET status=? WHERE membro_id=? AND curso_id=?",
                (status, membro_id, curso['id'])
            )
        else:
            conn.execute(
                "INSERT INTO membros_cursos (membro_id, curso_id, status) VALUES (?,?,?)",
                (membro_id, curso['id'], status)
            )
    conn.commit()
    conn.close()
    flash('Cursos salvos!', 'success')
    return redirect(url_for('cursos'))


# ─── BATISMO ──────────────────────────────────────────────────────────────────

@app.route('/batismo')
@login_required
def batismo():
    conn = get_db()
    lista = conn.execute('''
        SELECT m.id, m.nome, COALESCE(b.feito,0) as feito, b.data
        FROM membros m LEFT JOIN batismo b ON m.id=b.membro_id
        WHERE m.ativo=1 ORDER BY m.nome
    ''').fetchall()
    conn.close()
    return render_template('batismo.html', lista=lista)


@app.route('/batismo/salvar/<int:membro_id>', methods=['POST'])
@login_required
def salvar_batismo(membro_id):
    feito = 1 if request.form.get('feito') else 0
    data = request.form.get('data', '')
    conn = get_db()
    existe = conn.execute("SELECT id FROM batismo WHERE membro_id=?", (membro_id,)).fetchone()
    if existe:
        conn.execute("UPDATE batismo SET feito=?, data=? WHERE membro_id=?", (feito, data, membro_id))
    else:
        conn.execute("INSERT INTO batismo (membro_id, feito, data) VALUES (?,?,?)", (membro_id, feito, data))
    conn.commit()
    conn.close()
    flash('Batismo salvo!', 'success')
    return redirect(url_for('batismo'))


# ─── IMERSÃO ──────────────────────────────────────────────────────────────────

@app.route('/imersao')
@login_required
def imersao():
    conn = get_db()
    lista = conn.execute('''
        SELECT m.id, m.nome, COALESCE(i.feito,0) as feito, i.data
        FROM membros m LEFT JOIN imersao i ON m.id=i.membro_id
        WHERE m.ativo=1 ORDER BY m.nome
    ''').fetchall()
    conn.close()
    return render_template('imersao.html', lista=lista)


@app.route('/imersao/salvar/<int:membro_id>', methods=['POST'])
@login_required
def salvar_imersao(membro_id):
    feito = 1 if request.form.get('feito') else 0
    data = request.form.get('data', '')
    conn = get_db()
    existe = conn.execute("SELECT id FROM imersao WHERE membro_id=?", (membro_id,)).fetchone()
    if existe:
        conn.execute("UPDATE imersao SET feito=?, data=? WHERE membro_id=?", (feito, data, membro_id))
    else:
        conn.execute("INSERT INTO imersao (membro_id, feito, data) VALUES (?,?,?)", (membro_id, feito, data))
    conn.commit()
    conn.close()
    flash('Imersão salva!', 'success')
    return redirect(url_for('imersao'))


# ─── LIDERANÇAS ───────────────────────────────────────────────────────────────

@app.route('/liderancas')
@login_required
def liderancas():
    conn = get_db()
    lista = conn.execute("SELECT * FROM liderancas ORDER BY tipo, nome").fetchall()
    conn.close()
    return render_template('liderancas.html', lista=lista)


@app.route('/liderancas/novo', methods=['POST'])
@login_required
def nova_lideranca():
    conn = get_db()
    conn.execute("INSERT INTO liderancas (nome, tipo, contato) VALUES (?,?,?)",
                 (request.form['nome'], request.form['tipo'], request.form.get('contato', '')))
    conn.commit()
    conn.close()
    flash('Liderança adicionada!', 'success')
    return redirect(url_for('liderancas'))


@app.route('/liderancas/deletar/<int:id>')
@login_required
def deletar_lideranca(id):
    conn = get_db()
    conn.execute("DELETE FROM liderancas WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('liderancas'))


# ─── JEJUM ────────────────────────────────────────────────────────────────────

@app.route('/jejum')
@login_required
def jejum():
    dias = ['Domingo', 'Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado']
    conn = get_db()
    escala = {dia: conn.execute("SELECT * FROM jejum WHERE dia=?", (dia,)).fetchall() for dia in dias}
    conn.close()
    return render_template('jejum.html', escala=escala, dias=dias)


@app.route('/jejum/novo', methods=['POST'])
@login_required
def novo_jejum():
    conn = get_db()
    conn.execute("INSERT INTO jejum (nome, dia) VALUES (?,?)",
                 (request.form['nome'], request.form['dia']))
    conn.commit()
    conn.close()
    return redirect(url_for('jejum'))


@app.route('/jejum/deletar/<int:id>')
@login_required
def deletar_jejum(id):
    conn = get_db()
    conn.execute("DELETE FROM jejum WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('jejum'))


# ─── KIDS ─────────────────────────────────────────────────────────────────────

@app.route('/kids')
@login_required
def kids():
    conn = get_db()
    lista = conn.execute("SELECT * FROM escala_kids ORDER BY data DESC").fetchall()
    conn.close()
    return render_template('kids.html', lista=lista)


@app.route('/kids/novo', methods=['POST'])
@login_required
def novo_kids():
    conn = get_db()
    conn.execute("INSERT INTO escala_kids (nome, data) VALUES (?,?)",
                 (request.form['nome'], request.form['data']))
    conn.commit()
    conn.close()
    return redirect(url_for('kids'))


@app.route('/kids/deletar/<int:id>')
@login_required
def deletar_kids(id):
    conn = get_db()
    conn.execute("DELETE FROM escala_kids WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('kids'))


# ─── LANCHE ───────────────────────────────────────────────────────────────────

@app.route('/lanche')
@login_required
def lanche():
    conn = get_db()
    lista = conn.execute("SELECT * FROM escala_lanche ORDER BY data DESC").fetchall()
    conn.close()
    return render_template('lanche.html', lista=lista)


@app.route('/lanche/novo', methods=['POST'])
@login_required
def novo_lanche():
    conn = get_db()
    conn.execute("INSERT INTO escala_lanche (nome, data) VALUES (?,?)",
                 (request.form['nome'], request.form['data']))
    conn.commit()
    conn.close()
    return redirect(url_for('lanche'))


@app.route('/lanche/deletar/<int:id>')
@login_required
def deletar_lanche(id):
    conn = get_db()
    conn.execute("DELETE FROM escala_lanche WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('lanche'))


# ─── USUÁRIOS ─────────────────────────────────────────────────────────────────

@app.route('/usuarios')
@login_required
def usuarios():
    conn = get_db()
    lista = conn.execute("SELECT id, nome, email FROM usuarios ORDER BY nome").fetchall()
    conn.close()
    return render_template('usuarios.html', lista=lista)


@app.route('/usuarios/novo', methods=['POST'])
@login_required
def novo_usuario():
    nome = request.form['nome'].strip()
    email = request.form['email'].strip()
    senha = request.form['senha']
    conn = get_db()
    existe = conn.execute("SELECT id FROM usuarios WHERE email=?", (email,)).fetchone()
    if existe:
        flash('Email já cadastrado!', 'danger')
    else:
        conn.execute("INSERT INTO usuarios (nome, email, senha) VALUES (?,?,?)",
                     (nome, email, generate_password_hash(senha)))
        conn.commit()
        flash('Usuário criado com sucesso!', 'success')
    conn.close()
    return redirect(url_for('usuarios'))


@app.route('/usuarios/deletar/<int:id>')
@login_required
def deletar_usuario(id):
    if id == current_user.id:
        flash('Você não pode deletar seu próprio usuário!', 'danger')
        return redirect(url_for('usuarios'))
    conn = get_db()
    conn.execute("DELETE FROM usuarios WHERE id=?", (id,))
    conn.commit()
    conn.close()
    flash('Usuário removido!', 'success')
    return redirect(url_for('usuarios'))


@app.route('/usuarios/trocar-senha', methods=['POST'])
@login_required
def trocar_senha():
    senha_atual = request.form['senha_atual']
    nova_senha = request.form['nova_senha']
    conn = get_db()
    u = conn.execute("SELECT * FROM usuarios WHERE id=?", (current_user.id,)).fetchone()
    if not check_password_hash(u['senha'], senha_atual):
        flash('Senha atual incorreta!', 'danger')
    else:
        conn.execute("UPDATE usuarios SET senha=? WHERE id=?",
                     (generate_password_hash(nova_senha), current_user.id))
        conn.commit()
        flash('Senha alterada com sucesso!', 'success')
    conn.close()
    return redirect(url_for('usuarios'))


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
