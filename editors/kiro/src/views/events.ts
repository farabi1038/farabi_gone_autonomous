/**
 * Events Tree View Provider - Shows webhooks and triggers
 */

import * as vscode from 'vscode';
import { agent_FarabiClient, Webhook, Trigger } from '../client';

export class EventsTreeProvider implements vscode.TreeDataProvider<EventItem> {
    private _onDidChangeTreeData = new vscode.EventEmitter<EventItem | undefined>();
    readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    constructor(private client: agent_FarabiClient) {}

    refresh(): void {
        this._onDidChangeTreeData.fire(undefined);
    }

    getTreeItem(element: EventItem): vscode.TreeItem {
        return element;
    }

    async getChildren(element?: EventItem): Promise<EventItem[]> {
        if (element) {
            return [];
        }

        const items: EventItem[] = [];

        try {
            // Webhooks section
            const webhooksHeader = new EventItem(
                'Webhooks',
                '',
                vscode.TreeItemCollapsibleState.Expanded,
                'header'
            );
            webhooksHeader.iconPath = new vscode.ThemeIcon('globe');
            items.push(webhooksHeader);

            const webhooks = await this.client.listWebhooks();
            for (const wh of webhooks) {
                const item = new EventItem(
                    wh.name,
                    wh.path,
                    vscode.TreeItemCollapsibleState.None,
                    'webhook',
                    wh
                );
                item.iconPath = new vscode.ThemeIcon(
                    wh.enabled ? 'pass' : 'circle-outline'
                );
                item.contextValue = 'webhook';
                item.tooltip = `Source: ${wh.source_type}\nPath: ${wh.path}\nStatus: ${wh.enabled ? 'Enabled' : 'Disabled'}`;
                items.push(item);
            }

            // Triggers section
            const triggersHeader = new EventItem(
                'Triggers',
                '',
                vscode.TreeItemCollapsibleState.Expanded,
                'header'
            );
            triggersHeader.iconPath = new vscode.ThemeIcon('zap');
            items.push(triggersHeader);

            const triggers = await this.client.listTriggers();
            for (const tr of triggers) {
                const item = new EventItem(
                    tr.name,
                    `${tr.fire_count} fires`,
                    vscode.TreeItemCollapsibleState.None,
                    'trigger',
                    undefined,
                    tr
                );
                item.iconPath = new vscode.ThemeIcon(
                    tr.enabled ? 'pass' : 'circle-outline'
                );
                item.contextValue = 'trigger';
                item.tooltip = `Events: ${tr.event_types.join(', ')}\nFires: ${tr.fire_count}\nStatus: ${tr.enabled ? 'Enabled' : 'Disabled'}`;
                items.push(item);
            }

        } catch (error) {
            console.error('Failed to load events:', error);
        }

        return items;
    }
}

class EventItem extends vscode.TreeItem {
    constructor(
        public readonly label: string,
        public readonly description: string,
        public readonly collapsibleState: vscode.TreeItemCollapsibleState,
        public readonly itemType: 'header' | 'webhook' | 'trigger',
        public readonly webhook?: Webhook,
        public readonly trigger?: Trigger
    ) {
        super(label, collapsibleState);
    }
}
