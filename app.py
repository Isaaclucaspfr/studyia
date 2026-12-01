import os
import re
import json
import threading
from functools import wraps
from datetime import datetime
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, abort
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

import database
from file_processor import allowed_file, extract_text_from_file
import ai_service

# Carrega variáveis de ambiente
load_dotenv()

app = Flask(__name__)

if not os.environ.get("GEMINI_API_KEY"):
    app.logger.warning("GEMINI_API_KEY não definida: o StudyIA vai rodar em modo demonstração")

app.secret_key = os.environ.get("SECRET_KEY", "studyia_secret_una_2026")

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024  # 10 MB
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0  # Evita cache de CSS/JS no navegador durante desenvolvimento

# Inicializa o banco de dados
database.init_db()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Por favor, faça login para acessar esta página.", "warning")
            return redirect(url_for('login'))

        # Sessão órfã: o cookie aponta para um usuário que não existe neste banco
        # (banco recriado, outro DATABASE_PATH, usuário removido). Sem esta checagem,
        # as páginas abrem e o primeiro INSERT falha com FOREIGN KEY (erro 500).
        conn = database.get_db_connection()
        user_exists = conn.execute(
            "SELECT 1 FROM users WHERE id = ?", (session['user_id'],)
        ).fetchone()
        conn.close()
        if not user_exists:
            session.clear()
            flash("Sua sessão expirou. Entre novamente.", "info")
            return redirect(url_for('login'))

        return f(*args, **kwargs)
    return decorated_function

def get_current_user_api_key():
    # A chave do Gemini vem só do ambiente (.env). A coluna users.gemini_api_key
    # não é mais lida e sai num PR futuro de banco (docs/features/01, opção C).
    return os.environ.get("GEMINI_API_KEY", "")

@app.context_processor
def inject_ai_mode():
    # Modo demonstração efetivo, disponível em todos os templates
    return {"ai_demo_mode": not os.environ.get("GEMINI_API_KEY")}

# ----------------------------------------------------
# ROTAS DE AUTENTICAÇÃO (F01 / RNF04 / RNF05)
# ----------------------------------------------------

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    # Visitante sem sessão: landing page (docs/features/04-landing-page.md, §5.1)
    return render_template('landing.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        username = request.form.get('username', '').strip().lower()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if not name or not username or not email or not password:
            flash("Todos os campos obrigatórios devem ser preenchidos.", "danger")
            return render_template('register.html')

        if password != confirm_password:
            flash("As senhas informadas não coincidem.", "danger")
            return render_template('register.html')

        if len(password) < 6:
            flash("A senha deve conter no mínimo 6 caracteres.", "warning")
            return render_template('register.html')

        conn = database.get_db_connection()
        existing_user = conn.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?", (username, email)
        ).fetchone()

        if existing_user:
            conn.close()
            flash("Nome de usuário ou e-mail já cadastrado no sistema.", "danger")
            return render_template('register.html')

        pw_hash = generate_password_hash(password)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO users (name, username, email, password_hash) VALUES (?, ?, ?, ?)",
            (name, username, email, pw_hash)
        )
        conn.commit()
        user_id = cursor.lastrowid
        conn.close()

        session['user_id'] = user_id
        session['username'] = username
        session['name'] = name
        flash(f"Conta criada com sucesso! Bem-vindo(a) ao StudyIA, {name}.", "success")
        return redirect(url_for('dashboard'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        login_input = request.form.get('login_input', '').strip().lower()
        password = request.form.get('password', '')

        conn = database.get_db_connection()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?", (login_input, login_input)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['name'] = user['name']
            flash(f"Login realizado com sucesso! Olá, {user['name']}.", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Credenciais inválidas. Verifique seu usuário/e-mail e senha.", "danger")

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("Sua sessão foi encerrada com segurança.", "info")
    return redirect(url_for('login'))

# ----------------------------------------------------
# DASHBOARD E HISTÓRICO (F02, F04, F05)
# ----------------------------------------------------

@app.route('/dashboard')
@login_required
def dashboard():
    user_id = session['user_id']
    conn = database.get_db_connection()

    # Histórico de pesquisas e arquivos do usuário
    topics = conn.execute("""
        SELECT t.*,
               (SELECT COUNT(*) FROM study_plans p WHERE p.topic_id = t.id) as plans_count,
               (SELECT COUNT(*) FROM mini_seminars s WHERE s.topic_id = t.id) as seminars_count
        FROM study_topics t
        WHERE t.user_id = ?
        ORDER BY t.updated_at DESC, t.id DESC
    """, (user_id,)).fetchall()

    # Estatísticas do aluno
    total_topics = len(topics)
    total_plans = conn.execute("SELECT COUNT(*) FROM study_plans WHERE user_id = ?", (user_id,)).fetchone()[0]
    seminar_stats = conn.execute("""
        SELECT COUNT(*) as total_seminars, AVG(score) as avg_score
        FROM mini_seminars
        WHERE user_id = ? AND is_completed = 1
    """, (user_id,)).fetchone()

    total_seminars = seminar_stats['total_seminars'] or 0
    avg_score = round(seminar_stats['avg_score'], 1) if seminar_stats['avg_score'] is not None else None

    conn.close()

    return render_template(
        'dashboard.html',
        topics=topics,
        total_topics=total_topics,
        total_plans=total_plans,
        total_seminars=total_seminars,
        avg_score=avg_score
    )

# ----------------------------------------------------
# CRIAÇÃO DE TÓPICOS: ASSUNTO OU ARQUIVO (F02 / F05)
# ----------------------------------------------------

@app.route('/topic/new-subject', methods=['POST'])
@login_required
def new_subject():
    title = request.form.get('title', '').strip()
    initial_question = request.form.get('initial_question', '').strip()

    if not title:
        flash("Por favor, informe o assunto que deseja pesquisar.", "warning")
        return redirect(url_for('dashboard'))

    user_id = session['user_id']
    api_key = get_current_user_api_key()

    # 1. Cria o tópico no banco e fecha a conexão imediatamente
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO study_topics (user_id, title, topic_type)
        VALUES (?, ?, 'subject')
    """, (user_id, title))
    topic_id = cursor.lastrowid

    if initial_question:
        cursor.execute("""
            INSERT INTO chat_messages (topic_id, sender, content)
            VALUES (?, 'user', ?)
        """, (topic_id, initial_question))

    conn.commit()
    conn.close()

    # 2. Chama a IA para gerar a aula conceitual com o banco livre
    overview_text, is_simulated = ai_service.generate_topic_overview(
        topic_title=title,
        initial_question=initial_question,
        api_key=api_key
    )

    # 3. Abre rapidamente a conexão para persistir a resposta da IA
    conn = database.get_db_connection()
    conn.execute("""
        INSERT INTO chat_messages (topic_id, sender, content)
        VALUES (?, 'assistant', ?)
    """, (topic_id, overview_text))
    conn.commit()
    conn.close()

    flash(f"Estudo sobre '{title}' iniciado com fundamentação conceitual completa!", "success")
    return redirect(url_for('view_topic', topic_id=topic_id))

@app.route('/topic/<int:topic_id>/export')
@login_required
def export_topic(topic_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    topic = conn.execute("SELECT * FROM study_topics WHERE id = ? AND user_id = ?", (topic_id, user_id)).fetchone()
    if not topic:
        conn.close()
        flash("Tópico não encontrado.", "danger")
        return redirect(url_for('dashboard'))

    messages = conn.execute("SELECT * FROM chat_messages WHERE topic_id = ? ORDER BY id ASC", (topic_id,)).fetchall()
    conn.close()

    lines = [
        f"# Caderno de Estudos: {topic['title']}",
        f"**Tipo:** {'Estudo de Arquivo (' + topic['file_name'] + ')' if topic['topic_type'] == 'file' else 'Pesquisa Geral'}",
        f"**Exportado do StudyIA em:** {datetime.now().strftime('%d/%m/%Y %H:%M')}",
        "---",
        ""
    ]
    for m in messages:
        label = "👤 **Pergunta do Estudante**" if m['sender'] == 'user' else "🤖 **Resposta do StudyIA**"
        lines.append(f"### {label} *({m['created_at'][:16]})*")
        lines.append(m['content'])
        lines.append("\n---\n")

    md_content = "\n".join(lines)
    return (
        md_content,
        200,
        {
            "Content-Type": "text/markdown; charset=utf-8",
            "Content-Disposition": f"attachment; filename=estudo_{topic_id}_{secure_filename(topic['title'])}.md"
        }
    )

@app.route('/topic/upload-file', methods=['POST'])
@login_required
def upload_file():
    if 'document' not in request.files:
        flash("Nenhum arquivo foi selecionado para envio.", "danger")
        return redirect(url_for('dashboard'))

    file = request.files['document']
    if file.filename == '':
        flash("Selecione um arquivo PDF, TXT ou MD.", "warning")
        return redirect(url_for('dashboard'))

    if not allowed_file(file.filename):
        flash("Formato não suportado. Por favor, envie arquivos em PDF, TXT ou MD.", "danger")
        return redirect(url_for('dashboard'))

    user_id = session['user_id']
    orig_filename = secure_filename(file.filename)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_filename = f"user{user_id}_{timestamp}_{orig_filename}"
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
    file.save(file_path)

    # Extrai o texto do documento
    extracted_text, error = extract_text_from_file(file_path)
    if error:
        if os.path.exists(file_path):
            os.remove(file_path)
        flash(f"Falha no processamento: {error}", "danger")
        return redirect(url_for('dashboard'))

    # Título baseado no nome do arquivo ou campo opcional
    topic_title = request.form.get('custom_title', '').strip() or orig_filename

    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO study_topics (user_id, title, topic_type, file_name, file_path, extracted_text)
        VALUES (?, ?, 'file', ?, ?, ?)
    """, (user_id, topic_title, orig_filename, file_path, extracted_text))
    topic_id = cursor.lastrowid

    # Boas-vindas do assistente em modo exclusivo
    welcome_text = (
        f"Arquivo **{orig_filename}** carregado e processado com sucesso! (Modo: **Estudo Exclusivo de Arquivo**).\n\n"
        "🔒 **Garantia de Fidelidade:** Minhas respostas, planos e perguntas de seminário serão gerados "
        "**estritamente a partir do conteúdo deste documento**. Se você perguntar algo que não conste no texto, "
        "eu avisarei expressamente."
    )
    cursor.execute("""
        INSERT INTO chat_messages (topic_id, sender, content)
        VALUES (?, 'assistant', ?)
    """, (topic_id, welcome_text))

    conn.commit()
    conn.close()

    flash(f"Arquivo '{orig_filename}' processado com sucesso!", "success")
    return redirect(url_for('view_topic', topic_id=topic_id))

@app.route('/topic/<int:topic_id>/delete', methods=['POST'])
@login_required
def delete_topic(topic_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    topic = conn.execute("SELECT * FROM study_topics WHERE id = ? AND user_id = ?", (topic_id, user_id)).fetchone()

    if not topic:
        conn.close()
        flash("Tópico de estudo não encontrado.", "danger")
        return redirect(url_for('dashboard'))

    # Se for arquivo, remove do disco
    if topic['file_path'] and os.path.exists(topic['file_path']):
        try:
            os.remove(topic['file_path'])
        except Exception:
            pass

    conn.execute("DELETE FROM study_topics WHERE id = ?", (topic_id,))
    conn.commit()
    conn.close()

    flash(f"'{topic['title']}' foi excluído com sucesso.", "info")
    return redirect(url_for('dashboard'))

# ----------------------------------------------------
# VISUALIZAÇÃO DO TÓPICO E CHAT (F03, F06, F12)
# ----------------------------------------------------

@app.route('/topic/<int:topic_id>')
@login_required
def view_topic(topic_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    topic = conn.execute(
        "SELECT * FROM study_topics WHERE id = ? AND user_id = ?", (topic_id, user_id)
    ).fetchone()

    if not topic:
        conn.close()
        flash("Tópico não encontrado ou você não tem permissão para acessá-lo.", "danger")
        return redirect(url_for('dashboard'))

    messages = conn.execute(
        "SELECT * FROM chat_messages WHERE topic_id = ? ORDER BY id ASC", (topic_id,)
    ).fetchall()

    plans = conn.execute(
        "SELECT * FROM study_plans WHERE topic_id = ? ORDER BY id DESC", (topic_id,)
    ).fetchall()

    seminars = conn.execute(
        "SELECT * FROM mini_seminars WHERE topic_id = ? ORDER BY id DESC", (topic_id,)
    ).fetchall()

    conn.close()

    return render_template(
        'study_topic.html',
        topic=topic,
        messages=messages,
        plans=plans,
        seminars=seminars
    )

@app.route('/topic/<int:topic_id>/message', methods=['POST'])
@login_required
def send_message(topic_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    topic = conn.execute(
        "SELECT * FROM study_topics WHERE id = ? AND user_id = ?", (topic_id, user_id)
    ).fetchone()

    if not topic:
        conn.close()
        return jsonify({"error": "Tópico não encontrado"}), 404

    data = request.get_json() or {}
    user_message = data.get('message', '').strip()

    if not user_message:
        conn.close()
        return jsonify({"error": "Mensagem vazia"}), 400

    # Salva pergunta do usuário e commita imediatamente
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO chat_messages (topic_id, sender, content)
        VALUES (?, 'user', ?)
    """, (topic_id, user_message))
    conn.commit()

    # Busca histórico recente
    history_rows = conn.execute(
        "SELECT sender, content FROM chat_messages WHERE topic_id = ? ORDER BY id ASC", (topic_id,)
    ).fetchall()
    history = [{"sender": r['sender'], "content": r['content']} for r in history_rows]
    topic_title = topic['title']
    topic_type = topic['topic_type']
    extracted_text = topic['extracted_text']
    conn.close()

    # Chama IA com banco desconectado
    api_key = get_current_user_api_key()
    ai_reply, is_simulated = ai_service.ask_assistant(
        topic_title=topic_title,
        topic_type=topic_type,
        file_text=extracted_text,
        history=history,
        user_message=user_message,
        api_key=api_key
    )

    # Abre para salvar resposta e atualizar timestamp
    conn = database.get_db_connection()
    conn.execute("""
        INSERT INTO chat_messages (topic_id, sender, content)
        VALUES (?, 'assistant', ?)
    """, (topic_id, ai_reply))
    conn.execute("UPDATE study_topics SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (topic_id,))
    conn.commit()
    conn.close()

    return jsonify({
        "reply": ai_reply,
        "is_simulated": is_simulated
    })

# ----------------------------------------------------
# PLANOS DE ESTUDO (F07, F08, F09, F13, F14)
# ----------------------------------------------------

@app.route('/topic/<int:topic_id>/plan/create', methods=['GET', 'POST'])
@login_required
def create_plan(topic_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    topic = conn.execute(
        "SELECT * FROM study_topics WHERE id = ? AND user_id = ?", (topic_id, user_id)
    ).fetchone()

    if not topic:
        conn.close()
        flash("Tópico de estudo não encontrado.", "danger")
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        goal = request.form.get('goal', 'Compreensão geral e fixação').strip()
        level = request.form.get('level', 'Iniciante')
        daily_minutes = int(request.form.get('daily_minutes', 30))
        days_per_week = int(request.form.get('days_per_week', 5))
        deadline = request.form.get('deadline', '').strip()

        topic_title = topic['title']
        topic_type = topic['topic_type']
        extracted_text = topic['extracted_text']
        conn.close()

        api_key = get_current_user_api_key()
        plan_data, is_simulated = ai_service.generate_study_plan(
            topic_title=topic_title,
            topic_type=topic_type,
            file_text=extracted_text,
            goal=goal,
            level=level,
            daily_minutes=daily_minutes,
            days_per_week=days_per_week,
            deadline=deadline,
            api_key=api_key
        )

        conn = database.get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO study_plans (
                topic_id, user_id, goal, level, daily_minutes,
                days_per_week, deadline, plan_json, progress_percent
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0.0)
        """, (
            topic_id, user_id, goal, level, daily_minutes,
            days_per_week, deadline, json.dumps(plan_data, ensure_ascii=False)
        ))
        plan_id = cursor.lastrowid
        conn.commit()
        conn.close()

        flash("Plano de estudo personalizado gerado com sucesso!", "success")
        return redirect(url_for('view_plan', plan_id=plan_id))

    conn.close()
    return render_template('plan_create.html', topic=topic)

# ----------------------------------------------------
# CONTEÚDO DE CADA TAREFA DO PLANO (docs/features/03)
# ----------------------------------------------------
# Regras (validadas no servidor):
# - a tarefa é identificada pela task_key "d{day_number}_t{indice}", a MESMA
#   fórmula do plan_view.html, e precisa existir no plan_json do plano;
# - sequência: só a primeira tarefa não concluída fica liberada; as seguintes
#   ficam bloqueadas (gerar, abrir e concluir recusados);
# - um conteúdo por tarefa: a reserva é um INSERT OR IGNORE contra o
#   UNIQUE(plan_id, task_key); reserva "velha" (worker morreu) é retomada;
# - concluir só com conteúdo pronto; read_at nunca volta a NULL;
# - o progresso conta as tarefas com read_at e é gravado em
#   completed_tasks_json + progress_percent (lidos pelas outras telas).

TASK_KEY_RE = re.compile(r'^d\d+_t\d+$')
STALE_GENERATION_SECONDS = 150  # maior que o --timeout 120 do gunicorn (Procfile)


def plan_task_list(plan_data):
    """Tarefas do plano na ordem do template: dia 1 tarefa 1, dia 1 tarefa 2, dia 2…
    Chave repetida (dois dias com o mesmo day_number) fica só na 1ª ocorrência."""
    tasks, seen = [], set()
    for day in (plan_data or {}).get('days', []) or []:
        day_tasks = day.get('tasks', []) or []
        for index, text in enumerate(day_tasks):
            key = f"d{day.get('day_number')}_t{index}"
            if key in seen:
                continue
            seen.add(key)
            tasks.append({
                'key': key,
                'day_number': day.get('day_number'),
                'day_topic': day.get('topic', ''),
                'day_minutes': day.get('estimated_minutes'),
                'tasks_in_day': len(day_tasks),
                'index': index,
                'text': str(text),
            })
    for position, task in enumerate(tasks, start=1):
        task['position'] = position
    return tasks


def load_plan_with_topic(conn, plan_id, user_id):
    return conn.execute("""
        SELECT p.*, t.title AS topic_title, t.topic_type, t.extracted_text
        FROM study_plans p
        JOIN study_topics t ON t.id = p.topic_id
        WHERE p.id = ? AND p.user_id = ?
    """, (plan_id, user_id)).fetchone()


def load_task_rows(conn, plan_id, user_id):
    rows = conn.execute(
        "SELECT * FROM plan_task_contents WHERE plan_id = ? AND user_id = ?", (plan_id, user_id)
    ).fetchall()
    return {r['task_key']: r for r in rows}


def task_states(tasks, rows):
    """'done' (leitura concluída), 'available' (a primeira não concluída) ou 'locked'."""
    states, found_available = {}, False
    for task in tasks:
        row = rows.get(task['key'])
        if row is not None and row['read_at']:
            states[task['key']] = 'done'
        elif not found_available:
            states[task['key']] = 'available'
            found_available = True
        else:
            states[task['key']] = 'locked'
    return states


def sync_plan_progress(conn, plan_id, tasks, rows):
    """Mantém completed_tasks_json e progress_percent iguais ao read_at."""
    done = [t['key'] for t in tasks if rows.get(t['key']) is not None and rows[t['key']]['read_at']]
    progress = round(len(done) / len(tasks) * 100, 1) if tasks else 0.0
    conn.execute("""
        UPDATE study_plans
        SET completed_tasks_json = ?, progress_percent = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    """, (json.dumps(done), progress, plan_id))
    return progress


def claim_task_generation(conn, plan_id, user_id, task):
    """Reserva a geração. True = esta requisição gera; False = outra já reservou.
    Atômico no SQLite: só um INSERT passa pelo UNIQUE, e só um UPDATE retoma
    uma reserva velha."""
    cur = conn.execute("""
        INSERT OR IGNORE INTO plan_task_contents (plan_id, user_id, task_key, task_text, status)
        VALUES (?, ?, ?, ?, 'generating')
    """, (plan_id, user_id, task['key'], task['text']))
    if cur.rowcount == 1:
        conn.commit()
        return True
    cur = conn.execute(f"""
        UPDATE plan_task_contents
        SET generation_started_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
        WHERE plan_id = ? AND user_id = ? AND task_key = ? AND status = 'generating'
          AND generation_started_at < datetime('now', '-{STALE_GENERATION_SECONDS} seconds')
    """, (plan_id, user_id, task['key']))
    conn.commit()
    return cur.rowcount == 1


def task_generation_args(plan, task, tasks, rows):
    """Tudo o que a IA precisa, lido ANTES de fechar a conexão (e antes da thread)."""
    previous = []
    for t in tasks:
        if t['key'] == task['key']:
            break
        row = rows.get(t['key'])
        if row is not None and row['read_at'] and row['status'] == 'ready' and row['content']:
            previous.append({
                'task': t['text'],
                'summary': ai_service.extract_task_section(row['content'], 'Resumo em pontos'),
            })
    return {
        'topic_title': plan['topic_title'],
        'topic_type': plan['topic_type'],
        'file_text': plan['extracted_text'],
        'goal': plan['goal'],
        'level': plan['level'],
        'day_topic': task['day_topic'],
        'task_text': task['text'],
        'task_minutes': ai_service.estimate_task_minutes(
            task['text'], task['day_minutes'], plan['daily_minutes'], task['tasks_in_day']
        ),
        'daily_minutes': plan['daily_minutes'],
        'previous': previous,
        'api_key': get_current_user_api_key(),
    }


def generate_and_store_task_content(plan_id, user_id, task_key, gen_args):
    """Chama a IA com o banco livre e grava o resultado na reserva.
    Devolve is_simulated (True/False) ou None em erro inesperado ('failed')."""
    try:
        content, is_simulated = ai_service.generate_task_content(**gen_args)
        conn = database.get_db_connection()
        conn.execute("""
            UPDATE plan_task_contents
            SET content = ?, is_simulated = ?, status = 'ready', updated_at = CURRENT_TIMESTAMP
            WHERE plan_id = ? AND user_id = ? AND task_key = ? AND status = 'generating'
        """, (content, 1 if is_simulated else 0, plan_id, user_id, task_key))
        conn.commit()
        conn.close()
        return bool(is_simulated)
    except Exception:
        app.logger.exception("Falha ao gerar o conteúdo da tarefa %s do plano %s", task_key, plan_id)
        try:
            conn = database.get_db_connection()
            conn.execute("""
                UPDATE plan_task_contents
                SET status = 'failed', updated_at = CURRENT_TIMESTAMP
                WHERE plan_id = ? AND user_id = ? AND task_key = ? AND status = 'generating'
            """, (plan_id, user_id, task_key))
            conn.commit()
            conn.close()
        except Exception:
            app.logger.exception("Falha ao marcar a tarefa %s do plano %s como 'failed'", task_key, plan_id)
        return None


def start_background(target, *args):
    """Roda target(*args) numa thread em segundo plano (pré-geração, decisão 15).
    Os testes trocam esta função por uma chamada direta (determinística)."""
    threading.Thread(target=target, args=args, daemon=True).start()


def pregenerate_task_content(plan_id, user_id, task_key, gen_args):
    """Pré-geração em segundo plano: erros só vão para o log."""
    try:
        generate_and_store_task_content(plan_id, user_id, task_key, gen_args)
    except Exception:
        app.logger.exception("Falha na pré-geração da tarefa %s do plano %s", task_key, plan_id)


def resolve_plan_task(conn, plan_id, task_key, user_id):
    """Plano do usuário + tarefa válida, ou abort(404) (isolamento por usuário)."""
    if not TASK_KEY_RE.match(task_key or ''):
        conn.close()
        abort(404)
    plan = load_plan_with_topic(conn, plan_id, user_id)
    if not plan:
        conn.close()
        abort(404)
    tasks = plan_task_list(json.loads(plan['plan_json']))
    task = next((t for t in tasks if t['key'] == task_key), None)
    if not task:
        conn.close()
        abort(404)
    return plan, tasks, task


@app.route('/plan/<int:plan_id>')
@login_required
def view_plan(plan_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    plan = conn.execute("""
        SELECT p.*, t.title as topic_title, t.topic_type
        FROM study_plans p
        JOIN study_topics t ON t.id = p.topic_id
        WHERE p.id = ? AND p.user_id = ?
    """, (plan_id, user_id)).fetchone()

    if not plan:
        conn.close()
        flash("Plano de estudo não encontrado.", "danger")
        return redirect(url_for('dashboard'))

    plan_data = json.loads(plan['plan_json'])
    tasks = plan_task_list(plan_data)
    rows = load_task_rows(conn, plan_id, user_id)
    conn.close()

    states = task_states(tasks, rows)
    # Estado de cada tarefa para o template: 'done' | 'available' | 'locked' e se
    # já existe conteúdo (aberto na hora) ou não (o 1º clique gera).
    task_view = {
        key: {'state': state, 'has_content': key in rows}
        for key, state in states.items()
    }
    completed_tasks = [key for key, state in states.items() if state == 'done']

    return render_template(
        'plan_view.html',
        plan=plan,
        plan_data=plan_data,
        completed_tasks=completed_tasks,
        task_view=task_view
    )


@app.route('/plan/<int:plan_id>/task/<task_key>')
@login_required
def view_task_content(plan_id, task_key):
    user_id = session['user_id']
    conn = database.get_db_connection()
    plan, tasks, task = resolve_plan_task(conn, plan_id, task_key, user_id)
    rows = load_task_rows(conn, plan_id, user_id)
    states = task_states(tasks, rows)

    if states[task_key] == 'locked':
        conn.close()
        flash("Esta tarefa está bloqueada. Conclua a leitura da tarefa anterior para liberar.", "warning")
        return redirect(url_for('view_plan', plan_id=plan_id))

    row = rows.get(task_key)
    if row is None or row['status'] == 'generating':
        if claim_task_generation(conn, plan_id, user_id, task):
            gen_args = task_generation_args(plan, task, tasks, rows)
            conn.close()
            generate_and_store_task_content(plan_id, user_id, task_key, gen_args)
            conn = database.get_db_connection()
        row = conn.execute(
            "SELECT * FROM plan_task_contents WHERE plan_id = ? AND user_id = ? AND task_key = ?",
            (plan_id, user_id, task_key)
        ).fetchone()
        rows[task_key] = row
    conn.close()

    states = task_states(tasks, rows)
    position = task['position']
    next_task = tasks[position] if position < len(tasks) else None
    next_view = None
    if next_task:
        next_view = {
            'key': next_task['key'],
            'state': states[next_task['key']],
            'has_content': next_task['key'] in rows,
        }

    content = row['content'] if row is not None and row['status'] == 'ready' else None
    html = render_template(
        'task_content.html',
        plan=plan,
        task=task,
        total_tasks=len(tasks),
        row=row,
        content=content,
        state=states[task_key],
        task_minutes=ai_service.estimate_task_minutes(
            task['text'], task['day_minutes'], plan['daily_minutes'], task['tasks_in_day']
        ),
        reading_minutes=ai_service.reading_minutes(content) if content else None,
        next_task=next_task,
        next_view=next_view,
    )
    if row is not None and row['status'] == 'generating':
        # Outra requisição está gerando (duas abas): a página se recarrega sozinha
        return html, 200, {"Refresh": "3"}
    return html


@app.route('/plan/<int:plan_id>/task/<task_key>/complete', methods=['POST'])
@login_required
def complete_task_content(plan_id, task_key):
    user_id = session['user_id']
    conn = database.get_db_connection()
    plan, tasks, task = resolve_plan_task(conn, plan_id, task_key, user_id)
    rows = load_task_rows(conn, plan_id, user_id)
    states = task_states(tasks, rows)

    if states[task_key] == 'locked':
        conn.close()
        flash("Esta tarefa está bloqueada. Conclua a leitura da tarefa anterior para liberar.", "warning")
        return redirect(url_for('view_plan', plan_id=plan_id))

    row = rows.get(task_key)
    if row is None or row['status'] != 'ready':
        conn.close()
        flash("O conteúdo desta tarefa ainda não está pronto.", "warning")
        return redirect(url_for('view_task_content', plan_id=plan_id, task_key=task_key))

    # Idempotente: só grava na 1ª conclusão; nunca volta a NULL
    conn.execute("""
        UPDATE plan_task_contents
        SET read_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
        WHERE plan_id = ? AND user_id = ? AND task_key = ? AND status = 'ready' AND read_at IS NULL
    """, (plan_id, user_id, task_key))
    rows = load_task_rows(conn, plan_id, user_id)
    sync_plan_progress(conn, plan_id, tasks, rows)
    conn.commit()

    # Pré-geração da próxima tarefa (decisão 15): reserva AGORA (quem clicar em
    # "Próxima tarefa" antes do fim vê "em geração", sem gerar de novo) e gera
    # numa thread, com a própria conexão.
    position = task['position']
    next_task = tasks[position] if position < len(tasks) else None
    if next_task and next_task['key'] not in rows:
        if claim_task_generation(conn, plan_id, user_id, next_task):
            gen_args = task_generation_args(plan, next_task, tasks, rows)
            start_background(pregenerate_task_content, plan_id, user_id, next_task['key'], gen_args)
    conn.close()

    return redirect(url_for('view_task_content', plan_id=plan_id, task_key=task_key) + '#leitura-concluida')


@app.route('/plan/<int:plan_id>/task/<task_key>/regenerate', methods=['POST'])
@login_required
def regenerate_task_content(plan_id, task_key):
    user_id = session['user_id']
    conn = database.get_db_connection()
    plan, tasks, task = resolve_plan_task(conn, plan_id, task_key, user_id)
    rows = load_task_rows(conn, plan_id, user_id)
    states = task_states(tasks, rows)

    if states[task_key] == 'locked':
        conn.close()
        flash("Esta tarefa está bloqueada. Conclua a leitura da tarefa anterior para liberar.", "warning")
        return redirect(url_for('view_plan', plan_id=plan_id))

    # Só conteúdo de demonstração (ou falha): não gasta cota regerando conteúdo da IA.
    # O read_at é mantido (a tarefa continua concluída).
    cur = conn.execute("""
        UPDATE plan_task_contents
        SET status = 'generating', generation_started_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
        WHERE plan_id = ? AND user_id = ? AND task_key = ?
          AND (status = 'failed' OR (status = 'ready' AND is_simulated = 1))
    """, (plan_id, user_id, task_key))
    conn.commit()
    if cur.rowcount != 1:
        conn.close()
        flash("Este conteúdo já foi gerado pela IA e não precisa ser gerado de novo.", "info")
        return redirect(url_for('view_task_content', plan_id=plan_id, task_key=task_key))

    gen_args = task_generation_args(plan, task, tasks, rows)
    conn.close()
    is_simulated = generate_and_store_task_content(plan_id, user_id, task_key, gen_args)

    if is_simulated is False:
        flash("Conteúdo gerado pela IA.", "success")
    elif is_simulated is True:
        flash("A IA ainda não respondeu. O conteúdo de demonstração continua disponível.", "warning")
    else:
        flash("Não foi possível gerar o conteúdo. Tente novamente em instantes.", "danger")
    return redirect(url_for('view_task_content', plan_id=plan_id, task_key=task_key))

# ----------------------------------------------------
# MINI SEMINÁRIOS INTERATIVOS (F10, F11, F12)
# ----------------------------------------------------

@app.route('/topic/<int:topic_id>/seminar/create', methods=['POST'])
@login_required
def create_seminar(topic_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    topic = conn.execute(
        "SELECT * FROM study_topics WHERE id = ? AND user_id = ?", (topic_id, user_id)
    ).fetchone()

    if not topic:
        conn.close()
        flash("Tópico não encontrado.", "danger")
        return redirect(url_for('dashboard'))

    topic_title = topic['title']
    topic_type = topic['topic_type']
    extracted_text = topic['extracted_text']
    conn.close()

    api_key = get_current_user_api_key()
    seminar_data, is_simulated = ai_service.generate_mini_seminar(
        topic_title=topic_title,
        topic_type=topic_type,
        file_text=extracted_text,
        api_key=api_key
    )

    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO mini_seminars (topic_id, user_id, title, questions_json)
        VALUES (?, ?, ?, ?)
    """, (
        topic_id, user_id, seminar_data.get('title', f"Mini Seminário: {topic_title}"),
        json.dumps(seminar_data, ensure_ascii=False)
    ))
    seminar_id = cursor.lastrowid
    conn.commit()
    conn.close()

    flash("Mini Seminário preparado com sucesso! Responda às perguntas abaixo.", "info")
    return redirect(url_for('view_seminar', seminar_id=seminar_id))

@app.route('/seminar/<int:seminar_id>')
@login_required
def view_seminar(seminar_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    seminar = conn.execute("""
        SELECT s.*, t.title as topic_title, t.topic_type
        FROM mini_seminars s
        JOIN study_topics t ON t.id = s.topic_id
        WHERE s.id = ? AND s.user_id = ?
    """, (seminar_id, user_id)).fetchone()

    if not seminar:
        conn.close()
        flash("Mini Seminário não encontrado.", "danger")
        return redirect(url_for('dashboard'))

    questions_data = json.loads(seminar['questions_json'])
    user_answers = json.loads(seminar['user_answers_json'] or '{}')
    feedback_data = json.loads(seminar['feedback_json'] or '{}') if seminar['feedback_json'] else None
    conn.close()

    return render_template(
        'seminar_view.html',
        seminar=seminar,
        questions_data=questions_data,
        user_answers=user_answers,
        feedback_data=feedback_data
    )

@app.route('/seminar/<int:seminar_id>/submit', methods=['POST'])
@login_required
def submit_seminar(seminar_id):
    user_id = session['user_id']
    conn = database.get_db_connection()
    seminar = conn.execute("""
        SELECT s.*, t.title as topic_title, t.topic_type, t.extracted_text
        FROM mini_seminars s
        JOIN study_topics t ON t.id = s.topic_id
        WHERE s.id = ? AND s.user_id = ?
    """, (seminar_id, user_id)).fetchone()

    if not seminar:
        conn.close()
        flash("Mini Seminário não encontrado.", "danger")
        return redirect(url_for('dashboard'))

    questions_data = json.loads(seminar['questions_json'])
    questions_list = questions_data.get('questions', [])
    topic_title = seminar['topic_title']
    topic_type = seminar['topic_type']
    extracted_text = seminar['extracted_text']
    conn.close()

    # Coleta as respostas do formulário
    user_answers = {}
    for q in questions_list:
        qid = str(q.get('id'))
        answer = request.form.get(f"q_{qid}", "").strip()
        user_answers[qid] = answer

    api_key = get_current_user_api_key()
    evaluation, is_simulated = ai_service.evaluate_mini_seminar(
        topic_title=topic_title,
        topic_type=topic_type,
        file_text=extracted_text,
        questions=questions_list,
        user_answers=user_answers,
        api_key=api_key
    )

    score = float(evaluation.get('score', 0.0))

    conn = database.get_db_connection()
    conn.execute("""
        UPDATE mini_seminars
        SET user_answers_json = ?, feedback_json = ?, score = ?, is_completed = 1
        WHERE id = ?
    """, (
        json.dumps(user_answers, ensure_ascii=False),
        json.dumps(evaluation, ensure_ascii=False),
        score,
        seminar_id
    ))
    conn.commit()
    conn.close()

    flash(f"Mini Seminário avaliado com sucesso! Sua nota foi: {score}%", "success")
    return redirect(url_for('view_seminar', seminar_id=seminar_id))

if __name__ == '__main__':
    app.run(debug=True, port=5000)
