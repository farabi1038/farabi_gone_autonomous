/**
 * agent_Farabi Kiro Extension
 * 
 * Integrates agent_Farabi AI agent with Kiro IDE, providing:
 * - Chat interface for agent interaction
 * - Skills management and marketplace
 * - Event-driven automation with webhooks
 * - Memory visualization
 * - MCP-UI rendering
 */

import * as vscode from 'vscode';
import { AgentFarabiClient } from './client';
import { ChatViewProvider } from './views/chat';
import { SkillsTreeProvider } from './views/skills';
import { MemoryTreeProvider } from './views/memory';
import { EventsTreeProvider } from './views/events';

let client: AgentFarabiClient | undefined;
let statusBarItem: vscode.StatusBarItem;

export function activate(context: vscode.ExtensionContext) {
    console.log('agent_Farabi extension activating...');

    // Create status bar item
    statusBarItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 100);
    statusBarItem.text = '$(robot) agent_Farabi';
    statusBarItem.tooltip = 'agent_Farabi AI Agent';
    statusBarItem.command = 'farabi.status';
    statusBarItem.show();
    context.subscriptions.push(statusBarItem);

    // Initialize client
    const config = vscode.workspace.getConfiguration('farabi');
    client = new AgentFarabiClient({
        workspaceDir: config.get('workspaceDir') || '~/.farabi',
        provider: config.get('provider') || 'bedrock',
        model: config.get('model') || 'anthropic.claude-3-5-sonnet-20241022-v2:0',
        sandboxMode: config.get('sandboxMode') ?? true,
        webhookPort: config.get('webhookPort') || 8765,
    });

    // Register view providers
    const chatProvider = new ChatViewProvider(context.extensionUri, client);
    const skillsProvider = new SkillsTreeProvider(client);
    const memoryProvider = new MemoryTreeProvider(client);
    const eventsProvider = new EventsTreeProvider(client);

    context.subscriptions.push(
        vscode.window.registerWebviewViewProvider('farabi.chat', chatProvider),
        vscode.window.registerTreeDataProvider('farabi.skills', skillsProvider),
        vscode.window.registerTreeDataProvider('farabi.memory', memoryProvider),
        vscode.window.registerTreeDataProvider('farabi.events', eventsProvider),
    );

    // Register commands
    context.subscriptions.push(
        vscode.commands.registerCommand('farabi.start', () => startAgent()),
        vscode.commands.registerCommand('farabi.stop', () => stopAgent()),
        vscode.commands.registerCommand('farabi.chat', () => openChat(chatProvider)),
        vscode.commands.registerCommand('farabi.runTask', () => runTask()),
        vscode.commands.registerCommand('farabi.skills', () => showSkills(skillsProvider)),
        vscode.commands.registerCommand('farabi.marketplace', () => openMarketplace()),
        vscode.commands.registerCommand('farabi.webhooks', () => manageWebhooks()),
        vscode.commands.registerCommand('farabi.triggers', () => manageTriggers()),
        vscode.commands.registerCommand('farabi.memory', () => showMemory(memoryProvider)),
        vscode.commands.registerCommand('farabi.status', () => showStatus()),
    );

    // Auto-start if configured
    if (config.get('autoStart')) {
        startAgent();
    }

    // Listen for configuration changes
    context.subscriptions.push(
        vscode.workspace.onDidChangeConfiguration(e => {
            if (e.affectsConfiguration('farabi')) {
                updateConfiguration();
            }
        })
    );

    console.log('agent_Farabi extension activated');
}

export function deactivate() {
    if (client) {
        client.stop();
    }
}

async function startAgent() {
    if (!client) return;

    try {
        await client.start();
        statusBarItem.text = '$(robot) agent_Farabi ✓';
        statusBarItem.backgroundColor = undefined;
        vscode.window.showInformationMessage('agent_Farabi agent started');
    } catch (error) {
        statusBarItem.text = '$(robot) agent_Farabi ✗';
        statusBarItem.backgroundColor = new vscode.ThemeColor('statusBarItem.errorBackground');
        vscode.window.showErrorMessage(`Failed to start agent_Farabi: ${error}`);
    }
}

async function stopAgent() {
    if (!client) return;

    try {
        await client.stop();
        statusBarItem.text = '$(robot) agent_Farabi';
        vscode.window.showInformationMessage('agent_Farabi agent stopped');
    } catch (error) {
        vscode.window.showErrorMessage(`Failed to stop agent_Farabi: ${error}`);
    }
}

function openChat(provider: ChatViewProvider) {
    vscode.commands.executeCommand('farabi.chat.focus');
}

async function runTask() {
    const task = await vscode.window.showInputBox({
        prompt: 'Enter task for agent_Farabi',
        placeHolder: 'e.g., Review this file and suggest improvements',
    });

    if (task && client) {
        try {
            const result = await client.chat(task);
            vscode.window.showInformationMessage('Task completed');
        } catch (error) {
            vscode.window.showErrorMessage(`Task failed: ${error}`);
        }
    }
}

function showSkills(provider: SkillsTreeProvider) {
    provider.refresh();
    vscode.commands.executeCommand('farabi.skills.focus');
}

async function openMarketplace() {
    const panel = vscode.window.createWebviewPanel(
        'farabiMarketplace',
        'agent_Farabi Marketplace',
        vscode.ViewColumn.One,
        { enableScripts: true }
    );

    panel.webview.html = getMarketplaceHtml();

    // Handle messages from webview
    panel.webview.onDidReceiveMessage(async message => {
        if (!client) return;

        switch (message.command) {
            case 'search':
                const results = await client.searchMarketplace(message.query, message.source);
                panel.webview.postMessage({ command: 'searchResults', results });
                break;
            case 'install':
                const success = await client.installSkill(message.skillId);
                panel.webview.postMessage({ command: 'installResult', success, skillId: message.skillId });
                if (success) {
                    vscode.window.showInformationMessage(`Installed skill: ${message.skillId}`);
                }
                break;
        }
    });
}

async function manageWebhooks() {
    if (!client) return;

    const webhooks = await client.listWebhooks();
    const items = webhooks.map(wh => ({
        label: wh.name,
        description: wh.path,
        detail: `Source: ${wh.source_type} | ${wh.enabled ? 'Enabled' : 'Disabled'}`,
        webhook: wh,
    }));

    items.push({ label: '$(add) Create New Webhook', description: '', detail: '', webhook: null });

    const selected = await vscode.window.showQuickPick(items, {
        placeHolder: 'Select a webhook to manage',
    });

    if (selected) {
        if (!selected.webhook) {
            // Create new webhook
            const name = await vscode.window.showInputBox({ prompt: 'Webhook name' });
            const path = await vscode.window.showInputBox({ prompt: 'Webhook path (e.g., /webhooks/github)' });
            const source = await vscode.window.showQuickPick(
                ['github', 'gitlab', 'slack', 'stripe', 'custom'],
                { placeHolder: 'Select source type' }
            );

            if (name && path && source) {
                await client.createWebhook(name, path, source);
                vscode.window.showInformationMessage(`Created webhook: ${name}`);
            }
        } else {
            // Manage existing webhook
            const action = await vscode.window.showQuickPick(
                ['View URL', 'Toggle Enable/Disable', 'Delete'],
                { placeHolder: `Manage ${selected.webhook.name}` }
            );

            if (action === 'View URL') {
                const url = await client.getWebhookUrl(selected.webhook.id);
                vscode.window.showInformationMessage(`Webhook URL: ${url}`);
            } else if (action === 'Toggle Enable/Disable') {
                await client.toggleWebhook(selected.webhook.id);
                vscode.window.showInformationMessage(`Toggled webhook: ${selected.webhook.name}`);
            } else if (action === 'Delete') {
                await client.deleteWebhook(selected.webhook.id);
                vscode.window.showInformationMessage(`Deleted webhook: ${selected.webhook.name}`);
            }
        }
    }
}

async function manageTriggers() {
    if (!client) return;

    const triggers = await client.listTriggers();
    const items = triggers.map(t => ({
        label: t.name,
        description: t.description,
        detail: `Events: ${t.event_types.join(', ')} | ${t.enabled ? 'Enabled' : 'Disabled'}`,
        trigger: t,
    }));

    items.push({ label: '$(add) Create New Trigger', description: '', detail: '', trigger: null });

    const selected = await vscode.window.showQuickPick(items, {
        placeHolder: 'Select a trigger to manage',
    });

    if (selected) {
        if (!selected.trigger) {
            // Create new trigger
            const name = await vscode.window.showInputBox({ prompt: 'Trigger name' });
            const eventType = await vscode.window.showQuickPick(
                ['message.received', 'webhook.received', 'file.modified', 'tool.completed'],
                { placeHolder: 'Select event type' }
            );
            const action = await vscode.window.showInputBox({ 
                prompt: 'Action prompt (what should the agent do?)' 
            });

            if (name && eventType && action) {
                await client.createTrigger(name, [eventType], action);
                vscode.window.showInformationMessage(`Created trigger: ${name}`);
            }
        } else {
            // Manage existing trigger
            const action = await vscode.window.showQuickPick(
                ['View Details', 'Toggle Enable/Disable', 'Delete'],
                { placeHolder: `Manage ${selected.trigger.name}` }
            );

            if (action === 'Toggle Enable/Disable') {
                await client.toggleTrigger(selected.trigger.id);
                vscode.window.showInformationMessage(`Toggled trigger: ${selected.trigger.name}`);
            } else if (action === 'Delete') {
                await client.deleteTrigger(selected.trigger.id);
                vscode.window.showInformationMessage(`Deleted trigger: ${selected.trigger.name}`);
            }
        }
    }
}

function showMemory(provider: MemoryTreeProvider) {
    provider.refresh();
    vscode.commands.executeCommand('farabi.memory.focus');
}

async function showStatus() {
    if (!client) {
        vscode.window.showInformationMessage('agent_Farabi client not initialized');
        return;
    }

    const status = await client.getStatus();
    const message = `
agent_Farabi Status:
- Running: ${status.running ? 'Yes' : 'No'}
- Provider: ${status.provider}
- Model: ${status.model}
- Skills: ${status.skillCount} enabled
- Memory: ${status.memoryCount} items
- Webhooks: ${status.webhookCount} active
- Triggers: ${status.triggerCount} active
    `.trim();

    vscode.window.showInformationMessage(message, { modal: true });
}

function updateConfiguration() {
    const config = vscode.workspace.getConfiguration('farabi');
    if (client) {
        client.updateConfig({
            provider: config.get('provider') || 'bedrock',
            model: config.get('model') || 'anthropic.claude-3-5-sonnet-20241022-v2:0',
            sandboxMode: config.get('sandboxMode') ?? true,
        });
    }
}

function getMarketplaceHtml(): string {
    return `
<!DOCTYPE html>
<html>
<head>
    <style>
        body { font-family: var(--vscode-font-family); padding: 20px; }
        .search-box { width: 100%; padding: 10px; margin-bottom: 20px; }
        .source-tabs { display: flex; gap: 10px; margin-bottom: 20px; }
        .source-tab { padding: 8px 16px; cursor: pointer; border: 1px solid var(--vscode-button-border); }
        .source-tab.active { background: var(--vscode-button-background); color: var(--vscode-button-foreground); }
        .skill-card { border: 1px solid var(--vscode-panel-border); padding: 15px; margin-bottom: 10px; }
        .skill-name { font-weight: bold; font-size: 1.1em; }
        .skill-meta { color: var(--vscode-descriptionForeground); font-size: 0.9em; }
        .install-btn { background: var(--vscode-button-background); color: var(--vscode-button-foreground); 
                       border: none; padding: 6px 12px; cursor: pointer; }
    </style>
</head>
<body>
    <h2>agent_Farabi Marketplace</h2>
    
    <div class="source-tabs">
        <div class="source-tab active" data-source="all">All</div>
        <div class="source-tab" data-source="clawhub">ClawHub</div>
        <div class="source-tab" data-source="farabi">Farabi</div>
    </div>
    
    <input type="text" class="search-box" placeholder="Search skills..." id="searchInput">
    
    <div id="results"></div>
    
    <script>
        const vscode = acquireVsCodeApi();
        let currentSource = 'all';
        
        document.querySelectorAll('.source-tab').forEach(tab => {
            tab.addEventListener('click', () => {
                document.querySelectorAll('.source-tab').forEach(t => t.classList.remove('active'));
                tab.classList.add('active');
                currentSource = tab.dataset.source;
                search();
            });
        });
        
        document.getElementById('searchInput').addEventListener('input', debounce(search, 300));
        
        function search() {
            const query = document.getElementById('searchInput').value;
            vscode.postMessage({ command: 'search', query, source: currentSource === 'all' ? null : currentSource });
        }
        
        function installSkill(skillId) {
            vscode.postMessage({ command: 'install', skillId });
        }
        
        window.addEventListener('message', event => {
            const message = event.data;
            if (message.command === 'searchResults') {
                renderResults(message.results);
            } else if (message.command === 'installResult') {
                if (message.success) {
                    const btn = document.querySelector(\`[data-skill="\${message.skillId}"]\`);
                    if (btn) btn.textContent = 'Installed ✓';
                }
            }
        });
        
        function renderResults(results) {
            const container = document.getElementById('results');
            container.innerHTML = results.map(skill => \`
                <div class="skill-card">
                    <div class="skill-name">\${skill.name}</div>
                    <div class="skill-meta">
                        \${skill.source} • v\${skill.version} • by \${skill.author}
                        \${skill.downloads ? \` • \${skill.downloads} downloads\` : ''}
                    </div>
                    <p>\${skill.description}</p>
                    <button class="install-btn" data-skill="\${skill.id}" onclick="installSkill('\${skill.id}')">
                        Install
                    </button>
                </div>
            \`).join('');
        }
        
        function debounce(func, wait) {
            let timeout;
            return function(...args) {
                clearTimeout(timeout);
                timeout = setTimeout(() => func.apply(this, args), wait);
            };
        }
        
        // Initial search
        search();
    </script>
</body>
</html>
    `;
}
