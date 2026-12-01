// StudyIA - Frontend Interactivity

document.addEventListener('DOMContentLoaded', () => {
    // Chat Interativo com o Assistente (F03 / F06)
    const chatForm = document.getElementById('chatForm');
    const chatInput = document.getElementById('chatInput');
    const chatMessages = document.getElementById('chatMessages');

    // Markdown → HTML SANITIZADO (B2). Todo Markdown da página passa por aqui:
    // o marked converte e o DOMPurify remove script, on*=, javascript: etc.
    // Sem uma das duas bibliotecas, devolve null e o texto fica escapado como veio.
    function renderMarkdown(raw) {
        if (!window.marked || !window.DOMPurify) return null;
        return DOMPurify.sanitize(marked.parse(raw));
    }

    // Renderização de Markdown para as mensagens pré-existentes e o conteúdo do plano
    const rawBubbles = document.querySelectorAll('.markdown-content');
    rawBubbles.forEach(b => {
        const raw = b.getAttribute('data-raw');
        const html = raw ? renderMarkdown(raw) : null;
        if (html !== null) {
            b.innerHTML = html;
        }
    });

    if (chatForm && chatInput && chatMessages) {
        // Rola até o final das mensagens
        chatMessages.scrollTop = chatMessages.scrollHeight;

        // Anti-envio-duplo (B4): enquanto a resposta não chega, o botão e o Enter
        // ficam bloqueados. aria-disabled (e não disabled) para o foco não sair do botão.
        const sendBtn = chatForm.querySelector('button[type="submit"]');
        const sendBtnChildren = sendBtn ? Array.from(sendBtn.childNodes) : [];
        const chatStatus = document.getElementById('chatStatus');
        let isSending = false;

        function setSending(sending, announcement) {
            isSending = sending;
            if (sending) {
                chatForm.setAttribute('aria-busy', 'true');
            } else {
                chatForm.removeAttribute('aria-busy');
            }
            if (sendBtn) {
                if (sending) {
                    const spinner = document.createElement('span');
                    spinner.className = 'btn-spinner';
                    spinner.setAttribute('aria-hidden', 'true');
                    const label = document.createElement('span');
                    label.textContent = 'Respondendo…';
                    sendBtn.setAttribute('aria-disabled', 'true');
                    sendBtn.replaceChildren(spinner, label);
                } else {
                    sendBtn.removeAttribute('aria-disabled');
                    sendBtn.replaceChildren(...sendBtnChildren);
                }
            }
            if (chatStatus) chatStatus.textContent = announcement;
        }

        chatForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            if (isSending) return;
            const message = chatInput.value.trim();
            if (!message) return;

            const topicId = chatForm.dataset.topicId;
            setSending(true, 'Pergunta enviada. A IA está respondendo.');
            let failed = false;

            // Insere bolha do usuário imediatamente
            appendBubble(message, 'user');
            chatInput.value = '';
            chatMessages.scrollTop = chatMessages.scrollHeight;

            // Insere indicador de digitação
            const typingBubble = appendBubble('StudyIA está analisando sua pergunta com profundidade conceitual...', 'assistant typing');
            chatMessages.scrollTop = chatMessages.scrollHeight;

            try {
                const response = await fetch(`/topic/${topicId}/message`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ message: message })
                });

                const data = await response.json();
                typingBubble.remove();

                if (data.reply) {
                    appendBubble(data.reply, 'assistant', data.is_simulated);
                } else if (data.error) {
                    failed = true;
                    appendBubble(`Erro: ${data.error}`, 'assistant error');
                }
            } catch (err) {
                failed = true;
                typingBubble.remove();
                appendBubble('Ocorreu um erro ao conectar ao serviço de IA. Tente novamente.', 'assistant error');
            } finally {
                // Sucesso ou erro: o envio volta a funcionar.
                setSending(false, failed ? 'Não foi possível obter a resposta. Tente novamente.' : 'Resposta recebida.');
            }

            chatMessages.scrollTop = chatMessages.scrollHeight;
        });
    }

    function appendBubble(content, type, isSimulated = false) {
        const isUser = type.includes('user');
        const isTyping = type.includes('typing');
        
        const row = document.createElement('div');
        row.className = `message-row ${isUser ? 'user' : 'assistant'}`;

        const avatar = document.createElement('div');
        avatar.className = `avatar-circle ${isUser ? 'user' : 'assistant'}`;
        avatar.innerHTML = isUser ? '👤' : '🤖';

        const wrapper = document.createElement('div');
        wrapper.className = 'message-content-wrapper';

        const now = new Date();
        const timeStr = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;

        const senderHeader = document.createElement('div');
        senderHeader.className = 'message-sender-name';
        senderHeader.innerHTML = `${isUser ? 'Você' : 'StudyIA Tutor'} <span class="message-time">${timeStr}</span>`;

        const bubble = document.createElement('div');
        bubble.className = `chat-bubble ${type}`;

        let formatted = isTyping ? null : renderMarkdown(content);
        if (formatted === null) {
            formatted = escapeHTML(content).replace(/\n/g, '<br>').replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
        }

        if (isSimulated && !isUser && !isTyping) {
            formatted += `<div class="chat-demo-note">Resposta de demonstração: a IA não está disponível no momento.</div>`;
        }

        bubble.innerHTML = formatted;
        wrapper.appendChild(senderHeader);
        wrapper.appendChild(bubble);

        row.appendChild(avatar);
        row.appendChild(wrapper);

        chatMessages.appendChild(row);
        return row;
    }

    function escapeHTML(str) {
        return str.replace(/[&<>'"]/g, 
            tag => ({
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                "'": '&#39;',
                '"': '&quot;'
            }[tag] || tag)
        );
    }

    // O checklist do plano (fetch #2, toggle-task) saiu com a features/03:
    // a tarefa só é concluída pelo "Concluí a leitura" da tela de conteúdo.
});
