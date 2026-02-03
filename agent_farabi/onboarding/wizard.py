"""Interactive onboarding wizard for Farabi setup."""

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)


@dataclass
class WizardStep:
    """A step in the onboarding wizard."""
    id: str
    title: str
    description: str
    action: Callable
    optional: bool = False
    completed: bool = False


class OnboardingWizard:
    """Interactive onboarding wizard."""
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        self.config_file = workspace_dir / ".farabi" / "onboarding.json"
        self._state: dict = {}
        self._load_state()
    
    def _load_state(self) -> None:
        """Load onboarding state."""
        if self.config_file.exists():
            try:
                self._state = json.loads(self.config_file.read_text())
            except Exception:
                self._state = {}
    
    def _save_state(self) -> None:
        """Save onboarding state."""
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        self.config_file.write_text(json.dumps(self._state, indent=2))
    
    def is_completed(self) -> bool:
        """Check if onboarding is completed."""
        return self._state.get("completed", False)
    
    def get_steps(self) -> list[WizardStep]:
        """Get all onboarding steps."""
        return [
            WizardStep(
                id="workspace",
                title="Create Workspace",
                description="Set up the Farabi workspace directory",
                action=self._setup_workspace,
            ),
            WizardStep(
                id="provider",
                title="Configure LLM Provider",
                description="Choose and configure your AI provider (Bedrock, OpenAI, Anthropic, Ollama)",
                action=self._setup_provider,
            ),
            WizardStep(
                id="security",
                title="Security Settings",
                description="Configure sandbox mode and security options",
                action=self._setup_security,
            ),
            WizardStep(
                id="encryption",
                title="Encryption Password",
                description="Set up encryption for secure state storage",
                action=self._setup_encryption,
                optional=True,
            ),
            WizardStep(
                id="integrations",
                title="Integrations",
                description="Connect to Google, Outlook, Slack, etc.",
                action=self._setup_integrations,
                optional=True,
            ),
            WizardStep(
                id="channels",
                title="Messaging Channels",
                description="Set up Telegram, Discord, WhatsApp",
                action=self._setup_channels,
                optional=True,
            ),
            WizardStep(
                id="skills",
                title="Enable Skills",
                description="Choose which skills to enable",
                action=self._setup_skills,
                optional=True,
            ),
            WizardStep(
                id="profile",
                title="User Profile",
                description="Tell Farabi about yourself",
                action=self._setup_profile,
                optional=True,
            ),
        ]
    
    def run_interactive(self, console) -> bool:
        """Run the interactive wizard."""
        from rich.panel import Panel
        from rich.prompt import Prompt, Confirm
        
        console.print(Panel.fit(
            "[bold blue]🤖 Welcome to agent_Farabi![/bold blue]\n\n"
            "[italic]Your autonomous AI agent that works for you.[/italic]\n\n"
            "This wizard will help you set up your autonomous AI agent.\n"
            "You can skip optional steps and configure them later.\n\n"
            "[dim]— Sent with ❤️ by agent_Farabi[/dim]",
            title="Onboarding Wizard",
        ))
        
        steps = self.get_steps()
        completed_steps = self._state.get("completed_steps", [])
        
        for i, step in enumerate(steps, 1):
            if step.id in completed_steps:
                console.print(f"[dim]✓ {step.title} (already completed)[/dim]")
                continue
            
            console.print(f"\n[bold]Step {i}/{len(steps)}: {step.title}[/bold]")
            console.print(f"[dim]{step.description}[/dim]\n")
            
            if step.optional:
                if not Confirm.ask("Would you like to configure this now?", default=False):
                    console.print("[yellow]Skipped[/yellow]")
                    continue
            
            try:
                result = step.action(console)
                if result:
                    completed_steps.append(step.id)
                    self._state["completed_steps"] = completed_steps
                    self._save_state()
                    console.print("[green]✓ Completed[/green]")
                else:
                    console.print("[yellow]⚠ Skipped or incomplete[/yellow]")
            except KeyboardInterrupt:
                console.print("\n[yellow]Wizard interrupted. Progress saved.[/yellow]")
                return False
            except Exception as e:
                console.print(f"[red]Error: {e}[/red]")
        
        self._state["completed"] = True
        self._save_state()
        
        console.print(Panel.fit(
            "[bold green]🎉 Setup Complete![/bold green]\n\n"
            "You can now start using Farabi:\n"
            "  • [cyan]farabi chat[/cyan] - Start chatting\n"
            "  • [cyan]farabi status[/cyan] - Check configuration\n"
            "  • [cyan]farabi doctor[/cyan] - Run diagnostics",
            title="Ready to Go",
        ))
        
        return True
    
    def _setup_workspace(self, console) -> bool:
        """Set up workspace directory."""
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        (self.workspace_dir / "skills").mkdir(exist_ok=True)
        (self.workspace_dir / "credentials").mkdir(exist_ok=True)
        (self.workspace_dir / "history").mkdir(exist_ok=True)
        (self.workspace_dir / "memory").mkdir(exist_ok=True)
        
        console.print(f"Created workspace at: {self.workspace_dir}")
        return True

    def _setup_provider(self, console) -> bool:
        """Set up LLM provider."""
        from rich.prompt import Prompt
        
        console.print("Available providers:")
        console.print("  1. Amazon Bedrock (Claude via AWS)")
        console.print("  2. OpenAI (GPT-4, GPT-4o)")
        console.print("  3. Anthropic Direct (Claude)")
        console.print("  4. Ollama (Local models)")
        
        choice = Prompt.ask("Select provider", choices=["1", "2", "3", "4"], default="1")
        
        env_file = self.workspace_dir / ".env"
        env_content = []
        
        if choice == "1":
            console.print("\nAmazon Bedrock uses AWS credentials.")
            console.print("Ensure AWS_PROFILE or AWS credentials are configured.")
            region = Prompt.ask("AWS Region", default="us-east-1")
            env_content.append(f"AWS_REGION={region}")
            env_content.append("AGENT_FARABI_MODEL__MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0")
            
        elif choice == "2":
            api_key = Prompt.ask("OpenAI API Key", password=True)
            env_content.append(f"OPENAI_API_KEY={api_key}")
            env_content.append("AGENT_FARABI_MODEL__MODEL_ID=gpt-4o")
            
        elif choice == "3":
            api_key = Prompt.ask("Anthropic API Key", password=True)
            env_content.append(f"ANTHROPIC_API_KEY={api_key}")
            env_content.append("AGENT_FARABI_MODEL__MODEL_ID=claude-3-5-sonnet-20241022")
            
        elif choice == "4":
            host = Prompt.ask("Ollama Host", default="http://localhost:11434")
            model = Prompt.ask("Model name", default="llama3.2")
            env_content.append(f"OLLAMA_HOST={host}")
            env_content.append(f"AGENT_FARABI_MODEL__MODEL_ID={model}")
        
        if env_content:
            with open(env_file, "a") as f:
                f.write("\n".join(env_content) + "\n")
            console.print(f"Configuration saved to {env_file}")
        
        return True
    
    def _setup_security(self, console) -> bool:
        """Set up security settings."""
        from rich.prompt import Confirm, Prompt
        
        sandbox = Confirm.ask("Enable sandbox mode? (recommended)", default=True)
        rate_limit = Prompt.ask("Rate limit (requests/minute)", default="30")
        
        env_file = self.workspace_dir / ".env"
        with open(env_file, "a") as f:
            f.write(f"AGENT_FARABI_SECURITY__SANDBOX_MODE={'true' if sandbox else 'false'}\n")
            f.write(f"AGENT_FARABI_SECURITY__MAX_REQUESTS_PER_MINUTE={rate_limit}\n")
        
        return True
    
    def _setup_encryption(self, console) -> bool:
        """Set up encryption password."""
        from rich.prompt import Prompt, Confirm
        
        console.print("Encryption protects your stored state and memories.")
        
        if not Confirm.ask("Set up encryption?", default=True):
            return False
        
        password = Prompt.ask("Encryption password", password=True)
        confirm = Prompt.ask("Confirm password", password=True)
        
        if password != confirm:
            console.print("[red]Passwords don't match[/red]")
            return False
        
        env_file = self.workspace_dir / ".env"
        with open(env_file, "a") as f:
            f.write(f"FARABI_ENCRYPTION_PASSWORD={password}\n")
        
        console.print("[yellow]⚠ Store this password safely - you cannot recover data without it![/yellow]")
        return True
    
    def _setup_integrations(self, console) -> bool:
        """Set up integrations."""
        from rich.prompt import Confirm
        
        console.print("Available integrations:")
        console.print("  • Google Calendar & Gmail")
        console.print("  • Microsoft Outlook")
        console.print("  • Slack")
        
        console.print("\nYou can set these up later with:")
        console.print("  farabi integrations setup-google")
        console.print("  farabi integrations setup-outlook")
        console.print("  farabi integrations setup-slack")
        console.print("  farabi integrations setup-gmail")
        
        return True
    
    def _setup_channels(self, console) -> bool:
        """Set up messaging channels."""
        console.print("Available channels:")
        console.print("  • Telegram")
        console.print("  • Discord")
        console.print("  • WhatsApp")
        
        console.print("\nYou can set these up later with:")
        console.print("  farabi channels setup-telegram")
        console.print("  farabi channels setup-discord")
        console.print("  farabi channels setup-whatsapp")
        
        return True
    
    def _setup_skills(self, console) -> bool:
        """Set up skills."""
        from rich.prompt import Confirm
        
        console.print("agent_agent_Farabi comes with 14 bundled skills in categories:")
        console.print("  • coding (6 skills)")
        console.print("  • devops (2 skills)")
        console.print("  • research (1 skill)")
        console.print("  • productivity (4 skills)")
        console.print("  • integrations (1 skill)")
        
        enable_all = Confirm.ask("Enable all skills?", default=True)
        
        if enable_all:
            console.print("All skills enabled.")
        else:
            console.print("You can enable skills later with: farabi skills enable <name>")
        
        return True
    
    def _setup_profile(self, console) -> bool:
        """Set up user profile."""
        from rich.prompt import Prompt
        
        console.print("Help Farabi understand you better (optional):")
        
        name = Prompt.ask("Your name", default="")
        timezone = Prompt.ask("Timezone", default="UTC")
        role = Prompt.ask("Your role (e.g., developer, manager)", default="")
        
        if name or role:
            from ..memory import MemoryManager, MemoryType
            try:
                manager = MemoryManager(self.workspace_dir)
                if name:
                    manager.remember(f"User's name is {name}", MemoryType.FACT, importance=0.9)
                if timezone:
                    manager.remember(f"User's timezone is {timezone}", MemoryType.PREFERENCE, importance=0.8)
                if role:
                    manager.remember(f"User works as {role}", MemoryType.FACT, importance=0.8)
                console.print("Profile saved to memory.")
            except Exception as e:
                console.print(f"[yellow]Could not save to memory: {e}[/yellow]")
        
        return True
