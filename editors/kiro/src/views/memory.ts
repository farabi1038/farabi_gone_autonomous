/**
 * Memory Tree View Provider
 */

import * as vscode from 'vscode';
import { agent_FarabiClient, Memory } from '../client';

export class MemoryTreeProvider implements vscode.TreeDataProvider<MemoryItem> {
    private _onDidChangeTreeData = new vscode.EventEmitter<MemoryItem | undefined>();
    readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    constructor(private client: agent_FarabiClient) {}

    refresh(): void {
        this._onDidChangeTreeData.fire(undefined);
    }

    getTreeItem(element: MemoryItem): vscode.TreeItem {
        return element;
    }

    async getChildren(element?: MemoryItem): Promise<MemoryItem[]> {
        if (element) {
            return [];
        }

        try {
            const memories = await this.client.listMemories(undefined, 50);
            
            // Group by type
            const types = new Map<string, Memory[]>();
            for (const memory of memories) {
                const type = memory.type || 'general';
                if (!types.has(type)) {
                    types.set(type, []);
                }
                types.get(type)!.push(memory);
            }

            const items: MemoryItem[] = [];
            for (const [type, mems] of types) {
                // Type header
                const typeItem = new MemoryItem(
                    type,
                    `${mems.length} items`,
                    vscode.TreeItemCollapsibleState.Expanded,
                    'type'
                );
                typeItem.iconPath = this.getTypeIcon(type);
                items.push(typeItem);

                // Memory items
                for (const mem of mems) {
                    const memItem = new MemoryItem(
                        mem.content.substring(0, 50) + (mem.content.length > 50 ? '...' : ''),
                        `Importance: ${(mem.importance * 100).toFixed(0)}%`,
                        vscode.TreeItemCollapsibleState.None,
                        'memory',
                        mem
                    );
                    memItem.tooltip = mem.content;
                    memItem.contextValue = 'memory';
                    items.push(memItem);
                }
            }

            return items;
        } catch (error) {
            console.error('Failed to load memories:', error);
            return [];
        }
    }

    private getTypeIcon(type: string): vscode.ThemeIcon {
        const icons: Record<string, string> = {
            'fact': 'info',
            'preference': 'settings',
            'routine': 'clock',
            'conversation': 'comment',
            'task': 'tasklist',
            'context': 'symbol-namespace',
            'relationship': 'person',
        };
        return new vscode.ThemeIcon(icons[type] || 'database');
    }
}

class MemoryItem extends vscode.TreeItem {
    constructor(
        public readonly label: string,
        public readonly description: string,
        public readonly collapsibleState: vscode.TreeItemCollapsibleState,
        public readonly itemType: 'type' | 'memory',
        public readonly memory?: Memory
    ) {
        super(label, collapsibleState);
    }
}
