import sqlite3
import os

DB_PATH = os.environ.get("DATABASE_PATH", "studyia.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Tabela de Usuários
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        gemini_api_key TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # Tabela de Tópicos/Pesquisas de Estudo (Assuntos gerais ou Arquivos)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS study_topics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        topic_type TEXT NOT NULL CHECK(topic_type IN ('subject', 'file')),
        file_name TEXT,
        file_path TEXT,
        extracted_text TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Mensagens do Chat / Assistente
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chat_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic_id INTEGER NOT NULL,
        sender TEXT NOT NULL CHECK(sender IN ('user', 'assistant')),
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (topic_id) REFERENCES study_topics(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Planos de Estudo
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS study_plans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        goal TEXT,
        level TEXT,
        daily_minutes INTEGER DEFAULT 30,
        days_per_week INTEGER DEFAULT 5,
        deadline TEXT,
        plan_json TEXT NOT NULL,
        completed_tasks_json TEXT DEFAULT '[]',
        progress_percent REAL DEFAULT 0.0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (topic_id) REFERENCES study_topics(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Mini Seminários
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mini_seminars (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        topic_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        questions_json TEXT NOT NULL,
        user_answers_json TEXT,
        feedback_json TEXT,
        score REAL DEFAULT NULL,
        is_completed INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (topic_id) REFERENCES study_topics(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)

    # Conteúdo de leitura de cada tarefa do plano (docs/features/03).
    # - task_key: a mesma fórmula do plan_view.html ("d{day_number}_t{indice}").
    # - UNIQUE(plan_id, task_key): no máximo um conteúdo por tarefa, mesmo com
    #   clique duplo ou duas abas (a reserva é um INSERT OR IGNORE).
    # - status: 'generating' (reservado, IA em andamento), 'ready' (salvo, da IA
    #   ou de demonstração; ver is_simulated) ou 'failed' (erro inesperado).
    # - read_at: NULL = não concluída; preenchido uma vez e nunca volta a NULL.
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS plan_task_contents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        plan_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        task_key TEXT NOT NULL,
        task_text TEXT,
        content TEXT,
        is_simulated INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'generating'
            CHECK(status IN ('generating', 'ready', 'failed')),
        generation_started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        read_at TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(plan_id, task_key),
        FOREIGN KEY (plan_id) REFERENCES study_plans(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)

    # Planos antigos (docs/features/03, decisão 10): o progresso passa a contar só
    # leituras concluídas. Zera as marcas do checkbox antigo nos planos que ainda
    # não têm nenhuma leitura. Idempotente: depois da 1ª execução não acha linhas.
    cursor.execute("""
        UPDATE study_plans
        SET completed_tasks_json = '[]', progress_percent = 0.0
        WHERE (progress_percent != 0 OR completed_tasks_json != '[]')
          AND id NOT IN (
              SELECT plan_id FROM plan_task_contents WHERE read_at IS NOT NULL
          )
    """)

    # Limpeza das chaves do Gemini salvas pela interface antiga (docs/features/01, opção C).
    # A chave agora vem só do .env; a coluna sai num PR futuro de banco.
    # Idempotente: depois da 1ª execução não encontra mais linhas.
    cursor.execute("UPDATE users SET gemini_api_key = '' WHERE gemini_api_key IS NOT NULL AND gemini_api_key != ''")

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Banco de dados inicializado com sucesso!")
