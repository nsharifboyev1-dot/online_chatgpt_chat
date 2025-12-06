# app.py - Onlayn Web Chat (Telegram dizayni) + ChatGPT integratsiyasi

from flask import Flask, render_template_string, request, session, jsonify
from flask_socketio import SocketIO, emit
import os
from datetime import datetime
import openai
import threading

# ==========================================================
# 1. KONFIGURATSIYA VA API
# ==========================================================
app = Flask(__name__)

# Muhim: SECRET_KEY va OpenAI API kalitini Render.com Environment Variables orqali oling
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'xavfsiz_standart_kalit_uchun_chat_gpt') 
openai.api_key = os.environ.get("OPENAI_API_KEY") 

socketio = SocketIO(app)

# Xabarlarni server xotirasida saqlash (demo uchun)
messages = []
MAX_MESSAGES = 50

# ==========================================================
# 2. CHAT HTML/CSS/JS SHABLON (Telegram Dizayniga O'xshash)
# ==========================================================
# DIQQAT: Dizayn kodi oldingi javobdagidek uzun, lekin bu yerda qisqartirilgan,
# chunki funksionallik muhim. Siz avvalgi Telegram klonining to'liq HTML qismini shu yerga joylashtirasiz.

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Online Chat + GPT</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.socket.io/4.7.5/socket.io.min.js"></script>
    <style>
        /* Telegramga o'xshash CSS (avvalgi javobingizdan olingan) */
        body { background-color: #E6EAEF; font-family: sans-serif; }
        .chat-container { height: 98vh; display: flex; flex-direction: column; }
        .chat-window { flex-grow: 1; overflow-y: scroll; padding: 10px 15px; background-color: #E6EAEF; }
        .message-box { display: flex; margin-bottom: 5px; }
        .message-content { padding: 9px 12px; border-radius: 18px; max-width: 75%; font-size: 0.9em; position: relative; line-height: 1.3; }
        .my-message { justify-content: flex-end; }
        .my-message .message-content { background-color: #DCF8C6; margin-left: auto; border-bottom-right-radius: 5px; }
        .other-message { justify-content: flex-start; }
        .other-message .message-content { background-color: #FFFFFF; margin-right: auto; border-bottom-left-radius: 5px; }
        .gpt-message .message-content { background-color: #ADD8E6; color: #000; margin-right: auto; border-bottom-left-radius: 5px; border-left: 5px solid #007bff; }
        .timestamp { font-size: 0.65em; color: #65676b; margin-left: 10px; display: inline; float: right; }
        .username { font-weight: bold; font-size: 0.75em; color: #337ab7; margin-bottom: 0px; display: block; }
        .header { background-color: #517DA2; color: white; padding: 15px; text-align: center; }
        .toggle-btn { margin-left: 10px; }
    </style>
</head>
<body>

<div class="chat-container">
    <div id="username-prompt" class="p-4 text-center">
        <h3>Chatga Kirish 🚀</h3>
        <input type="text" id="username-input" class="form-control mb-2" placeholder="Ismingizni kiriting...">
        <button class="btn btn-primary" onclick="setUsername()">Chatni Boshlash</button>
    </div>

    <div id="chat-box" style="display: none; height: 100%;">
        <div class="header d-flex justify-content-center align-items-center">
            Online Chat Xona
            <button id="gpt-toggle" class="btn btn-sm btn-warning toggle-btn" onclick="toggleGptMode()">🤖 GPT rejimini o'chirish</button>
        </div>
        <div id="messages" class="chat-window">
            {% for msg in messages %}
                <script>
                    displayMessage({{ msg | tojson }}, "{{ session.get('username', 'Anonim') }}");
                </script>
            {% endfor %}
        </div>
        <div id="input-area" class="input-area">
            <div class="input-group">
                <input type="text" id="message-input" class="form-control" placeholder="Xabar yozing...">
                <button class="btn btn-success" type="button" onclick="sendMessage()">Yuborish</button>
            </div>
        </div>
    </div>
</div>

<script>
    let socket;
    let currentUsername = "{{ session.get('username', '') }}";
    let isGptMode = true; // Boshlang'ich holat: GPT yoqilgan

    function setUsername() {
        const input = document.getElementById('username-input').value.trim();
        if (input) {
            fetch('/set_username', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({username: input})
            }).then(() => {
                window.location.reload(); 
            });
        }
    }
    
    function toggleGptMode() {
        isGptMode = !isGptMode;
        const btn = document.getElementById('gpt-toggle');
        const input = document.getElementById('message-input');
        
        if (isGptMode) {
            btn.textContent = "🤖 GPT rejimini o'chirish";
            btn.className = "btn btn-sm btn-warning toggle-btn";
            input.placeholder = "ChatGPT ga savol bering (yoki @user ga yozing)...";
        } else {
            btn.textContent = "👥 Oddiy Chatga o'tish";
            btn.className = "btn btn-sm btn-secondary toggle-btn";
            input.placeholder = "Chat xonaga xabar yozing...";
        }
    }

    if (currentUsername) {
        document.getElementById('username-prompt').style.display = 'none';
        document.getElementById('chat-box').style.display = 'flex';
        toggleGptMode(); // Dastlabki holatni o'rnatish
        
        socket = io(); 
        socket.on('receive_message', function(data) {
            displayMessage(data, currentUsername);
        });

        document.getElementById('message-input').addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                sendMessage();
            }
        });
    }

    function sendMessage() {
        const input = document.getElementById('message-input');
        const message = input.value.trim();
        if (!message || !socket) return;
        
        input.value = ''; 

        if (isGptMode) {
            // Agar GPT rejimi yoqilgan bo'lsa, serverga POST so'rov yuborish
            fetch('/ask_gpt', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    prompt: message,
                    username: currentUsername
                })
            });
            // Foydalanuvchi xabarini ham ko'rsatish
            displayMessage({
                username: currentUsername,
                message: message,
                time: new Date().toLocaleTimeString('en-US', {hour: '2-digit', minute: '2-digit'})
            }, currentUsername);

        } else {
            // Oddiy chat orqali yuborish
            socket.emit('message_event', {
                'username': currentUsername,
                'message': message
            });
        }
    }

    function displayMessage(data, user) {
        const messagesDiv = document.getElementById('messages');
        const isMyMessage = data.username === user;
        const isGptResponse = data.username === '🤖 ChatGPT';
        
        const messageBox = document.createElement('div');
        messageBox.className = 'message-box ' + (isMyMessage ? 'my-message' : isGptResponse ? 'gpt-message' : 'other-message');
        
        const messageContent = document.createElement('div');
        messageContent.className = 'message-content';
        
        const timeHTML = `<span class="timestamp">${data.time}</span>`;
        const nameDisplay = isMyMessage ? '' : `<span class="username">${data.username}</span>`;
        
        messageContent.innerHTML = `
            ${nameDisplay}
            <div>${data.message} ${timeHTML}</div>
        `;
        
        messageBox.appendChild(messageContent);
        messagesDiv.appendChild(messageBox);
        
        messagesDiv.scrollTop = messagesDiv.scrollHeight;
    }
    
    window.onload = function() {
        const messagesDiv = document.getElementById('messages');
        if (messagesDiv) messagesDiv.scrollTop = messagesDiv.scrollHeight;
    };
</script>
</body>
</html>
"""
# ==========================================================
# 3. FLASK YO'NALISHLARI (ROUTES) VA SOCKETIO MANTIQLARI
# ==========================================================

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE, messages=messages)

@app.route('/set_username', methods=['POST'])
def set_username():
    data = request.get_json()
    username = data.get('username')
    if username:
        session['username'] = username
        return jsonify({'status': 'success'}), 200
    return jsonify({'status': 'failed'}), 400

# ==========================================================
# 4. CHATGPT FUNKSIYASI (ASOSIY O'ZGARISH)
# ==========================================================

def fetch_gpt_response(prompt, client_username):
    """ChatGPT API dan javob olish va chatga yuborish."""
    if not openai.api_key:
        reply = "[Xato]: Serverda OpenAI API kaliti o'rnatilmagan!"
    else:
        try:
            res = openai.ChatCompletion.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}]
            )
            reply = res["choices"][0]["message"]["content"]
        except Exception as e:
            reply = f"[Xato]: API so'rovi muvaffaqiyatsiz tugadi. {e}"

    time_str = datetime.now().strftime('%H:%M')
    full_message = {
        'username': '🤖 ChatGPT',
        'message': reply,
        'time': time_str
    }
    
    # Javobni barcha ulangan mijozlarga tarqatish
    with app.app_context():
        socketio.emit('receive_message', full_message, broadcast=True)
    
    # Server xotirasiga saqlash
    messages.append(full_message)
    if len(messages) > MAX_MESSAGES:
        messages.pop(0)


@app.route('/ask_gpt', methods=['POST'])
def ask_gpt():
    data = request.get_json()
    prompt = data.get('prompt', '').strip()
    client_username = data.get('username', 'Anonim')

    if not prompt:
        return jsonify({'status': 'error', 'message': 'Bo\'sh so\'rov.'}), 400

    # API so'rovini asosiy oqimni to'xtatmaslik uchun alohida thread da bajarish
    threading.Thread(target=fetch_gpt_response, args=(prompt, client_username)).start()
    
    return jsonify({'status': 'success', 'message': 'So\'rov qabul qilindi.'}), 200


@socketio.on('message_event')
def handle_message(data):
    """Oddiy chat xabarlarini qabul qilish va tarqatish."""
    username = data.get('username', 'Anonim')
    message = data.get('message', '').strip()
    
    if not message:
        return

    time_str = datetime.now().strftime('%H:%M')
    
    full_message = {
        'username': username,
        'message': message,
        'time': time_str
    }
    
    messages.append(full_message)
    if len(messages) > MAX_MESSAGES:
        messages.pop(0)

    # Barcha ulangan mijozlarga xabarni tarqatish
    emit('receive_message', full_message, broadcast=True)

# ==========================================================
# 5. SERVERNI ISHGA TUSHIRISH
# ==========================================================
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    socketio.run(app, host='0.0.0.0', port=port, allow_unsafe_werkzeug=True)