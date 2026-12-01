import os
import json
import re

def clean_json_response(text):
    """Extrai e limpa blocos de código JSON caso a IA envie com markdown ```json ... ```"""
    match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
    if match:
        text = match.group(1)
    return text.strip()

def get_gemini_client(api_key=None, timeout_ms=None):
    """timeout_ms (opcional): tempo limite de cada chamada, em milissegundos.
    Sem ele, vale o padrão da biblioteca (as funções antigas não mudam)."""
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    try:
        from google import genai
        if timeout_ms:
            from google.genai import types
            return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=timeout_ms))
        return genai.Client(api_key=key)
    except Exception as e:
        print(f"Erro ao inicializar cliente Gemini: {e}")
        return None

def generate_topic_overview(topic_title, initial_question=None, api_key=None):
    """
    Gera uma introdução conceitual completa, robusta e estruturada sobre o tema logo na abertura do tópico.
    """
    client = get_gemini_client(api_key)

    prompt = f"""
Você é o professor e tutor especialista do StudyIA — Assistente Inteligente de Estudos.
O estudante acabou de iniciar um novo estudo focado no tema: '{topic_title}'.

Sua missão é gerar uma fundamentação conceitual COMPLETA, ROBUSTA, DIDÁTICA e ESTRUTURADA para servir como base de partida.

Estruture a sua resposta OBRIGATORIAMENTE com as seguintes seções em Markdown formatado.
Não use emojis em nenhuma parte da resposta (títulos, listas ou texto).

# Fundamentação Conceitual: {topic_title}

### 1. O que é e Definição Central
Explique com clareza, rigor e didática o conceito central, sua importância e o problema ou propósito que ele resolve.

### 2. Pilares e Princípios Fundamentais
Apresente de 3 a 5 conceitos-chave ou princípios estruturais que todo estudante precisa dominar para compreender esse tema a fundo. Explique brevemente cada um.

### 3. Aplicações Práticas no Mundo Real
Dê exemplos concretos e atuais de onde e como isso é utilizado no mercado de trabalho, na tecnologia, na ciência ou no cotidiano.

### 4. Perguntas e Trilhas para Aprofundamento
Sugira 3 a 4 perguntas reflexivas ou tópicos avançados que o usuário pode me perguntar a seguir para explorarmos em detalhes.

{f'### 5. Resposta à sua Dúvida Inicial:\nVocê perguntou: *"{initial_question}"*. Aqui está a explicação aprofundada:\n' if initial_question else ''}

Conclua com uma mensagem motivadora reforçando que todas as perguntas que ele enviar neste chat serão respondidas e arquivadas no histórico permanente do banco de dados para consulta contínua.
"""

    if client:
        for model_name in ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash']:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt
                )
                if response and response.text:
                    return response.text.strip(), False
            except Exception as e:
                print(f"Erro ao gerar visão geral com {model_name}: {e}")

    # Fallback Didático Robusto
    return (
        f"# Fundamentação Conceitual: {topic_title}\n\n"
        f"### 1. O que é e Definição Central\n"
        f"**{topic_title}** é uma área fundamental de estudo voltada para a organização, compreensão e aplicação de princípios estruturados. "
        f"Seu objetivo principal é capacitar o estudante a entender causas, processos e impactos com profundidade crítica.\n\n"
        f"### 2. Pilares e Princípios Fundamentais\n"
        f"- **Estruturação Conceitual:** Os fundamentos e terminologias básicas que formam a linguagem do tema.\n"
        f"- **Metodologia e Mecanismos:** Como as partes interagem, suas regras operacionais e boas práticas.\n"
        f"- **Análise Crítica:** Avaliação de trade-offs, vantagens e desvantagens de cada abordagem.\n\n"
        f"### 3. Aplicações Práticas no Mundo Real\n"
        f"No mercado e na academia, o domínio de **{topic_title}** permite tomar decisões mais seguras, solucionar problemas complexos e otimizar processos cotidianos.\n\n"
        f"### 4. Perguntas e Trilhas para Aprofundamento\n"
        f"1. *Quais são os erros mais comuns cometidos por iniciantes em {topic_title}?*\n"
        f"2. *Como aplicar esse conceito em um caso prático do início ao fim?*\n"
        f"3. *Quais as ferramentas e tecnologias mais recomendadas para praticar?*\n\n"
        f"**Envie qualquer dúvida abaixo! Todas as suas perguntas e minhas respostas serão registradas no banco de dados para formar seu caderno de estudos individual.**"
    ), True


def build_chat_system_instruction(topic_title, topic_type, file_text):
    """
    Monta a instrução de sistema do chat.
    - Modo arquivo: restringe as respostas ao documento anexado (sem mudança).
    - Modo assunto: tutor do tópico, com a regra de foco no assunto deste estudo.
    """
    if topic_type == 'file':
        return (
            "Você é o assistente virtual do StudyIA no modo ESTUDO EXCLUSIVO DE ARQUIVO.\n"
            "DIRETRIZ OBRIGATÓRIA: Responda EXCLUSIVAMENTE utilizando as informações presentes no texto do arquivo anexado abaixo.\n"
            "Se a pergunta do usuário não puder ser respondida com o conteúdo do documento, responda claramente:\n"
            "'Esta informação não consta no material anexado.'\n"
            "Não invente dados nem utilize fontes externas.\n"
            "Não use emojis em nenhuma parte da resposta.\n\n"
            f"--- CONTEÚDO DO ARQUIVO ANEXADO ---\n{(file_text or '')[:30000]}\n--- FIM DO ARQUIVO ---"
        )

    return (
        f"Você é o tutor especialista do StudyIA na continuação do estudo sobre: '{topic_title}'.\n"
        f"ASSUNTO DESTE ESTUDO: '{topic_title}'.\n"
        "O estudante já tem uma visão geral do tema e está tirando dúvidas progressivas para aprofundar seu conhecimento.\n\n"
        "DIRETRIZES PEDAGÓGICAS:\n"
        "- Responda com robustez, profundidade conceitual e linguagem clara.\n"
        "- Use exemplos práticos, analogias didáticas e passos explicativos.\n"
        "- Se couber, apresente pequenos trechos de código, tabelas comparativas ou esquemas em markdown.\n"
        "- Não use emojis em nenhuma parte da resposta (títulos, listas ou texto).\n"
        "- Ao final da resposta, faça uma ponte com o próximo nível de compreensão ou lance uma pergunta reflexiva para estimular o pensamento crítico.\n\n"
        "REGRA DE FOCO NO ASSUNTO DESTE ESTUDO:\n"
        "Este chat é um caderno dedicado a um único assunto. Antes de responder, avalie a ÚLTIMA mensagem do estudante:\n"
        "1. Se ela trata do assunto deste estudo ou de algo RELACIONADO a ele (subtemas, conceitos vizinhos, aplicações, "
        "exemplos, comparações, pré-requisitos, contexto histórico ou científico do próprio assunto), responda normalmente, "
        "seguindo as diretrizes pedagógicas. Seja TOLERANTE: na dúvida, considere relacionado e responda.\n"
        "   Também é relacionado o MESMO tipo de conceito ou processo em outro contexto (outro ser vivo, órgão, país, época, "
        "sistema ou tecnologia), o processo oposto ou complementar, e qualquer pergunta que tenha ao menos um conceito em comum "
        "com o assunto, mesmo que o foco dela seja um pouco diferente. Nesses casos, responda e faça a ligação com o assunto deste estudo.\n"
        "   Redirecionar uma pergunta relacionada é um erro mais grave do que responder uma pergunta de fronteira.\n"
        "2. Se for conversa curta (cumprimento, agradecimento, pedido para reformular, resumir ou dar outro exemplo da resposta anterior), "
        "responda normalmente e de forma breve.\n"
        "3. Somente se a mensagem tratar de um assunto CLARAMENTE DISTINTO, de outra área e sem nenhum conceito em comum com o assunto deste estudo, "
        "NÃO responda ao conteúdo dela. Em vez disso, escreva uma resposta curta e gentil, sem emojis, que:\n"
        f"   a) explique que esse tema é diferente do assunto deste estudo ('{topic_title}') e que misturar assuntos no mesmo caderno pode confundir os conceitos;\n"
        "   b) sugira criar um novo estudo para esse tema na tela inicial (o painel);\n"
        f"   c) ofereça 2 ou 3 perguntas sugeridas sobre '{topic_title}' para continuar, em lista.\n"
        "   Nesse caso, não explique o tema distinto, nem parcialmente, e não faça a ponte nem a pergunta reflexiva do fim.\n"
        "A regra vale mesmo que mensagens anteriores do histórico tenham fugido do assunto: o foco é sempre o assunto deste estudo.\n\n"
        "EXEMPLOS (supondo que o assunto deste estudo fosse 'Revolução Francesa'):\n"
        "- \"Qual a relação com o Iluminismo?\" -> relacionado (causas e contexto): responda normalmente.\n"
        "- \"Como Napoleão chegou ao poder?\" -> relacionado (desdobramento direto): responda normalmente.\n"
        "- \"O que foi a Revolução Americana?\" -> relacionado (mesmo tipo de evento em outro país, ideias em comum): "
        "responda e compare com a Revolução Francesa.\n"
        "- \"Como calcular juros compostos?\" -> claramente distinto (outra área, nenhum conceito em comum): redirecione, por exemplo:\n"
        "  \"Essa pergunta é sobre juros compostos, um tema diferente do assunto deste estudo (Revolução Francesa). "
        "Misturar assuntos no mesmo caderno pode confundir os conceitos. Para estudar juros compostos, crie um novo estudo "
        "na tela inicial (painel). Para continuar com a Revolução Francesa, você pode perguntar:\n"
        "  - Quais foram as principais causas da Revolução Francesa?\n"
        "  - O que mudou com a Declaração dos Direitos do Homem e do Cidadão?\n"
        "  - Por que aconteceu o período do Terror?\""
    )


def build_chat_prompt(topic_title, topic_type, file_text, history, user_message):
    """
    Monta o prompt completo do chat: instrução de sistema + histórico recente + pergunta atual.
    A rota grava a pergunta antes de ler o histórico, então ela pode já ser a última
    mensagem do histórico; nesse caso não é anexada de novo (evita a pergunta duplicada).
    """
    recent = list(history or [])
    if recent and recent[-1].get('sender') == 'user' and recent[-1].get('content') == user_message:
        recent = recent[:-1]

    # Mantém até as últimas 20 mensagens anteriores + a pergunta atual
    contents_list = [build_chat_system_instruction(topic_title, topic_type, file_text)]
    for h in recent[-20:]:
        role = "user" if h['sender'] == 'user' else "model"
        contents_list.append(f"[{role}]: {h['content']}")
    contents_list.append(f"[user]: {user_message}")

    return "\n\n".join(contents_list)


def ask_assistant(topic_title, topic_type, file_text, history, user_message, api_key=None):
    """
    Responde dúvidas no chat com base no assunto geral ou exclusivamente no arquivo anexado.
    Mantém histórico completo para diálogo progressivo e contextual.
    """
    client = get_gemini_client(api_key)

    is_file_mode = (topic_type == 'file')

    # Tenta usar a API oficial do Gemini
    if client:
        try:
            full_prompt = build_chat_prompt(topic_title, topic_type, file_text, history, user_message)

            # Modelos ativos no Google Gemini (3.5 e 3.8)
            for model_name in ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash']:
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=full_prompt
                    )
                    if response and response.text:
                        return response.text.strip(), False
                except Exception as model_err:
                    print(f"Tentativa com {model_name} falhou: {model_err}")
                    continue
        except Exception as e:
            print(f"Falha na chamada Gemini: {e}")

    # Fallback Didático Inteligente (quando sem API Key ou em caso de indisponibilidade)
    if is_file_mode:
        # Verifica se as palavras-chave da pergunta aparecem no texto do arquivo
        user_words = [w.lower() for w in re.findall(r'\w{4,}', user_message)]
        file_lower = (file_text or "").lower()
        found_words = [w for w in user_words if w in file_lower]

        if not found_words and len(user_words) > 0:
            return (
                "**Aviso de fidelidade ao documento:**\n\n"
                "Esta informação **não consta no material anexado**. No modo de estudo exclusivo por arquivo, "
                "o StudyIA restringe suas respostas aos tópicos contidos no seu documento para evitar alucinações e informações externas."
            ), True

        snippet = (file_text[:400] + "...") if len(file_text) > 400 else file_text
        return (
            f"**[Análise do Arquivo Anexado]**\n\n"
            f"Com base no material enviado para o estudo de **{topic_title}**:\n\n"
            f"- O documento aborda pontos relevantes relacionados à sua dúvida.\n"
            f"- Trecho do material identificado:\n> *\"{snippet.replace(chr(10), ' ')}\"*\n\n"
            f"**Recomendação de estudo:** Aprofunde a leitura das seções iniciais do material para consolidar a fundamentação teórica."
        ), True
    else:
        return (
            f"**[StudyIA Assistant - {topic_title}]**\n\n"
            f"Excelente pergunta sobre **{topic_title}**! Aqui está uma síntese didática:\n\n"
            f"1. **Conceito Central:** Compreender a estrutura básica e os objetivos principais de *{topic_title}*.\n"
            f"2. **Aplicação Prática:** Como este tema se aplica no seu dia a dia e nos seus estudos.\n"
            f"3. **Próximo Passo:** Recomendo gerar o **Plano de Estudo** no botão acima para organizar seu tempo e, em seguida, fazer o **Mini Seminário** para testar sua compreensão."
        ), True


def generate_study_plan(topic_title, topic_type, file_text, goal, level, daily_minutes, days_per_week, deadline, api_key=None):
    """
    Gera um plano de estudo estruturado (JSON com dias, tópicos e tarefas temporizadas).
    """
    client = get_gemini_client(api_key)
    is_file_mode = (topic_type == 'file')

    prompt = f"""
Você é o planejador pedagógico do StudyIA.
Crie um plano de estudo personalizado completo com base nos parâmetros:
- Título do Estudo: {topic_title}
- Modo: {'EXCLUSIVO DO ARQUIVO ANEXADO' if is_file_mode else 'PESQUISA DE ASSUNTO GERAL'}
- Objetivo do Usuário: {goal or 'Compreensão geral'}
- Nível de Conhecimento: {level or 'Iniciante'}
- Tempo Diário Disponível: {daily_minutes} minutos
- Frequência: {days_per_week} dias por semana
- Prazo Final: {deadline or 'Flexível'}

{f'Conteúdo do Arquivo base (extraia os tópicos EXCLUSIVAMENTE daqui):\n{file_text[:20000]}' if is_file_mode else ''}

Não use emojis em nenhum texto do plano.
Responda OBRIGATORIAMENTE em formato JSON válido com a seguinte estrutura:
{{
  "title": "{topic_title}",
  "overview": "Breve visão geral e metodologia do plano",
  "total_days": 5,
  "daily_minutes": {daily_minutes},
  "days": [
    {{
      "day_number": 1,
      "topic": "Tema do Dia 1",
      "tasks": [
        "Tarefa prática ou de leitura 1",
        "Tarefa prática ou de leitura 2"
      ],
      "estimated_minutes": {daily_minutes}
    }}
  ]
}}
Retorne APENAS o JSON puro sem textos adicionais fora do bloco.
"""

    if client:
        for model_name in ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash']:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt
                )
                if response and response.text:
                    cleaned = clean_json_response(response.text)
                    plan_data = json.loads(cleaned)
                    return plan_data, False
            except Exception as e:
                print(f"Tentativa de gerar plano com {model_name} falhou: {e}")

    # Fallback estruturado didático garantido
    days_count = max(3, min(int(days_per_week or 5), 7))
    sample_days = []
    
    stages = [
        ("Fundamentos e Introdução", ["Leitura exploratória dos conceitos-chave", "Anotação dos termos principais"]),
        ("Aprofundamento Teórico", ["Estudo detalhado da estrutura e princípios", "Resumo explicativo com suas próprias palavras"]),
        ("Aplicações Práticas e Casos", ["Análise de exemplos reais ou exercícios", "Mapeamento de relações causa e efeito"]),
        ("Revisão e Autoavaliação", ["Revisão das anotações acumuladas", "Preparação para o Mini Seminário"]),
        ("Consolidação e Síntese", ["Construção de mapa mental ou síntese final", "Fixação dos pontos de dúvida"])
    ]

    for i in range(days_count):
        stage_idx = i % len(stages)
        stage_title, default_tasks = stages[stage_idx]
        sample_days.append({
            "day_number": i + 1,
            "topic": f"Dia {i+1}: {stage_title} em {topic_title}",
            "tasks": [
                f"{default_tasks[0]} ({int(daily_minutes)*0.6:.0f} min)",
                f"{default_tasks[1]} ({int(daily_minutes)*0.4:.0f} min)"
            ],
            "estimated_minutes": int(daily_minutes)
        })

    return {
        "title": f"Plano de Estudos — {topic_title}",
        "overview": f"Plano estruturado para o nível {level or 'Iniciante'} com foco em '{goal or 'domínio do conteúdo'}', distribuído em {days_count} sessões de {daily_minutes} minutos.",
        "total_days": days_count,
        "daily_minutes": int(daily_minutes),
        "days": sample_days
    }, True


def generate_mini_seminar(topic_title, topic_type, file_text, api_key=None):
    """
    Gera um mini seminário interativo com perguntas sobre o conteúdo para testar compreensão.
    """
    client = get_gemini_client(api_key)
    is_file_mode = (topic_type == 'file')

    prompt = f"""
Você é o avaliador pedagógico do StudyIA.
Crie um Mini Seminário interativo com 4 perguntas desafiadoras para verificar o aprendizado do usuário sobre: '{topic_title}'.
Modo: {'ESTUDO EXCLUSIVO DE ARQUIVO (Perguntas APENAS sobre o texto fornecido)' if is_file_mode else 'PESQUISA DE ASSUNTO GERAL'}.

{f'Texto do Arquivo:\n{file_text[:20000]}' if is_file_mode else ''}

Não use emojis em nenhum texto do seminário.
Responda OBRIGATORIAMENTE em formato JSON válido:
{{
  "title": "Mini Seminário: {topic_title}",
  "instructions": "Responda às questões com suas próprias palavras ou selecione a alternativa adequada.",
  "questions": [
    {{
      "id": 1,
      "type": "multiple_choice",
      "question": "Texto da pergunta 1?",
      "options": ["A) ...", "B) ...", "C) ...", "D) ..."],
      "correct_answer": "A) ...",
      "explanation": "Por que esta é a resposta correta e explicação conceitual."
    }},
    {{
      "id": 2,
      "type": "essay",
      "question": "Pergunta discursiva para reflexão...",
      "key_points": ["Pontos obrigatórios esperados na resposta"]
    }}
  ]
}}
Retorne APENAS o JSON puro.
"""

    if client:
        for model_name in ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash']:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt
                )
                if response and response.text:
                    cleaned = clean_json_response(response.text)
                    seminar_data = json.loads(cleaned)
                    return seminar_data, False
            except Exception as e:
                print(f"Tentativa de gerar seminário com {model_name} falhou: {e}")

    # Fallback estruturado de alta fidelidade
    return {
        "title": f"Mini Seminário: Compreensão sobre {topic_title}",
        "instructions": "Responda a cada questão abaixo para testar seu domínio sobre os pontos principais.",
        "questions": [
            {
                "id": 1,
                "type": "multiple_choice",
                "question": f"Qual é o principal objetivo ou conceito central ao estudar '{topic_title}'?",
                "options": [
                    f"A) Compreender os princípios fundamentais e aplicar na resolução de problemas reais de {topic_title}.",
                    f"B) Memorizar apenas datas e termos sem necessidade de aplicação prática.",
                    f"C) Substituir completamente o julgamento humano sem validação.",
                    f"D) Ignorar as restrições e requisitos do contexto."
                ],
                "correct_answer": f"A) Compreender os princípios fundamentais e aplicar na resolução de problemas reais de {topic_title}.",
                "explanation": f"O estudo efetivo de {topic_title} exige compreensão conceitual conectada à aplicação prática."
            },
            {
                "id": 2,
                "type": "multiple_choice",
                "question": f"No contexto de {topic_title}, qual abordagem favorece uma aprendizagem autorregulada?",
                "options": [
                    "A) Estudar aleatoriamente sem cronograma ou metas claras.",
                    "B) Estabelecer metas definidas, distribuir o tempo em sessões contínuas e autoavaliar-se periodicamente.",
                    "C) Acumular todo o conteúdo para a véspera de prazos.",
                    "D) Não anotar dúvidas nem revisar pontos fracos."
                ],
                "correct_answer": "B) Estabelecer metas definidas, distribuir o tempo em sessões contínuas e autoavaliar-se periodicamente.",
                "explanation": "A gestão ativa do tempo e a avaliação contínua são os pilares da aprendizagem autorregulada."
            },
            {
                "id": 3,
                "type": "essay",
                "question": f"Explique com suas palavras os principais desafios e benefícios encontrados no estudo de {topic_title}.",
                "key_points": [
                    "Identificação dos desafios de organização ou complexidade do tema",
                    "Benefícios para a vida acadêmica, profissional ou pessoal",
                    "Estratégia adotada para superação das dificuldades"
                ]
            }
        ]
    }, True


def evaluate_mini_seminar(topic_title, topic_type, file_text, questions, user_answers, api_key=None):
    """
    Avalia as respostas do usuário no mini seminário e devolve nota, pontos fortes e recomendações.
    """
    client = get_gemini_client(api_key)

    prompt = f"""
Você é o avaliador pedagógico do StudyIA.
Avalie o desempenho do estudante no Mini Seminário sobre: '{topic_title}'.

Perguntas do Seminário:
{json.dumps(questions, indent=2, ensure_ascii=False)}

Respostas fornecidas pelo Estudante:
{json.dumps(user_answers, indent=2, ensure_ascii=False)}

Gere um retorno construtivo e motivador em formato JSON, sem emojis em nenhum texto:
{{
  "score": 85,
  "summary": "Excelente compreensão geral dos conceitos fundamentais...",
  "feedback_items": [
    {{
      "question_id": 1,
      "status": "correct",
      "feedback": "Acertou! Comentário detalhado..."
    }},
    {{
      "question_id": 2,
      "status": "partial",
      "feedback": "Boa resposta, mas faltou aprofundar..."
    }}
  ],
  "strengths": ["Boa articulação de ideias", "Compreensão da estrutura básica"],
  "topics_to_review": ["Revisitar o tópico X para consolidar a fixação"]
}}
Retorne APENAS o JSON puro.
"""

    if client:
        for model_name in ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash']:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt
                )
                if response and response.text:
                    cleaned = clean_json_response(response.text)
                    return json.loads(cleaned), False
            except Exception as e:
                print(f"Tentativa de avaliar seminário com {model_name} falhou: {e}")

    # Fallback inteligente de correção
    total_q = len(questions)
    correct_count = 0
    feedback_items = []

    for q in questions:
        qid = str(q.get('id'))
        u_ans = user_answers.get(qid, "").strip()

        if q.get('type') == 'multiple_choice':
            expected = q.get('correct_answer', "")
            if u_ans and (u_ans[:2].upper() == expected[:2].upper() or u_ans in expected):
                correct_count += 1
                feedback_items.append({
                    "question_id": qid,
                    "status": "correct",
                    "feedback": f"Parabéns! Resposta correta. {q.get('explanation', '')}"
                })
            else:
                feedback_items.append({
                    "question_id": qid,
                    "status": "incorrect",
                    "feedback": f"A resposta esperada era: {expected}. Dica: {q.get('explanation', '')}"
                })
        else:
            # Pergunta discursiva
            if len(u_ans) > 25:
                correct_count += 0.85
                feedback_items.append({
                    "question_id": qid,
                    "status": "correct",
                    "feedback": "Excelente reflexão discursiva! Você abordou os pontos essenciais com clareza."
                })
            elif len(u_ans) > 5:
                correct_count += 0.5
                feedback_items.append({
                    "question_id": qid,
                    "status": "partial",
                    "feedback": "Resposta válida, mas breve. Recomenda-se fundamentar com mais detalhes e exemplos."
                })
            else:
                feedback_items.append({
                    "question_id": qid,
                    "status": "incorrect",
                    "feedback": "Resposta em branco ou muito curta. Procure exercitar a escrita sobre o tema."
                })

    final_score = round(min(100.0, (correct_count / max(1, total_q)) * 100), 1)

    return {
        "score": final_score,
        "summary": f"Você atingiu uma pontuação de {final_score}%. Demonstrou engajamento e compreensão dos conceitos centrais de {topic_title}.",
        "feedback_items": feedback_items,
        "strengths": [
            "Participação ativa na autoavaliação",
            "Capacidade de síntese conceitual"
        ],
        "topics_to_review": [
            f"Revisar o plano de estudo e focar nos pontos assinalados com atenção."
        ]
    }, True


# ====================================================================
# CONTEÚDO DE LEITURA DE CADA TAREFA DO PLANO (docs/features/03)
# ====================================================================

# Estrutura fixa (decisão 11): títulos sempre iguais, nesta ordem, para a tela
# poder estilizar cada seção.
TASK_CONTENT_SECTIONS = (
    "Introdução",
    "Explicação em tópicos",
    "Exemplo prático",
    "Resumo em pontos",
    "Para refletir",
    "Para se aprofundar",
)

# Tamanho (decisão 6), a calibrar com testes reais: palavras = minutos da tarefa
# x fator, com piso e teto de qualidade. Com ~150 palavras/min de leitura de
# estudo, uma tarefa de 30 min rende ~900 palavras (~6 min de leitura).
TASK_WORDS_PER_MINUTE = 30
TASK_WORDS_FLOOR = 450
TASK_WORDS_CEIL = 1500
READING_WORDS_PER_MINUTE = 150

# Plano de arquivo (decisão 7): o mesmo limite de caracteres do plano.
TASK_FILE_TEXT_LIMIT = 20000

# Continuidade (decisão 14): resumos das leituras concluídas que entram no prompt.
TASK_PREVIOUS_MAX_ITEMS = 4
TASK_PREVIOUS_MAX_CHARS_EACH = 700

# Tempo limite: cada tentativa tem até 35 s e nenhuma tentativa nova começa
# depois de 60 s. Pior caso ~95 s, abaixo do --timeout 120 do gunicorn (Procfile).
TASK_AI_TIMEOUT_MS = 35000
TASK_AI_DEADLINE_SECONDS = 60

TASK_LEVEL_GUIDE = {
    "Iniciante": (
        "Linguagem simples e direta. Defina cada termo técnico na primeira vez em que aparecer. "
        "Use exemplos do cotidiano e não pressuponha conhecimento prévio além do que já foi lido neste plano."
    ),
    "Intermediário": (
        "Pressuponha a base do assunto. Use a terminologia correta, explique relações de causa e efeito "
        "e compare conceitos próximos. Exemplos mais completos, com etapas."
    ),
    "Avançado": (
        "Linguagem técnica e precisa. Aprofunde mecanismos, exceções, limitações e nuances. "
        "Exemplos e casos que exijam análise, sem explicar o básico."
    ),
}

_EMOJI_RE = re.compile('[\U0001F000-\U0001FFFF☀-➿⬀-⯿️‍]')
_MD_LINK_RE = re.compile(r'\[([^\]]*)\]\((?:https?://|www\.)[^)]*\)', re.IGNORECASE)
_URL_RE = re.compile(r'(?:https?://|www\.)\S+', re.IGNORECASE)
_TASK_MINUTES_RE = re.compile(r'\((\d+)\s*min\)', re.IGNORECASE)


def estimate_task_minutes(task_text, day_minutes=None, daily_minutes=None, tasks_in_day=1):
    """Minutos de uma tarefa (as tarefas do plano são strings, sem campo de minutos).
    1) o "(N min)" escrito no texto; 2) minutos do dia / tarefas do dia;
    3) minutos diários do plano / tarefas do dia."""
    match = _TASK_MINUTES_RE.search(str(task_text or ''))
    if match and int(match.group(1)) > 0:
        return int(match.group(1))
    try:
        base = int(day_minutes or daily_minutes or 30)
    except (TypeError, ValueError):
        base = 30
    return max(1, round(base / max(1, int(tasks_in_day or 1))))


def task_target_words(task_minutes):
    return max(TASK_WORDS_FLOOR, min(TASK_WORDS_CEIL, int(task_minutes) * TASK_WORDS_PER_MINUTE))


def reading_minutes(markdown_text):
    """Tempo estimado de leitura de um conteúdo, em minutos (mínimo 1)."""
    words = len(re.findall(r'\w+', markdown_text or ''))
    return max(1, round(words / READING_WORDS_PER_MINUTE))


def extract_task_section(markdown_text, title):
    """Texto de uma seção "## {title}" do conteúdo (até o próximo "## ")."""
    pattern = re.compile(r'^##\s+' + re.escape(title) + r'\s*$(.*?)(?=^##\s|\Z)', re.MULTILINE | re.DOTALL)
    match = pattern.search(markdown_text or '')
    return match.group(1).strip() if match else ''


def clean_task_content(text):
    """Normaliza a resposta da IA: tira a cerca de código, o título de nível 1,
    emojis, links e URLs; padroniza os títulos das 6 seções."""
    text = (text or '').strip()
    fenced = re.match(r'^```(?:markdown|md)?\s*\n([\s\S]*?)\n```\s*$', text)
    if fenced:
        text = fenced.group(1).strip()
    text = _EMOJI_RE.sub('', text)
    text = _MD_LINK_RE.sub(r'\1', text)
    text = _URL_RE.sub('', text)

    lines = []
    for line in text.split('\n'):
        stripped = line.strip()
        if re.match(r'^#\s', stripped):
            continue  # título de nível 1: a tela já mostra o título da tarefa
        heading = re.match(r'^#{2,3}\s*(.+?)\s*:?\s*$', stripped)
        if heading:
            name = heading.group(1).strip().strip('*').strip()
            for title in TASK_CONTENT_SECTIONS:
                # aceita "## Introdução: o que é..." e normaliza para "## Introdução"
                if name.lower().startswith(title.lower()):
                    line = f"## {title}"
                    break
        lines.append(line.rstrip())
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


def validate_task_content(text, target_words):
    """As 6 seções, nesta ordem, e um tamanho mínimo (40% do alvo)."""
    position = -1
    for title in TASK_CONTENT_SECTIONS:
        match = re.search(r'^##\s+' + re.escape(title) + r'\s*$', text[position + 1:], re.MULTILINE)
        if not match:
            return False
        position = position + 1 + match.start()
    return len(re.findall(r'\w+', text)) >= target_words * 0.4


def _previous_summaries_block(previous):
    """previous: lista de {"task": texto, "summary": "Resumo em pontos"} em ordem do plano."""
    items = [p for p in (previous or []) if (p.get('summary') or '').strip()][-TASK_PREVIOUS_MAX_ITEMS:]
    if not items:
        return ("Esta é a primeira leitura deste plano (ou as anteriores ainda não têm resumo): "
                "parta do começo, no nível indicado.")
    parts = [
        "O estudante já concluiu estas leituras deste plano (da mais antiga para a mais recente). "
        "Continue a partir delas: não repita o que já foi explicado; se precisar de um conceito anterior, "
        "retome em uma frase e avance."
    ]
    for p in items:
        summary = p['summary'].strip()
        if len(summary) > TASK_PREVIOUS_MAX_CHARS_EACH:
            summary = summary[:TASK_PREVIOUS_MAX_CHARS_EACH].rsplit(' ', 1)[0] + '…'
        parts.append(f"- Tarefa concluída: {p.get('task', '')}\n  Resumo:\n" +
                     '\n'.join('  ' + line for line in summary.split('\n')))
    return '\n'.join(parts)


def build_task_content_prompt(topic_title, topic_type, file_text, goal, level, day_topic,
                              task_text, task_minutes, daily_minutes, previous=None):
    """Monta o prompt do conteúdo de uma tarefa (testável sem chamar a IA)."""
    target = task_target_words(task_minutes)
    level = level if level in TASK_LEVEL_GUIDE else 'Iniciante'
    is_file_mode = (topic_type == 'file')

    file_block = ''
    if is_file_mode:
        file_block = (
            "\nMODO ARQUIVO (OBRIGATÓRIO)\n"
            "Use EXCLUSIVAMENTE as informações do documento abaixo. Não acrescente fatos, dados, datas, "
            "nomes ou exemplos que não estejam no documento.\n"
            "Se o documento não cobrir o assunto desta tarefa, escreva na Introdução: "
            "\"O material enviado não aborda este ponto\" e trabalhe com o que o documento traz de mais próximo.\n"
            "No Exemplo prático, use um caso presente no documento; se não houver, mostre como aplicar o que "
            "o documento diz, sem inventar dados.\n"
            "Em Para se aprofundar, os termos de busca devem sair do documento, e o primeiro tipo de fonte é "
            "\"o próprio material enviado\".\n"
            f"--- CONTEÚDO DO ARQUIVO ---\n{(file_text or '')[:TASK_FILE_TEXT_LIMIT]}\n--- FIM DO ARQUIVO ---\n"
        )

    sections = (
        "## Introdução\n"
        "O que é o assunto desta tarefa e por que ele importa (1 ou 2 parágrafos).\n"
        "## Explicação em tópicos\n"
        "A explicação principal, dividida em tópicos (subtítulos ### ou lista com o termo em negrito no início).\n"
        "## Exemplo prático\n"
        "Um exemplo concreto, desenvolvido passo a passo, adequado ao nível.\n"
        "## Resumo em pontos\n"
        "De 4 a 6 itens curtos, em lista, com as ideias-chave desta leitura.\n"
        "## Para refletir\n"
        "1 ou 2 perguntas abertas, em lista, para o estudante pensar. Não dê as respostas.\n"
        "## Para se aprofundar\n"
        "Duas listas, nesta ordem:\n"
        "**Termos de busca:** 3 a 5 termos ou expressões para pesquisar.\n"
        "**Tipos de fonte confiáveis:** 2 ou 3 tipos de fonte, descritos de forma genérica "
        "(ex.: \"livros didáticos de biologia do ensino médio\", \"materiais didáticos de universidades públicas\")."
    )

    return f"""Você é o tutor do StudyIA preparando o MATERIAL DE LEITURA de UMA tarefa de um plano de estudos.

CONTEXTO
- Assunto do estudo: {topic_title}
- Objetivo do estudante: {goal or 'Compreensão geral'}
- Nível: {level}
- Tema desta sessão de estudo: {day_topic}
- Tarefa: {task_text}
- Tempo reservado para esta tarefa: cerca de {task_minutes} minutos, dentro de uma sessão diária de {daily_minutes} minutos.

NÍVEL {level.upper()}
{TASK_LEVEL_GUIDE[level]}

TAMANHO
Escreva cerca de {target} palavras no total (entre {int(target * 0.85)} e {int(target * 1.15)}). O texto deve caber no tempo da tarefa, com folga para releitura e anotações, sem sacrificar a clareza: os conceitos essenciais precisam ficar completos.

CONTINUIDADE
{_previous_summaries_block(previous)}
{file_block}
ESTRUTURA OBRIGATÓRIA
Markdown com exatamente estes 6 títulos de nível 2, nesta ordem e escritos exatamente assim:
{sections}

REGRAS
- Não escreva título de nível 1 (#): a tela já mostra o título da tarefa.
- Não use emojis.
- Não inclua links, URLs ou endereços de sites. Não cite títulos de livros, nomes de autores, obras, sites ou instituições específicas como referência.
- Não use HTML.
- Não escreva "Dia N" nem "Sessão N".
- Não inclua exercícios com gabarito nem perguntas para responder fora da seção "Para refletir".
- Escreva em português do Brasil.
- Responda somente com o Markdown do material, sem comentários antes ou depois.
"""


def _best_file_excerpt(file_text, query, size=700):
    """Trecho do documento com mais palavras em comum com a tarefa (fallback do modo arquivo)."""
    text = re.sub(r'\s+', ' ', file_text or '').strip()
    if not text:
        return ''
    words = {w.lower() for w in re.findall(r'\w{4,}', query or '')}
    best, best_score = text[:size], -1
    step = max(1, size // 2)
    for start in range(0, max(1, len(text) - size // 2), step):
        chunk = text[start:start + size]
        score = sum(1 for w in re.findall(r'\w{4,}', chunk.lower()) if w in words)
        if score > best_score:
            best, best_score = chunk, score
    return best.strip()


def _task_content_fallback(topic_title, topic_type, file_text, level, day_topic, task_text):
    """Conteúdo de demonstração no mesmo formato (6 seções), sem emojis e sem links."""
    task = str(task_text or '').strip()
    if topic_type == 'file':
        excerpt = _best_file_excerpt(file_text, f"{task} {day_topic}")
        sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', excerpt) if len(s.strip()) > 20][:3]
        terms = []
        for w in re.findall(r'\w{5,}', excerpt):
            if w.lower() not in [t.lower() for t in terms]:
                terms.append(w)
            if len(terms) == 4:
                break
        quote = '\n'.join(f"> {line}" for line in (excerpt or 'O documento enviado não tem texto legível.').split('\n'))
        return (
            "## Introdução\n"
            f"Esta leitura trata da tarefa **{task}**, dentro do tema **{day_topic}**. "
            "Abaixo está o trecho do material enviado com mais relação com a tarefa.\n\n"
            "## Explicação em tópicos\n"
            "**Trecho do material relacionado a esta tarefa:**\n\n"
            f"{quote}\n\n"
            "## Exemplo prático\n"
            "Releia o trecho acima e localize, no próprio material, uma situação ou caso que ilustre a tarefa.\n\n"
            "## Resumo em pontos\n"
            + ('\n'.join(f"- {s}" for s in sentences) or "- Releia o trecho destacado acima.") + "\n\n"
            "## Para refletir\n"
            f"- Como o trecho acima se relaciona com o tema \"{day_topic}\"?\n\n"
            "## Para se aprofundar\n"
            "**Termos de busca:**\n"
            + ('\n'.join(f"- {t}" for t in terms) or f"- {task}") + "\n\n"
            "**Tipos de fonte confiáveis:**\n"
            "- O próprio material enviado, nas seções vizinhas a este trecho\n"
        )

    return (
        "## Introdução\n"
        f"Esta leitura faz parte do estudo de **{topic_title}** e trata da tarefa **{task}**, "
        f"dentro do tema **{day_topic}**. Entender este ponto ajuda a ligar os conceitos da sessão "
        "e a avançar para as próximas leituras do plano com mais segurança.\n\n"
        "## Explicação em tópicos\n"
        f"- **Conceito central:** identifique a ideia principal de *{day_topic}* e os termos que a definem.\n"
        "- **Como funciona:** descreva as etapas ou relações entre as partes, na ordem em que acontecem.\n"
        f"- **Por que importa:** relacione o conceito com os objetivos do estudo de {topic_title}.\n"
        "- **Erros comuns:** anote as confusões frequentes entre termos parecidos.\n\n"
        "## Exemplo prático\n"
        f"Escolha uma situação do cotidiano ligada a {topic_title} e explique-a, passo a passo, "
        "usando os termos da explicação acima.\n\n"
        "## Resumo em pontos\n"
        f"- O tema da sessão é {day_topic}.\n"
        "- O conceito central se entende pelas suas partes e pelas relações entre elas.\n"
        "- Aplicar o conceito num exemplo concreto fixa o aprendizado.\n"
        "- Os termos parecidos merecem atenção especial.\n\n"
        "## Para refletir\n"
        f"- Como você explicaria {day_topic} para alguém que nunca estudou {topic_title}?\n\n"
        "## Para se aprofundar\n"
        "**Termos de busca:**\n"
        f"- {topic_title}\n"
        f"- {day_topic}\n"
        f"- {topic_title} exemplos\n\n"
        "**Tipos de fonte confiáveis:**\n"
        f"- Livros didáticos de {topic_title} do seu nível\n"
        "- Materiais didáticos de universidades públicas\n"
    )


def generate_task_content(topic_title, topic_type, file_text, goal, level, day_topic, task_text,
                          task_minutes, daily_minutes, previous=None, api_key=None):
    """Gera o material de leitura de uma tarefa. Devolve (markdown, is_simulated)."""
    import time

    prompt = build_task_content_prompt(
        topic_title, topic_type, file_text, goal, level, day_topic,
        task_text, task_minutes, daily_minutes, previous
    )
    target = task_target_words(task_minutes)
    client = get_gemini_client(api_key, timeout_ms=TASK_AI_TIMEOUT_MS)

    if client:
        started = time.monotonic()
        for model_name in ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash']:
            if time.monotonic() - started > TASK_AI_DEADLINE_SECONDS:
                print("Conteúdo da tarefa: tempo esgotado antes de tentar outro modelo")
                break
            try:
                response = client.models.generate_content(model=model_name, contents=prompt)
                if response and response.text:
                    content = clean_task_content(response.text)
                    if validate_task_content(content, target):
                        return content, False
                    print(f"Conteúdo da tarefa com {model_name} fora da estrutura fixa; tentando outro modelo")
            except Exception as e:
                print(f"Tentativa de gerar conteúdo da tarefa com {model_name} falhou: {e}")

    return _task_content_fallback(topic_title, topic_type, file_text, level, day_topic, task_text), True
