/**
 * Farabi Client - Communicates with agent_Farabi agent via WebSocket/HTTP
 */

import * as WebSocket from 'ws';

export interface AgentFarabiConfig {
    workspaceDir: string;
    provider: string;
    model: string;
    sandboxMode: boolean;
    webhookPort: number;
}

export interface ChatMessage {
    role: 'user' | 'assistant';
    content: string;
    timestamp: string;
}

export interface Skill {
    id: string;
    name: string;
    description: string;
    category: string;
    enabled: boolean;
    source?: string;
}

export interface Memory {
    id: string;
    type: string;
    content: string;
    importance: number;
    created_at: string;
}

export interface Webhook {
    id: string;
    name: string;
    path: string;
    source_type: string;
    enabled: boolean;
}

export interface Trigger {
    id: string;
    name: string;
    description: string;
    event_types: string[];
    enabled: boolean;
    fire_count: number;
}

export interface AgentStatus {
    running: boolean;
    provider: string;
    model: string;
    skillCount: number;
    memoryCount: number;
    webhookCount: number;
    triggerCount: number;
}

export class AgentFarabiClient {
    private config: AgentFarabiConfig;
    private ws: WebSocket | null = null;
    private messageHandlers: Map<string, (data: any) => void> = new Map();
    private requestId = 0;
    private running = false;

    constructor(config: AgentFarabiConfig) {
        this.config = config;
    }

    updateConfig(updates: Partial<AgentFarabiConfig>) {
        this.config = { ...this.config, ...updates };
    }

    async start(): Promise<void> {
        return new Promise((resolve, reject) => {
            try {
                // Connect to Farabi gateway
                this.ws = new WebSocket(`ws://127.0.0.1:18789`);

                this.ws.on('open', () => {
                    this.running = true;
                    this.sendMessage('initialize', {
                        provider: this.config.provider,
                        model: this.config.model,
                        sandboxMode: this.config.sandboxMode,
                    });
                    resolve();
                });

                this.ws.on('message', (data: string) => {
                    try {
                        const message = JSON.parse(data);
                        const handler = this.messageHandlers.get(message.id);
                        if (handler) {
                            handler(message);
                            this.messageHandlers.delete(message.id);
                        }
                    } catch (e) {
                        console.error('Failed to parse message:', e);
                    }
                });

                this.ws.on('error', (error) => {
                    reject(error);
                });

                this.ws.on('close', () => {
                    this.running = false;
                });
            } catch (error) {
                reject(error);
            }
        });
    }

    async stop(): Promise<void> {
        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
        this.running = false;
    }

    private sendMessage(method: string, params: any = {}): Promise<any> {
        return new Promise((resolve, reject) => {
            if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
                // Fallback to HTTP
                this.sendHttpRequest(method, params).then(resolve).catch(reject);
                return;
            }

            const id = `req_${++this.requestId}`;
            const message = JSON.stringify({
                jsonrpc: '2.0',
                id,
                method,
                params,
            });

            this.messageHandlers.set(id, (response) => {
                if (response.error) {
                    reject(new Error(response.error.message));
                } else {
                    resolve(response.result);
                }
            });

            this.ws.send(message);

            // Timeout after 30 seconds
            setTimeout(() => {
                if (this.messageHandlers.has(id)) {
                    this.messageHandlers.delete(id);
                    reject(new Error('Request timeout'));
                }
            }, 30000);
        });
    }

    private async sendHttpRequest(method: string, params: any): Promise<any> {
        const response = await fetch(`http://127.0.0.1:${this.config.webhookPort}/api/${method}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(params),
        });

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }

        return response.json();
    }

    // Chat methods
    async chat(message: string): Promise<string> {
        const result = await this.sendMessage('chat', { message });
        return result.response || '';
    }

    async getChatHistory(): Promise<ChatMessage[]> {
        const result = await this.sendMessage('chat/history');
        return result.messages || [];
    }

    // Skills methods
    async listSkills(): Promise<Skill[]> {
        const result = await this.sendMessage('skills/list');
        return result.skills || [];
    }

    async enableSkill(skillId: string): Promise<boolean> {
        const result = await this.sendMessage('skills/enable', { skillId });
        return result.success || false;
    }

    async disableSkill(skillId: string): Promise<boolean> {
        const result = await this.sendMessage('skills/disable', { skillId });
        return result.success || false;
    }

    // Marketplace methods
    async searchMarketplace(query: string, source?: string): Promise<Skill[]> {
        const result = await this.sendMessage('marketplace/search', { query, source });
        return result.skills || [];
    }

    async installSkill(skillId: string): Promise<boolean> {
        const result = await this.sendMessage('marketplace/install', { skillId });
        return result.success || false;
    }

    // Memory methods
    async listMemories(type?: string, limit?: number): Promise<Memory[]> {
        const result = await this.sendMessage('memory/list', { type, limit });
        return result.memories || [];
    }

    async addMemory(content: string, type: string, importance?: number): Promise<string> {
        const result = await this.sendMessage('memory/add', { content, type, importance });
        return result.id || '';
    }

    async deleteMemory(memoryId: string): Promise<boolean> {
        const result = await this.sendMessage('memory/delete', { memoryId });
        return result.success || false;
    }

    // Webhook methods
    async listWebhooks(): Promise<Webhook[]> {
        const result = await this.sendMessage('webhooks/list');
        return result.webhooks || [];
    }

    async createWebhook(name: string, path: string, sourceType: string): Promise<string> {
        const result = await this.sendMessage('webhooks/create', { name, path, sourceType });
        return result.id || '';
    }

    async deleteWebhook(webhookId: string): Promise<boolean> {
        const result = await this.sendMessage('webhooks/delete', { webhookId });
        return result.success || false;
    }

    async toggleWebhook(webhookId: string): Promise<boolean> {
        const result = await this.sendMessage('webhooks/toggle', { webhookId });
        return result.success || false;
    }

    async getWebhookUrl(webhookId: string): Promise<string> {
        const result = await this.sendMessage('webhooks/url', { webhookId });
        return result.url || '';
    }

    // Trigger methods
    async listTriggers(): Promise<Trigger[]> {
        const result = await this.sendMessage('triggers/list');
        return result.triggers || [];
    }

    async createTrigger(name: string, eventTypes: string[], action: string): Promise<string> {
        const result = await this.sendMessage('triggers/create', { name, eventTypes, action });
        return result.id || '';
    }

    async deleteTrigger(triggerId: string): Promise<boolean> {
        const result = await this.sendMessage('triggers/delete', { triggerId });
        return result.success || false;
    }

    async toggleTrigger(triggerId: string): Promise<boolean> {
        const result = await this.sendMessage('triggers/toggle', { triggerId });
        return result.success || false;
    }

    // Status methods
    async getStatus(): Promise<AgentStatus> {
        try {
            const result = await this.sendMessage('status');
            return {
                running: this.running,
                provider: result.provider || this.config.provider,
                model: result.model || this.config.model,
                skillCount: result.skillCount || 0,
                memoryCount: result.memoryCount || 0,
                webhookCount: result.webhookCount || 0,
                triggerCount: result.triggerCount || 0,
            };
        } catch {
            return {
                running: this.running,
                provider: this.config.provider,
                model: this.config.model,
                skillCount: 0,
                memoryCount: 0,
                webhookCount: 0,
                triggerCount: 0,
            };
        }
    }

    // Event subscription
    onEvent(callback: (event: any) => void): void {
        if (this.ws) {
            this.ws.on('message', (data: string) => {
                try {
                    const message = JSON.parse(data);
                    if (message.method === 'event') {
                        callback(message.params);
                    }
                } catch {
                    // Ignore parse errors
                }
            });
        }
    }
}
