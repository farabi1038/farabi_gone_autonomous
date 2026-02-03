/**
 * Chat View Provider - Webview for chatting with agent_Farabi
 */

import * as vscode from 'vscode';
import { agent_FarabiClient } from '../client';

export class ChatViewProvider implements vscode.WebviewViewProvider {
    public static readonly viewType = 'farabi.chat';
    private _view?: vscode.WebviewView;

    constructor(
        private readonly _extensionUri: vscode.Uri,
        private readonly _client: agent_FarabiClient
    ) {}

    public resolveWebviewView(
        webviewView: vscode.WebviewView,
        context: vscode.WebviewViewResolveContext,
        _token: vscode.CancellationToken
    ) {
        this._view = webviewView;

        webviewView.webview.options = {
            enableScripts: true,
            localResourceRoots: [this._extensionUri]
        };

        webviewView.webview.html = this._getHtmlForWebview(webviewView.webview);

        // Handle messages from the webview
        webviewView.webview.onDidReceiveMessage(async data => {
            switch (data.type) {
                case 'sendMessage':
                    await this._handleSendMessage(data.message);
                    break;
                case 'loadHistory':
                    await this._loadHistory();
                    break;
            }
        });

        // Subscribe to events
        this._client.onEvent((event) => {
            if (event.type === 'message.sent' || event.type === 'tool.called') {
                this._view?.webview.postMessage({
                    type: 'event',
                    event
                });
            }
        });
    }

    private async _handleSendMessage(message: string) {
        if (!this._view) return;

        // Show user message immediately
        this._view.webview.postMessage({
            type: 'addMessage',
            message: { role: 'user', content: message }
        });

        // Show typing indicator
        this._view.webview.postMessage({ type: 'typing', show: true });

        try {
            const response = await this._client.chat(message);
            
            this._view.webview.postMessage({
                type: 'addMessage',
                message: { role: 'assistant', content: response }
            });
        } catch (error) {
            this._view.webview.postMessage({
                type: 'error',
                message: `Error: ${error}`
            });
        } finally {
            this._view.webview.postMessage({ type: 'typing', show: false });
        }
    }

    private async _loadHistory() {
        if (!this._view) return;

        try {
            const history = await this._client.getChatHistory();
            this._view.webview.postMessage({
                type: 'history',
                messages: history
            });
        } catch (error) {
            console.error('Failed to load history:', error);
        }
    }

    private _getHtmlForWebview(webview: vscode.Webview): string {
        return `<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        * { box-sizing: border-box; }
        body {
            font-family: var(--vscode-font-family);
            font-size: var(--vscode-font-size);
            padding: 0;
            margin: 0;
            height: 100vh;
            display: flex;
            flex-direction: column;
        }
        #messages {
            flex: 1;
            overflow-y: auto;
            padding: 10px;
        }
        .message {
            margin-bottom: 12px;
            padding: 8px 12px;
            border-radius: 8px;
            max-width: 85%;
        }
        .message.user {
            background: var(--vscode-button-background);
            color: var(--vscode-button-foreground);
            margin-left: auto;
        }
        .message.assistant {
            background: var(--vscode-editor-inactiveSelectionBackground);
        }
        .message pre {
            background: var(--vscode-textCodeBlock-background);
            padding: 8px;
            border-radius: 4px;
            overflow-x: auto;
        }
        .message code {
            font-family: var(--vscode-editor-font-family);
        }
        .typing {
            display: none;
            padding: 10px;
            color: var(--vscode-descriptionForeground);
        }
        .typing.show { display: block; }
        .typing::after {
            content: '...';
            animation: dots 1.5s infinite;
        }
        @keyframes dots {
            0%, 20% { content: '.'; }
            40% { content: '..'; }
            60%, 100% { content: '...'; }
        }
        #input-area {
            padding: 10px;
            border-top: 1px solid var(--vscode-panel-border);
            display: flex;
            gap: 8px;
        }
        #input {
            flex: 1;
            padding: 8px;
            border: 1px solid var(--vscode-input-border);
            background: var(--vscode-input-background);
            color: var(--vscode-input-foreground);
            border-radius: 4px;
            resize: none;
        }
        #send {
            padding: 8px 16px;
            background: var(--vscode-button-background);
            color: var(--vscode-button-foreground);
            border: none;
            border-radius: 4px;
            cursor: pointer;
        }
        #send:hover {
            background: var(--vscode-button-hoverBackground);
        }
        .event-indicator {
            font-size: 0.8em;
            color: var(--vscode-descriptionForeground);
            padding: 4px 8px;
            background: var(--vscode-badge-background);
            border-radius: 4px;
            margin: 4px 0;
        }
    </style>
</head>
<body>
    <div id="messages"></div>
    <div class="typing" id="typing">agent_Farabi is thinking</div>
    <div id="input-area">
        <textarea id="input" rows="2" placeholder="Ask agent_Farabi anything..."></textarea>
        <button id="send">Send</button>
    </div>

    <script>
        const vscode = acquireVsCodeApi();
        const messagesEl = document.getElementById('messages');
        const inputEl = document.getElementById('input');
        const sendBtn = document.getElementById('send');
        const typingEl = document.getElementById('typing');

        // Load history on start
        vscode.postMessage({ type: 'loadHistory' });

        sendBtn.addEventListener('click', sendMessage);
        inputEl.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
            }
        });

        function sendMessage() {
            const message = inputEl.value.trim();
            if (!message) return;
            
            vscode.postMessage({ type: 'sendMessage', message });
            inputEl.value = '';
        }

        function addMessage(msg) {
            const div = document.createElement('div');
            div.className = 'message ' + msg.role;
            div.innerHTML = formatContent(msg.content);
            messagesEl.appendChild(div);
            messagesEl.scrollTop = messagesEl.scrollHeight;
        }

        function formatContent(content) {
            // Simple markdown-like formatting
            return content
                .replace(/\`\`\`(\\w+)?\\n([\\s\\S]*?)\`\`\`/g, '<pre><code>$2</code></pre>')
                .replace(/\`([^\`]+)\`/g, '<code>$1</code>')
                .replace(/\\n/g, '<br>');
        }

        function showEvent(event) {
            const div = document.createElement('div');
            div.className = 'event-indicator';
            div.textContent = '🔧 ' + (event.type === 'tool.called' 
                ? 'Using tool: ' + event.data?.name 
                : event.type);
            messagesEl.appendChild(div);
            messagesEl.scrollTop = messagesEl.scrollHeight;
        }

        window.addEventListener('message', event => {
            const data = event.data;
            switch (data.type) {
                case 'addMessage':
                    addMessage(data.message);
                    break;
                case 'history':
                    messagesEl.innerHTML = '';
                    data.messages.forEach(addMessage);
                    break;
                case 'typing':
                    typingEl.classList.toggle('show', data.show);
                    break;
                case 'event':
                    showEvent(data.event);
                    break;
                case 'error':
                    const errDiv = document.createElement('div');
                    errDiv.className = 'message assistant';
                    errDiv.style.color = 'var(--vscode-errorForeground)';
                    errDiv.textContent = data.message;
                    messagesEl.appendChild(errDiv);
                    break;
            }
        });
    </script>
</body>
</html>`;
    }
}
