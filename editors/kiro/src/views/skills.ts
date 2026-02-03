/**
 * Skills Tree View Provider
 */

import * as vscode from 'vscode';
import { agent_FarabiClient, Skill } from '../client';

export class SkillsTreeProvider implements vscode.TreeDataProvider<SkillItem> {
    private _onDidChangeTreeData = new vscode.EventEmitter<SkillItem | undefined>();
    readonly onDidChangeTreeData = this._onDidChangeTreeData.event;

    private skills: Skill[] = [];

    constructor(private client: agent_FarabiClient) {}

    refresh(): void {
        this._onDidChangeTreeData.fire(undefined);
    }

    getTreeItem(element: SkillItem): vscode.TreeItem {
        return element;
    }

    async getChildren(element?: SkillItem): Promise<SkillItem[]> {
        if (element) {
            return []; // No children for skill items
        }

        try {
            this.skills = await this.client.listSkills();
            
            // Group by category
            const categories = new Map<string, Skill[]>();
            for (const skill of this.skills) {
                const cat = skill.category || 'general';
                if (!categories.has(cat)) {
                    categories.set(cat, []);
                }
                categories.get(cat)!.push(skill);
            }

            // Create category items
            const items: SkillItem[] = [];
            for (const [category, skills] of categories) {
                const categoryItem = new SkillItem(
                    category,
                    `${skills.length} skills`,
                    vscode.TreeItemCollapsibleState.Expanded,
                    'category'
                );
                items.push(categoryItem);

                // Add skill items under category
                for (const skill of skills) {
                    const skillItem = new SkillItem(
                        skill.name,
                        skill.description,
                        vscode.TreeItemCollapsibleState.None,
                        'skill',
                        skill
                    );
                    skillItem.contextValue = skill.enabled ? 'enabledSkill' : 'disabledSkill';
                    skillItem.iconPath = new vscode.ThemeIcon(
                        skill.enabled ? 'check' : 'circle-outline'
                    );
                    items.push(skillItem);
                }
            }

            return items;
        } catch (error) {
            console.error('Failed to load skills:', error);
            return [];
        }
    }
}

class SkillItem extends vscode.TreeItem {
    constructor(
        public readonly label: string,
        public readonly description: string,
        public readonly collapsibleState: vscode.TreeItemCollapsibleState,
        public readonly itemType: 'category' | 'skill',
        public readonly skill?: Skill
    ) {
        super(label, collapsibleState);
        this.tooltip = description;
        
        if (itemType === 'category') {
            this.iconPath = new vscode.ThemeIcon('folder');
        }
    }
}
