import io
import json
import unittest
import time
from app import app
import database

class StudyIATestCase(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        import os
        os.environ['GEMINI_API_KEY'] = ''  # Para execução ultrarrápida dos testes unitários
        self.client = app.test_client()
        database.init_db()

        # Limpa o usuário de teste se já existir
        conn = database.get_db_connection()
        conn.execute("DELETE FROM users WHERE username = 'alunoteste'")
        conn.commit()
        conn.close()

    def test_full_user_flow(self):
        # 1. Registro de Usuário (F01)
        res = self.client.post('/register', data={
            'name': 'Aluno Teste',
            'username': 'alunoteste',
            'email': f'aluno_{int(time.time())}@teste.com',
            'password': 'senha123teste',
            'confirm_password': 'senha123teste'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Painel de Estudos", res.data)

        # 2. Iniciar Pesquisa de Assunto Geral com Fundamentação Conceitual Inicial (F02)
        res = self.client.post('/topic/new-subject', data={
            'title': 'Engenharia de Software e IA',
            'initial_question': 'Quais os principais benefícios de IA no desenvolvimento?'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Engenharia de Software e IA", res.data)

        # Obter o ID do tópico criado
        conn = database.get_db_connection()
        topic = conn.execute("SELECT id FROM study_topics WHERE title = ?", ('Engenharia de Software e IA',)).fetchone()
        self.assertIsNotNone(topic)
        topic_id = topic['id']

        # Verifica se a fundamentação conceitual inicial foi salva no banco de dados SQLite
        messages = conn.execute("SELECT * FROM chat_messages WHERE topic_id = ?", (topic_id,)).fetchall()
        self.assertTrue(len(messages) >= 1)
        self.assertIn("Conceitual", messages[-1]['content'])

        # 3. Teste de Envio de Dúvida Sucessiva no Chat (Armazenamento contínuo) (F03)
        res = self.client.post(f'/topic/{topic_id}/message', json={
            'message': 'Como organizar meus estudos de forma autorregulada?'
        })
        self.assertEqual(res.status_code, 200)
        json_data = res.get_json()
        self.assertIn('reply', json_data)

        # Verifica que a nova pergunta e resposta foram persistidas no SQLite
        messages_after = conn.execute("SELECT * FROM chat_messages WHERE topic_id = ?", (topic_id,)).fetchall()
        self.assertEqual(len(messages_after), len(messages) + 2)

        # 4. Teste de Exportação do Caderno de Estudos com todo o histórico gravado
        res_export = self.client.get(f'/topic/{topic_id}/export')
        self.assertEqual(res_export.status_code, 200)
        self.assertIn(b"Caderno de Estudos", res_export.data)

        # 5. Upload de Arquivo para Estudo Exclusivo (F05 / F06)
        file_content = (
            "Apostila de Banco de Dados.\n"
            "Normalização é o processo formal de organização de dados para evitar redundância.\n"
            "A Primeira Forma Normal (1FN) elimina grupos repetitivos de colunas."
        )
        fake_file = (io.BytesIO(file_content.encode('utf-8')), 'banco_dados.txt')
        res = self.client.post('/topic/upload-file', data={
            'document': fake_file,
            'custom_title': 'Apostila BD 2026'
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Apostila BD 2026", res.data)

        file_topic = conn.execute("SELECT id FROM study_topics WHERE title = ?", ('Apostila BD 2026',)).fetchone()
        file_topic_id = file_topic['id']

        # 6. Pergunta de informação que NÃO consta no arquivo (Verifica F06 - Fidelidade estrita)
        res = self.client.post(f'/topic/{file_topic_id}/message', json={
            'message': 'Qual a distância entre a Terra e Marte em quilômetros astronômicos?'
        })
        self.assertEqual(res.status_code, 200)
        reply = res.get_json()['reply']
        self.assertIn("não consta", reply.lower())

        # 7. Gerar Plano de Estudo (F07 / F08 / F09)
        res = self.client.post(f'/topic/{topic_id}/plan/create', data={
            'goal': 'Preparação para a prova final',
            'level': 'Intermediário',
            'daily_minutes': '30',
            'days_per_week': '5',
            'deadline': '10 dias'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Progresso Geral de Execu", res.data)

        plan = conn.execute("SELECT id FROM study_plans WHERE topic_id = ?", (topic_id,)).fetchone()
        plan_id = plan['id']

        # 8. Concluir a leitura de uma tarefa e acompanhar o progresso (F13).
        # Antes: POST /plan/<id>/toggle-task marcava a tarefa. Com a features/03 a
        # rota saiu (a única forma de concluir é ler o conteúdo): abre o conteúdo
        # da 1ª tarefa (gerado pelo fallback, sem chave) e conclui a leitura.
        res = self.client.get(f'/plan/{plan_id}/task/d1_t0')
        self.assertEqual(res.status_code, 200)
        res = self.client.post(f'/plan/{plan_id}/task/d1_t0/complete')
        self.assertEqual(res.status_code, 302)
        progress = conn.execute("SELECT progress_percent FROM study_plans WHERE id = ?", (plan_id,)).fetchone()[0]
        self.assertTrue(progress > 0)

        # 9. Criar e Submeter Mini Seminário (F10 / F11 / F12)
        res = self.client.post(f'/topic/{topic_id}/seminar/create', follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        seminar = conn.execute("SELECT id, questions_json FROM mini_seminars WHERE topic_id = ?", (topic_id,)).fetchone()
        seminar_id = seminar['id']
        q_data = json.loads(seminar['questions_json'])
        q1_id = str(q_data['questions'][0]['id'])
        q1_correct = q_data['questions'][0].get('correct_answer', 'A')

        res = self.client.post(f'/seminar/{seminar_id}/submit', data={
            f'q_{q1_id}': q1_correct,
            'q_2': 'A',
            'q_3': 'Minha resposta discursiva explicando com profundidade os conceitos e estratégias de aprendizagem.'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"avaliado com sucesso", res.data)

        conn.close()
        print("\n✅ Todos os testes automatizados do StudyIA passaram com 100% de sucesso!")


class RemoverConfigurarIATestCase(unittest.TestCase):
    """Funcionalidade 01 (docs/features/01-remover-configurar-ia.md): a chave do
    Gemini vem só do ambiente e a interface não pede mais chave."""

    def setUp(self):
        import os
        app.config['TESTING'] = True
        self._env_key = os.environ.get('GEMINI_API_KEY')
        os.environ['GEMINI_API_KEY'] = ''
        self.client = app.test_client()
        database.init_db()

        conn = database.get_db_connection()
        conn.execute("DELETE FROM users WHERE username = 'alunochave'")
        conn.commit()
        conn.close()

        self.client.post('/register', data={
            'name': 'Aluno Chave',
            'username': 'alunochave',
            'email': f'chave_{time.time_ns()}@teste.com',
            'password': 'senha123teste',
            'confirm_password': 'senha123teste'
        }, follow_redirects=True)

        conn = database.get_db_connection()
        self.user_id = conn.execute("SELECT id FROM users WHERE username = 'alunochave'").fetchone()['id']
        conn.close()

    def tearDown(self):
        import os
        if self._env_key is None:
            os.environ.pop('GEMINI_API_KEY', None)
        else:
            os.environ['GEMINI_API_KEY'] = self._env_key

    def test_rota_da_chave_removida(self):
        res = self.client.post('/settings/api-key', data={'gemini_api_key': 'AIzaSyTESTE'})
        self.assertIn(res.status_code, (404, 405))

        conn = database.get_db_connection()
        saved = conn.execute("SELECT gemini_api_key FROM users WHERE id = ?", (self.user_id,)).fetchone()
        conn.close()
        self.assertEqual(saved['gemini_api_key'] or '', '')

    def test_html_sem_modal_e_sem_botao(self):
        res = self.client.get('/dashboard')
        self.assertEqual(res.status_code, 200)
        for trecho in (b'settingsModal', b'openSettingsBtn', b'closeSettingsBtn',
                       b'gemini_api_key', b'Configurar IA', b'onclick'):
            self.assertNotIn(trecho, res.data)

    def test_banner_sem_chave_no_ambiente(self):
        import os
        os.environ['GEMINI_API_KEY'] = ''
        res = self.client.get('/dashboard')
        self.assertIn('Modo demonstração'.encode('utf-8'), res.data)
        self.assertIn('A IA não está configurada neste servidor'.encode('utf-8'), res.data)

    def test_banner_some_com_chave_no_ambiente(self):
        import os
        os.environ['GEMINI_API_KEY'] = 'chave-de-teste'
        res = self.client.get('/dashboard')
        self.assertEqual(res.status_code, 200)
        self.assertNotIn('A IA não está configurada neste servidor'.encode('utf-8'), res.data)

    def test_chave_do_banco_nao_e_usada(self):
        import os
        from flask import session
        from app import get_current_user_api_key

        conn = database.get_db_connection()
        conn.execute("UPDATE users SET gemini_api_key = 'chave-antiga-do-banco' WHERE id = ?", (self.user_id,))
        conn.commit()
        conn.close()

        os.environ['GEMINI_API_KEY'] = 'chave-do-ambiente'
        with app.test_request_context():
            session['user_id'] = self.user_id
            self.assertEqual(get_current_user_api_key(), 'chave-do-ambiente')

    def test_limpeza_das_chaves_salvas(self):
        conn = database.get_db_connection()
        conn.execute("UPDATE users SET gemini_api_key = 'chave-antiga-do-banco' WHERE id = ?", (self.user_id,))
        conn.commit()
        conn.close()

        database.init_db()

        conn = database.get_db_connection()
        restantes = conn.execute("SELECT COUNT(*) FROM users WHERE gemini_api_key != ''").fetchone()[0]
        conn.close()
        self.assertEqual(restantes, 0)


class SessaoOrfaTestCase(unittest.TestCase):
    """Sessão órfã (docs/handoff/backend-pendencias.md §17): o cookie aponta para
    um user_id que não existe no banco. O login_required limpa a sessão e manda
    para o login, em vez de abrir a página e falhar no INSERT (erro 500)."""

    def setUp(self):
        import os
        app.config['TESTING'] = True
        self._env_key = os.environ.get('GEMINI_API_KEY')
        os.environ['GEMINI_API_KEY'] = ''
        self.client = app.test_client()
        database.init_db()

        conn = database.get_db_connection()
        conn.execute("DELETE FROM users WHERE username = 'alunoorfao'")
        conn.commit()
        conn.close()

        self.client.post('/register', data={
            'name': 'Aluno Orfao',
            'username': 'alunoorfao',
            'email': f'orfao_{time.time_ns()}@teste.com',
            'password': 'senha123teste',
            'confirm_password': 'senha123teste'
        }, follow_redirects=True)

        # Remove o usuário do banco, mas mantém o cookie de sessão no cliente.
        conn = database.get_db_connection()
        self.user_id = conn.execute("SELECT id FROM users WHERE username = 'alunoorfao'").fetchone()['id']
        conn.execute("DELETE FROM users WHERE id = ?", (self.user_id,))
        conn.commit()
        conn.close()

        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get('user_id'), self.user_id)

    def tearDown(self):
        import os
        if self._env_key is None:
            os.environ.pop('GEMINI_API_KEY', None)
        else:
            os.environ['GEMINI_API_KEY'] = self._env_key

    def test_dashboard_redireciona_e_limpa_a_sessao(self):
        res = self.client.get('/dashboard')
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers['Location'].endswith('/login'))

        with self.client.session_transaction() as sess:
            self.assertNotIn('user_id', sess)

        res = self.client.get('/login')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Sua sessão expirou. Entre novamente.'.encode('utf-8'), res.data)

    def test_criar_assunto_nao_da_500(self):
        res = self.client.post('/topic/new-subject', data={
            'title': 'Assunto da Sessao Orfa',
            'initial_question': ''
        })
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers['Location'].endswith('/login'))

        conn = database.get_db_connection()
        criados = conn.execute(
            "SELECT COUNT(*) FROM study_topics WHERE title = 'Assunto da Sessao Orfa'"
        ).fetchone()[0]
        conn.close()
        self.assertEqual(criados, 0)

    def test_rota_json_mantem_o_redirect(self):
        # Decisão registrada: as rotas chamadas por fetch continuam com o redirect
        # do login_required (não 401 JSON) até o grupo decidir. Ver docs/handoff §17.
        res = self.client.post('/topic/1/message', json={'message': 'oi'})
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers['Location'].endswith('/login'))

    def test_sessao_valida_continua_entrando(self):
        self.client.post('/register', data={
            'name': 'Aluno Orfao',
            'username': 'alunoorfao',
            'email': f'orfao2_{time.time_ns()}@teste.com',
            'password': 'senha123teste',
            'confirm_password': 'senha123teste'
        })
        res = self.client.get('/dashboard')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Painel de Estudos", res.data)


class LandingTestCase(unittest.TestCase):
    """Landing page (docs/features/04-landing-page.md, §5.1): a rota / mostra a
    landing a quem não tem sessão e manda quem está logado para o dashboard."""

    def setUp(self):
        app.config['TESTING'] = True
        self.client = app.test_client()
        database.init_db()

        conn = database.get_db_connection()
        conn.execute("DELETE FROM users WHERE username = 'alunolanding'")
        conn.commit()
        conn.close()

    def test_visitante_sem_sessao_ve_a_landing(self):
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Transforme qualquer tema em'.encode('utf-8'), res.data)
        # Os dois caminhos da landing: cadastro e login
        self.assertIn(b'href="/register"', res.data)
        self.assertIn(b'href="/login"', res.data)

    def test_landing_tem_previa_de_link(self):
        # Prévia de link (Open Graph + Twitter Card): os apps só usam URL absoluta https.
        # Simula o proxy do Render (TLS termina antes do app, que recebe http).
        res = self.client.get('/', base_url='http://studyia.example/',
                              headers={'X-Forwarded-Proto': 'https'})
        html = res.get_data(as_text=True)
        self.assertIn('<meta property="og:title" content="StudyIA — Transforme qualquer tema em aprendizagem estruturada">', html)
        self.assertIn('<meta property="og:description" content="', html)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', html)
        imagem = 'https://studyia.example/static/img/og/studyia-og-1200x630.jpg'
        self.assertIn(f'<meta property="og:image" content="{imagem}">', html)
        self.assertIn(f'<meta name="twitter:image" content="{imagem}">', html)
        self.assertIn('<link rel="canonical" href="https://studyia.example/">', html)
        # Sem duplicar a descrição
        self.assertEqual(html.count('<meta name="description"'), 1)
        # A imagem existe e é servida como JPEG
        img = self.client.get('/static/img/og/studyia-og-1200x630.jpg')
        self.assertEqual(img.status_code, 200)
        self.assertEqual(img.mimetype, 'image/jpeg')
        img.close()

    def test_logado_vai_para_o_dashboard(self):
        self.client.post('/register', data={
            'name': 'Aluno Landing',
            'username': 'alunolanding',
            'email': f'landing_{time.time_ns()}@teste.com',
            'password': 'senha123teste',
            'confirm_password': 'senha123teste'
        })
        res = self.client.get('/')
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers['Location'].endswith('/dashboard'))


class FocoDoChatTestCase(unittest.TestCase):
    """Foco do chat no assunto do tópico: testa só a montagem do prompt,
    sem chamar a IA real."""

    def test_instrucao_do_modo_assunto_tem_titulo_e_regra_de_foco(self):
        import ai_service
        instrucao = ai_service.build_chat_system_instruction('Fotossíntese', 'subject', None)
        self.assertIn("ASSUNTO DESTE ESTUDO: 'Fotossíntese'", instrucao)
        self.assertIn('REGRA DE FOCO NO ASSUNTO DESTE ESTUDO', instrucao)
        self.assertIn('CLARAMENTE DISTINTO', instrucao)
        self.assertIn('TOLERANTE', instrucao)
        self.assertIn('novo estudo', instrucao)

    def test_modo_arquivo_nao_ganha_a_regra_de_foco(self):
        import ai_service
        instrucao = ai_service.build_chat_system_instruction('Apostila', 'file', 'texto do arquivo')
        self.assertIn('ESTUDO EXCLUSIVO DE ARQUIVO', instrucao)
        self.assertIn('texto do arquivo', instrucao)
        self.assertNotIn('REGRA DE FOCO', instrucao)

    def test_pergunta_atual_aparece_uma_vez_no_prompt(self):
        import ai_service
        pergunta = 'o que é clorofila?'
        # A rota grava a pergunta antes de ler o histórico: ela já vem no fim dele
        historico = [
            {'sender': 'assistant', 'content': 'Visão geral sobre fotossíntese'},
            {'sender': 'user', 'content': pergunta},
        ]
        prompt = ai_service.build_chat_prompt('Fotossíntese', 'subject', None, historico, pergunta)
        self.assertEqual(prompt.count(pergunta), 1)
        self.assertTrue(prompt.endswith(f'[user]: {pergunta}'))
        self.assertIn('[model]: Visão geral sobre fotossíntese', prompt)


class SemEmojisTestCase(unittest.TestCase):
    """Handoff §15: sem emojis nos prompts e nos textos do fallback demo.
    Usa um cliente falso que só guarda os prompts; não chama a IA real."""

    EMOJI = __import__('re').compile('[\U0001F000-\U0001FFFF☀-➿⬀-⯿️]')

    def _sem_emoji(self, texto):
        self.assertEqual(self.EMOJI.findall(json.dumps(texto, ensure_ascii=False)), [])

    def test_fallback_demo_sem_emojis(self):
        import ai_service
        from unittest import mock
        # Sem cliente: todas as funções caem no fallback demo
        with mock.patch.object(ai_service, 'get_gemini_client', return_value=None):
            self._sem_emoji(ai_service.generate_topic_overview('Fotossíntese', 'Como funciona?')[0])
            self._sem_emoji(ai_service.ask_assistant('Fotossíntese', 'subject', None, [], 'o que é?')[0])
            self._sem_emoji(ai_service.ask_assistant('Apostila', 'file', 'texto', [], 'zzzz')[0])
            self._sem_emoji(ai_service.ask_assistant('Apostila', 'file', 'texto da apostila', [], 'apostila')[0])
            self._sem_emoji(ai_service.generate_study_plan('Fotossíntese', 'subject', None, '', '', 30, 5, '')[0])
            seminario = ai_service.generate_mini_seminar('Fotossíntese', 'subject', None)[0]
            self._sem_emoji(seminario)
            self._sem_emoji(ai_service.evaluate_mini_seminar(
                'Fotossíntese', 'subject', None, seminario['questions'], {})[0])

    def test_prompts_pedem_sem_emojis(self):
        import ai_service
        from unittest import mock
        prompts = []

        class ModelosFalsos:
            def generate_content(self, model, contents):
                prompts.append(contents)
                raise RuntimeError('sem IA no teste')

        cliente = mock.Mock(models=ModelosFalsos())
        with mock.patch.object(ai_service, 'get_gemini_client', return_value=cliente):
            ai_service.generate_topic_overview('Fotossíntese')
            ai_service.ask_assistant('Fotossíntese', 'subject', None, [], 'o que é?')
            ai_service.ask_assistant('Apostila', 'file', 'texto', [], 'o que é?')
            ai_service.generate_study_plan('Fotossíntese', 'subject', None, '', '', 30, 5, '')
            ai_service.generate_mini_seminar('Fotossíntese', 'subject', None)
            ai_service.evaluate_mini_seminar('Fotossíntese', 'subject', None, [], {})

        self.assertEqual(len(prompts), 18)  # 6 chamadas x 3 modelos
        for prompt in prompts:
            self.assertRegex(prompt, '(Não use emojis|sem emojis)')
            self._sem_emoji(prompt)



class ConteudoDoPlanoTestCase(unittest.TestCase):
    """Conteúdo de cada tarefa do plano (docs/features/03). Nunca chama a IA real:
    usa o fallback (sem chave) ou um mock de ai_service.generate_task_content.
    A pré-geração roda de forma síncrona (start_background trocado por chamada direta)."""

    PLAN = {
        "title": "Plano de Estudos — Fotossíntese",
        "overview": "Plano de teste",
        "total_days": 2,
        "daily_minutes": 30,
        "days": [
            {"day_number": 1, "topic": "Fase clara", "estimated_minutes": 30,
             "tasks": ["Ler sobre a clorofila (18 min)", "Anotar os termos da fase clara (12 min)"]},
            {"day_number": 2, "topic": "Ciclo de Calvin", "estimated_minutes": 30,
             "tasks": ["Estudar o ciclo de Calvin", "Comparar as duas fases"]},
        ],
    }
    IA_OK = ("## Introdução\nTexto.\n\n## Explicação em tópicos\n- a\n\n## Exemplo prático\nEx.\n\n"
             "## Resumo em pontos\n- ponto-chave da {key}\n\n## Para refletir\n- Por quê?\n\n"
             "## Para se aprofundar\n**Termos de busca:**\n- termo\n")

    def setUp(self):
        import os, sys
        from unittest import mock
        app.config['TESTING'] = True
        os.environ['GEMINI_API_KEY'] = ''
        database.init_db()
        self.app_module = sys.modules['app']
        self.ai = sys.modules['ai_service']

        conn = database.get_db_connection()
        conn.execute("DELETE FROM users WHERE username IN ('conteudo_a', 'conteudo_b')")
        conn.commit()
        conn.close()

        self.client = self._register('conteudo_a')
        self.user_id = self._user_id('conteudo_a')
        self.topic_id, self.plan_id = self._create_plan(self.user_id)

        # Pré-geração determinística: roda na hora, sem thread
        patcher = mock.patch.object(self.app_module, 'start_background', side_effect=lambda f, *a: f(*a))
        patcher.start()
        self.addCleanup(patcher.stop)

    # ---------- helpers ----------
    def _register(self, username):
        client = app.test_client()
        client.post('/register', data={
            'name': 'Aluno Conteúdo', 'username': username,
            'email': f'{username}_{time.time_ns()}@teste.com',
            'password': 'senha123teste', 'confirm_password': 'senha123teste'
        })
        return client

    def _user_id(self, username):
        conn = database.get_db_connection()
        uid = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()[0]
        conn.close()
        return uid

    def _create_plan(self, user_id, topic_type='subject', text=None):
        conn = database.get_db_connection()
        cur = conn.execute(
            "INSERT INTO study_topics (user_id, title, topic_type, extracted_text) VALUES (?, ?, ?, ?)",
            (user_id, 'Fotossíntese', topic_type, text))
        topic_id = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO study_plans (topic_id, user_id, goal, level, daily_minutes, days_per_week, plan_json) "
            "VALUES (?, ?, 'Prova', 'Intermediário', 30, 2, ?)",
            (topic_id, user_id, json.dumps(self.PLAN, ensure_ascii=False)))
        plan_id = cur.lastrowid
        conn.commit()
        conn.close()
        return topic_id, plan_id

    def _rows(self, plan_id=None):
        conn = database.get_db_connection()
        rows = conn.execute("SELECT * FROM plan_task_contents WHERE plan_id = ? ORDER BY id",
                            (plan_id or self.plan_id,)).fetchall()
        conn.close()
        return rows

    def _plan(self):
        conn = database.get_db_connection()
        row = conn.execute("SELECT * FROM study_plans WHERE id = ?", (self.plan_id,)).fetchone()
        conn.close()
        return row

    def _mock_ia(self, calls):
        def fake(**kwargs):
            calls.append(kwargs)
            key = kwargs['task_text']
            return self.IA_OK.format(key=key), False
        from unittest import mock
        return mock.patch.object(self.ai, 'generate_task_content', side_effect=fake)

    def _url(self, key, action=''):
        return f'/plan/{self.plan_id}/task/{key}' + (f'/{action}' if action else '')

    # ---------- geração ----------
    def test_gera_uma_vez_e_salva(self):
        calls = []
        with self._mock_ia(calls):
            res1 = self.client.get(self._url('d1_t0'))
            res2 = self.client.get(self._url('d1_t0'))
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(len(calls), 1)
        # A 2ª abertura serve o mesmo conteúdo salvo (o HTML da 1ª traz o flash do cadastro)
        conteudo = self._rows()[0]['content']
        self.assertIn('ponto-chave', conteudo)
        self.assertEqual(res2.status_code, 200)
        self.assertIn('ponto-chave', res2.get_data(as_text=True))
        rows = self._rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['status'], 'ready')
        self.assertEqual(rows[0]['is_simulated'], 0)
        self.assertIn('Concluí a leitura', res1.get_data(as_text=True))

    def test_sem_duplicidade_com_duas_requisicoes_ao_mesmo_tempo(self):
        import threading
        from unittest import mock
        calls = []

        def slow(**kwargs):
            calls.append(kwargs)
            time.sleep(0.4)
            return self.IA_OK.format(key='x'), False

        other = app.test_client()
        with self.client.session_transaction() as s1, other.session_transaction() as s2:
            s2.update(dict(s1))
        results = []
        with mock.patch.object(self.ai, 'generate_task_content', side_effect=slow):
            threads = [threading.Thread(target=lambda c=c: results.append(c.get(self._url('d1_t0'))))
                       for c in (self.client, other)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self._rows()), 1)
        # Uma gerou; a outra viu "em geração" (Refresh) ou o conteúdo pronto
        self.assertTrue(all(r.status_code == 200 for r in results))

    def test_em_geracao_responde_refresh_e_reserva_velha_e_retomada(self):
        calls = []
        conn = database.get_db_connection()
        conn.execute("INSERT INTO plan_task_contents (plan_id, user_id, task_key, status) VALUES (?, ?, 'd1_t0', 'generating')",
                     (self.plan_id, self.user_id))
        conn.commit()
        with self._mock_ia(calls):
            res = self.client.get(self._url('d1_t0'))
        self.assertEqual(res.headers.get('Refresh'), '3')
        self.assertIn('Gerando o conteúdo', res.get_data(as_text=True))
        self.assertEqual(len(calls), 0)

        # Reserva velha (worker morreu no meio): a próxima abertura assume e gera
        conn.execute("UPDATE plan_task_contents SET generation_started_at = datetime('now', '-10 minutes')")
        conn.commit()
        conn.close()
        with self._mock_ia(calls):
            res = self.client.get(self._url('d1_t0'))
        self.assertIsNone(res.headers.get('Refresh'))
        self.assertEqual(len(calls), 1)
        self.assertEqual(self._rows()[0]['status'], 'ready')

    # ---------- sequência ----------
    def test_tarefa_bloqueada_recusada_no_servidor(self):
        calls = []
        with self._mock_ia(calls):
            res = self.client.get(self._url('d1_t1'))
            self.assertEqual(res.status_code, 302)
            self.assertTrue(res.headers['Location'].endswith(f'/plan/{self.plan_id}'))
            res = self.client.post(self._url('d2_t0', 'complete'))
            self.assertEqual(res.status_code, 302)
            res = self.client.post(self._url('d2_t0', 'regenerate'))
            self.assertEqual(res.status_code, 302)
        self.assertEqual(len(calls), 0)
        self.assertEqual(len(self._rows()), 0)
        self.assertEqual(self._plan()['progress_percent'], 0)

    def test_concluir_registra_e_e_idempotente_e_atualiza_progresso(self):
        with self._mock_ia([]):
            self.client.get(self._url('d1_t0'))
            res = self.client.post(self._url('d1_t0', 'complete'))
        self.assertEqual(res.status_code, 302)
        first = [r for r in self._rows() if r['task_key'] == 'd1_t0'][0]
        self.assertIsNotNone(first['read_at'])
        plan = self._plan()
        self.assertEqual(plan['progress_percent'], 25.0)
        self.assertEqual(json.loads(plan['completed_tasks_json']), ['d1_t0'])

        time.sleep(1.1)  # o CURRENT_TIMESTAMP tem resolução de 1 s
        with self._mock_ia([]):
            self.client.post(self._url('d1_t0', 'complete'))
        again = [r for r in self._rows() if r['task_key'] == 'd1_t0'][0]
        self.assertEqual(again['read_at'], first['read_at'])  # não muda, não desmarca
        self.assertEqual(self._plan()['progress_percent'], 25.0)

    def test_nao_conclui_sem_conteudo_pronto(self):
        res = self.client.post(self._url('d1_t0', 'complete'))
        self.assertEqual(res.status_code, 302)
        self.assertEqual(len(self._rows()), 0)
        self.assertEqual(self._plan()['progress_percent'], 0)

    def test_concluir_libera_a_proxima_e_pre_gera(self):
        calls = []
        with self._mock_ia(calls):
            self.client.get(self._url('d1_t0'))
            self.client.post(self._url('d1_t0', 'complete'))
            self.assertEqual(len(calls), 2)  # a 1ª tarefa + a pré-geração da 2ª
            nxt = [r for r in self._rows() if r['task_key'] == 'd1_t1'][0]
            self.assertEqual(nxt['status'], 'ready')
            self.assertIsNone(nxt['read_at'])
            res = self.client.get(self._url('d1_t1'))  # abre na hora, sem gerar de novo
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(calls), 2)
        page = self.client.get(f'/plan/{self.plan_id}').get_data(as_text=True)
        self.assertIn('Progresso Geral de Execu', page)
        self.assertIn('Reler', page)
        self.assertIn('Conclua a leitura anterior para liberar', page)

    def test_toggle_task_nao_existe_mais(self):
        res = self.client.post(f'/plan/{self.plan_id}/toggle-task', json={'task_key': 'd1_t0'})
        self.assertEqual(res.status_code, 404)
        self.assertEqual(self._plan()['progress_percent'], 0)

    # ---------- demonstração ----------
    def test_fallback_demo_avisa_permite_tentar_de_novo_e_conta_a_leitura(self):
        res = self.client.get(self._url('d1_t0'))  # sem chave: fallback
        html = res.get_data(as_text=True)
        self.assertEqual(self._rows()[0]['is_simulated'], 1)
        self.assertIn('Conteúdo de demonstração', html)
        self.assertIn('Tentar gerar novamente', html)

        self.client.post(self._url('d1_t0', 'complete'))
        self.assertEqual(self._plan()['progress_percent'], 25.0)
        read_at = self._rows()[0]['read_at']
        self.assertIsNotNone(read_at)

        # Com a IA funcionando: substitui, zera o is_simulated e mantém o read_at
        with self._mock_ia([]):
            self.client.post(self._url('d1_t0', 'regenerate'))
        row = [r for r in self._rows() if r['task_key'] == 'd1_t0'][0]
        self.assertEqual(row['is_simulated'], 0)
        self.assertIn('ponto-chave', row['content'])
        self.assertEqual(row['read_at'], read_at)

        # Conteúdo da IA não pode ser regerado
        calls = []
        with self._mock_ia(calls):
            self.client.post(self._url('d1_t0', 'regenerate'))
        self.assertEqual(len(calls), 0)

    # ---------- prompt ----------
    def test_modo_arquivo_usa_so_o_documento(self):
        prompt = self.ai.build_task_content_prompt(
            'Apostila', 'file', 'TEXTO-DO-DOCUMENTO ' * 3, 'Prova', 'Iniciante',
            'Fase clara', 'Ler o capítulo 1', 15, 30)
        self.assertIn('TEXTO-DO-DOCUMENTO', prompt)
        self.assertIn('EXCLUSIVAMENTE', prompt)
        self.assertIn('O material enviado não aborda este ponto', prompt)
        self.assertNotIn('MODO ARQUIVO', self.ai.build_task_content_prompt(
            'Fotossíntese', 'subject', None, 'Prova', 'Iniciante', 'Fase clara', 'Ler', 15, 30))

        # Pela rota: o texto do arquivo chega à geração, e o fallback usa trecho do documento
        topic_id, plan_id = self._create_plan(self.user_id, 'file', 'A clorofila absorve a luz vermelha e azul. ' * 5)
        calls = []
        with self._mock_ia(calls):
            self.client.get(f'/plan/{plan_id}/task/d1_t0')
        self.assertEqual(calls[0]['topic_type'], 'file')
        self.assertIn('clorofila absorve', calls[0]['file_text'])
        self.client.post(f'/plan/{plan_id}/task/d1_t0/regenerate')  # IA ok: recusado
        content = self.ai._task_content_fallback('Apostila', 'file', 'A clorofila absorve a luz vermelha.',
                                                      'Iniciante', 'Fase clara', 'Ler sobre a clorofila')
        self.assertIn('Trecho do material', content)
        self.assertIn('clorofila absorve', content)

    def test_continuidade_inclui_os_resumos_das_anteriores(self):
        calls = []
        with self._mock_ia(calls):
            self.client.get(self._url('d1_t0'))
            self.client.post(self._url('d1_t0', 'complete'))
        previous = calls[1]['previous']  # pré-geração da d1_t1
        self.assertEqual(previous[0]['task'], 'Ler sobre a clorofila (18 min)')
        self.assertIn('ponto-chave da Ler sobre a clorofila', previous[0]['summary'])
        self.assertEqual(calls[1]['task_minutes'], 12)  # "(12 min)" do texto
        self.assertEqual(calls[0]['level'], 'Intermediário')
        prompt = self.ai.build_task_content_prompt(**{k: v for k, v in calls[1].items() if k != 'api_key'})
        self.assertIn('ponto-chave da Ler sobre a clorofila', prompt)
        self.assertIn('NÍVEL INTERMEDIÁRIO', prompt)

    def test_estrutura_fixa_sem_links_e_sem_emojis(self):
        import re
        emoji = re.compile('[\U0001F000-\U0001FFFF☀-➿⬀-⯿️]')
        bruto = ("```markdown\n# Título\n## Introdução: o que é\nVeja [este site](https://exemplo.com) e www.x.com 🚀\n"
                 "## Explicação em tópicos\n" + "palavra " * 300 + "\n## Exemplo prático\nx\n## Resumo em pontos\n- a\n"
                 "## Para refletir\n- b\n## Para se aprofundar\n- c\n```")
        limpo = self.ai.clean_task_content(bruto)
        self.assertTrue(self.ai.validate_task_content(limpo, 450))
        self.assertNotIn('http', limpo)
        self.assertNotIn('www', limpo)
        self.assertEqual(emoji.findall(limpo), [])
        self.assertIn('## Introdução\n', limpo)
        self.assertNotIn('# Título', limpo)
        self.assertFalse(self.ai.validate_task_content('## Introdução\n' + 'a ' * 500, 450))

        for mode, text in (('subject', None), ('file', 'A clorofila absorve a luz. ' * 10)):
            content = self.ai._task_content_fallback('Fotossíntese', mode, text, 'Iniciante', 'Fase clara', 'Ler')
            for title in self.ai.TASK_CONTENT_SECTIONS:
                self.assertIn(f'## {title}\n', content)
            self.assertNotIn('http', content)
            self.assertNotIn('www', content)
            self.assertEqual(emoji.findall(content), [])

    # ---------- isolamento e validação ----------
    def test_isolamento_outro_usuario_recebe_404(self):
        with self._mock_ia([]):
            self.client.get(self._url('d1_t0'))
        other = self._register('conteudo_b')
        for method, action in (('get', ''), ('post', 'complete'), ('post', 'regenerate')):
            res = getattr(other, method)(self._url('d1_t0', action))
            self.assertEqual(res.status_code, 404)
        self.assertIsNone(self._rows()[0]['read_at'])

    def test_task_key_invalida_404(self):
        for key in ('x', 'd99_t0', 'd1_t99'):
            self.assertEqual(self.client.get(self._url(key)).status_code, 404)
        self.assertEqual(len(self._rows()), 0)

    def test_excluir_topico_apaga_os_conteudos(self):
        with self._mock_ia([]):
            self.client.get(self._url('d1_t0'))
        self.assertEqual(len(self._rows()), 1)
        self.client.post(f'/topic/{self.topic_id}/delete')
        self.assertEqual(len(self._rows()), 0)


if __name__ == '__main__':
    unittest.main()
