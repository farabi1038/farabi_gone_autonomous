"""Command-line interface for agent_Farabi."""

import logging
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from .agent import Agent
from .config import load_config
from .security import SecurityError

app = typer.Typer(name="agent_farabi", help="agent_Farabi - Autonomous AI agent using Amazon Bedrock", no_args_is_help=True)
console = Console()

integrations_app = typer.Typer(help="Manage integrations (Google, Outlook, Slack)")
instances_app = typer.Typer(help="Manage multiple agent instances")
skills_app = typer.Typer(help="Manage agent skills")
memory_app = typer.Typer(help="Manage agent memory")
channels_app = typer.Typer(help="Manage messaging channels")
heartbeat_app = typer.Typer(help="Manage proactive behaviors")
shell_app = typer.Typer(help="Shell execution tools")
git_app = typer.Typer(help="Git repository tools")
research_app = typer.Typer(help="Research and web tools")
app.add_typer(integrations_app, name="integrations")
app.add_typer(instances_app, name="instances")
app.add_typer(skills_app, name="skills")
app.add_typer(memory_app, name="memory")
app.add_typer(channels_app, name="channels")
app.add_typer(heartbeat_app, name="heartbeat")
app.add_typer(shell_app, name="shell")
app.add_typer(git_app, name="git")
app.add_typer(research_app, name="research")

marketplace_app = typer.Typer(help="Skills marketplace")
app.add_typer(marketplace_app, name="marketplace")

webhooks_app = typer.Typer(help="Manage webhooks for external integrations")
triggers_app = typer.Typer(help="Manage event-driven automation triggers")
events_app = typer.Typer(help="Event system management")
app.add_typer(webhooks_app, name="webhooks")
app.add_typer(triggers_app, name="triggers")
app.add_typer(events_app, name="events")


def setup_logging(level: str) -> None:
    logging.basicConfig(level=getattr(logging, level), format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


@app.command()
def onboard():
    """Initialize configuration and workspace."""
    console.print("\n[bold blue]🤖 agent_Farabi Setup[/bold blue]")
    console.print("[italic]Your autonomous AI agent that works for you.[/italic]\n")
    config = load_config()
    config.ensure_workspace()
    console.print(f"✅ Workspace created at: {config.workspace_dir}")
    env_example = config.workspace_dir / ".env.example"
    env_example.write_text("""# AWS Configuration
# AWS_REGION=us-east-1
# AWS_PROFILE_NAME=default

# Model Configuration
# AGENT_FARABI_MODEL__MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
# AGENT_FARABI_MODEL__MAX_TOKENS=4096

# Security Configuration
# AGENT_FARABI_SECURITY__SANDBOX_MODE=true
# AGENT_FARABI_SECURITY__MAX_REQUESTS_PER_MINUTE=30
""")
    console.print(f"✅ Example config created: {env_example}")
    console.print("\n[bold green]Setup complete![/bold green]")
    console.print("[dim]— Sent with ❤️ by agent_Farabi[/dim]")
    console.print("\nNext steps:")
    console.print("1. Configure AWS credentials")
    console.print("2. Request access to Anthropic models in AWS Bedrock console")
    console.print("3. Run: [bold]farabi chat[/bold]")


@app.command()
def chat(
    message: str = typer.Option(None, "-m", "--message", help="Single message to send"),
    model: str = typer.Option(None, "--model", help="Override model ID"),
    region: str = typer.Option(None, "--region", help="Override AWS region"),
):
    """Start an interactive chat session or send a single message."""
    config = load_config()
    setup_logging(config.log_level)
    if model:
        config.model.model_id = model
    if region:
        config.aws.region = region
    try:
        agent = Agent(config)
    except Exception as e:
        console.print(f"[red]Error initializing agent: {e}[/red]")
        raise typer.Exit(1)
    
    agent.on_text = lambda text: console.print(text, end="")
    agent.on_tool_call = lambda name, inputs: console.print(f"\n[dim]🔧 Using tool: {name}[/dim]")
    
    if message:
        _send_message(agent, message)
    else:
        _interactive_chat(agent)


def _send_message(agent: Agent, message: str) -> None:
    try:
        console.print(f"\n[bold blue]You:[/bold blue] {message}\n")
        console.print("[bold green]agent_Farabi:[/bold green] ", end="")
        response = agent.chat(message)
        console.print()
        if response.usage:
            console.print(f"\n[dim]Tokens: {response.usage.get('input_tokens', 0)} in, {response.usage.get('output_tokens', 0)} out[/dim]")
    except SecurityError as e:
        console.print(f"\n[red]Security error: {e}[/red]")
    except Exception as e:
        console.print(f"\n[red]Error: {e}[/red]")


def _interactive_chat(agent: Agent) -> None:
    console.print(Panel.fit(
        "[bold]agent_Farabi[/bold]\n"
        "[italic]Your autonomous AI agent that works for you.[/italic]\n\n"
        "Type your message and press Enter.\n"
        "Commands: /clear, /history, /save <file>, /load <file>, /quit\n\n"
        "[dim]— Sent with ❤️ by agent_Farabi[/dim]",
        title="🤖"
    ))
    while True:
        try:
            user_input = Prompt.ask("\n[bold blue]You[/bold blue]")
            if not user_input.strip():
                continue
            if user_input.startswith("/"):
                if not _handle_command(agent, user_input):
                    break
                continue
            console.print("\n[bold green]agent_Farabi:[/bold green] ", end="")
            response = agent.chat(user_input)
            console.print()
            if response.usage:
                console.print(f"[dim]Tokens: {response.usage.get('input_tokens', 0)} in, {response.usage.get('output_tokens', 0)} out[/dim]")
        except SecurityError as e:
            console.print(f"\n[red]Security error: {e}[/red]")
        except KeyboardInterrupt:
            console.print("\n[yellow]Interrupted[/yellow]")
            break
        except Exception as e:
            console.print(f"\n[red]Error: {e}[/red]")


def _handle_command(agent: Agent, command: str) -> bool:
    parts = command.split(maxsplit=1)
    cmd, arg = parts[0].lower(), parts[1] if len(parts) > 1 else None
    if cmd in ("/quit", "/exit", "/q"):
        console.print("[yellow]Goodbye![/yellow]")
        return False
    elif cmd == "/clear":
        agent.clear_history()
        console.print("[green]History cleared[/green]")
    elif cmd == "/history":
        history = agent.get_history()
        if not history:
            console.print("[dim]No history[/dim]")
        else:
            for msg in history[-10:]:
                content = msg["content"] if isinstance(msg["content"], str) else "[complex]"
                console.print(f"[bold]{msg['role']}:[/bold] {content[:100]}...")
    elif cmd == "/save" and arg:
        try:
            agent.save_history(arg)
            console.print(f"[green]Saved to {arg}[/green]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
    elif cmd == "/load" and arg:
        try:
            agent.load_history(arg)
            console.print(f"[green]Loaded from {arg}[/green]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
    else:
        console.print(f"[yellow]Unknown command: {cmd}[/yellow]")
    return True


@app.command()
def status():
    """Show agent status and configuration."""
    config = load_config()
    console.print("\n[bold]agent_Farabi Status[/bold]\n")
    console.print(f"Workspace: {config.workspace_dir}")
    console.print(f"AWS Region: {config.aws.region}")
    console.print(f"Model: {config.model.model_id}")
    console.print(f"Sandbox Mode: {config.security.sandbox_mode}")
    console.print(f"Rate Limit: {config.security.max_requests_per_minute}/min")


@app.command()
def doctor():
    """Check configuration and connectivity."""
    config = load_config()
    setup_logging("WARNING")
    console.print("\n[bold]Running diagnostics...[/bold]\n")
    issues = []
    if config.workspace_dir.exists():
        console.print("✅ Workspace exists")
    else:
        console.print("⚠️  Workspace not found - run 'farabi onboard'")
        issues.append("workspace")
    try:
        import boto3
        session = boto3.Session(profile_name=config.aws.profile_name, region_name=config.aws.region)
        identity = session.client("sts").get_caller_identity()
        console.print(f"✅ AWS credentials valid (Account: {identity['Account']})")
    except Exception as e:
        console.print(f"❌ AWS credentials error: {e}")
        issues.append("aws_credentials")
    try:
        from .client import BedrockClient
        _ = BedrockClient(config.aws, config.model).client
        console.print("✅ Bedrock client initialized")
    except Exception as e:
        console.print(f"❌ Bedrock client error: {e}")
        issues.append("bedrock")
    console.print(f"\n[bold]Security:[/bold]")
    console.print("✅ Sandbox mode enabled" if config.security.sandbox_mode else "⚠️  Sandbox mode disabled")
    console.print(f"\n[{'yellow' if issues else 'green'}]{'Found ' + str(len(issues)) + ' issue(s)' if issues else 'All checks passed!'}[/]")


@app.command()
def dashboard(
    port: int = typer.Option(8080, "--port", "-p"),
    host: str = typer.Option("127.0.0.1", "--host"),
    legacy: bool = typer.Option(False, "--legacy", "-l", help="Use legacy dashboard"),
):
    """Start the unified dashboard with emails, meetings, and Slack messages."""
    config = load_config()
    config.ensure_workspace()
    
    if legacy:
        from .dashboard import DashboardServer
        console.print(f"\n[bold]Starting Legacy Dashboard[/bold]\nURL: http://{host}:{port}\nPress Ctrl+C to stop\n")
        DashboardServer(credentials_dir=config.workspace_dir / "credentials", host=host, port=port).start(blocking=True)
    else:
        from .dashboard import UnifiedDashboardServer
        console.print(f"\n[bold cyan]🚀 agent_Farabi Unified Dashboard[/bold cyan]")
        console.print(f"[italic]Your autonomous AI agent that works for you.[/italic]")
        console.print(f"\n📧 Emails (Gmail + Outlook)")
        console.print(f"📅 Meetings (Google Calendar + Outlook)")
        console.print(f"💬 Slack Messages")
        console.print(f"\n[bold]URL:[/bold] http://{host}:{port}")
        console.print(f"[dim]Press Ctrl+C to stop — Sent with ❤️ by agent_Farabi[/dim]\n")
        UnifiedDashboardServer(credentials_dir=config.workspace_dir / "credentials", host=host, port=port).start(blocking=True)


@app.command("agents")
def agents_dashboard(
    port: int = typer.Option(8081, "--port", "-p"),
    host: str = typer.Option("127.0.0.1", "--host"),
):
    """Start the multi-agent control dashboard."""
    config = load_config()
    config.ensure_workspace()
    
    from .dashboard import AgentsDashboardServer
    console.print(f"\n[bold cyan]🤖 agent_Farabi Multi-Agent Dashboard[/bold cyan]")
    console.print(f"[italic]Your autonomous AI agent that works for you.[/italic]")
    console.print(f"\n• Create, start, stop, and delete agents")
    console.print(f"• Chat with individual agents")
    console.print(f"• Broadcast messages to all running agents")
    console.print(f"• Monitor agent activity in real-time")
    console.print(f"\n[bold]URL:[/bold] http://{host}:{port}")
    console.print(f"[dim]Press Ctrl+C to stop — Sent with ❤️ by agent_Farabi[/dim]\n")
    AgentsDashboardServer(workspace_dir=config.workspace_dir, host=host, port=port).start(blocking=True)


@app.command("gateway")
def gateway_server(
    port: int = typer.Option(18789, "--port", "-p"),
    host: str = typer.Option("127.0.0.1", "--host"),
):
    """Start the gateway server for IDE extensions (Kiro, VS Code)."""
    config = load_config()
    config.ensure_workspace()
    
    from .gateway import GatewayServer
    console.print(f"\n[bold cyan]🔌 agent_Farabi Gateway Server[/bold cyan]")
    console.print(f"[italic]Your autonomous AI agent that works for you.[/italic]")
    console.print(f"\nThis server enables IDE extensions to communicate with agent_Farabi.")
    console.print(f"\n[bold]WebSocket:[/bold] ws://{host}:{port}")
    console.print(f"[dim]Press Ctrl+C to stop — Sent with ❤️ by agent_Farabi[/dim]\n")
    GatewayServer(workspace_dir=config.workspace_dir, host=host, port=port).start(blocking=True)


# ==================== Integration Commands ====================
@integrations_app.command("status")
def integrations_status():
    """Show status of all integrations."""
    config = load_config()
    config.ensure_workspace()
    from .dashboard.unified import UnifiedDataAggregator
    status = UnifiedDataAggregator(config.workspace_dir / "credentials").get_integration_status()
    table = Table(title="Integration Status")
    table.add_column("Integration", style="cyan")
    table.add_column("Configured", style="yellow")
    table.add_column("Authenticated", style="green")
    table.add_column("Info", style="dim")
    for name, info in status.items():
        extra = ""
        if info.get("unread_count"):
            extra = f"{info['unread_count']} unread"
        elif info.get("team"):
            extra = info["team"]
        table.add_row(
            name.replace("_", " ").title(),
            "✅" if info.get("configured") else "❌",
            "✅" if info.get("authenticated") else "❌",
            extra
        )
    console.print(table)


@integrations_app.command("setup-google")
def setup_google():
    """Set up Google Calendar integration."""
    config = load_config()
    config.ensure_workspace()
    creds_dir = config.workspace_dir / "credentials"
    creds_dir.mkdir(exist_ok=True)
    console.print("\n[bold]Google Calendar Setup[/bold]\n")
    console.print("1. Go to https://console.cloud.google.com/")
    console.print("2. Create a project and enable Google Calendar API")
    console.print("3. Create OAuth 2.0 credentials (Desktop app)")
    console.print(f"4. Save JSON as: {creds_dir / 'google_credentials.json'}\n")
    if (creds_dir / "google_credentials.json").exists():
        try:
            from .integrations.google_calendar import GoogleCalendarIntegration
            GoogleCalendarIntegration(creds_dir).authenticate()
            console.print("[green]✅ Authentication successful![/green]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")


@integrations_app.command("setup-gmail")
def setup_gmail():
    """Set up Gmail integration."""
    config = load_config()
    config.ensure_workspace()
    creds_dir = config.workspace_dir / "credentials"
    creds_dir.mkdir(exist_ok=True)
    console.print("\n[bold]Gmail Setup[/bold]\n")
    console.print("1. Go to https://console.cloud.google.com/")
    console.print("2. Create a project and enable Gmail API")
    console.print("3. Create OAuth 2.0 credentials (Desktop app)")
    console.print(f"4. Save JSON as: {creds_dir / 'google_credentials.json'}\n")
    console.print("[dim]Note: You can use the same credentials file for both Gmail and Google Calendar[/dim]\n")
    if (creds_dir / "google_credentials.json").exists():
        try:
            from .integrations.gmail import GmailIntegration
            gmail = GmailIntegration(creds_dir)
            if gmail.authenticate():
                console.print("[green]✅ Gmail authentication successful![/green]")
                unread = gmail.get_unread_count()
                console.print(f"[dim]You have {unread} unread emails[/dim]")
            else:
                console.print("[red]Authentication failed[/red]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
    else:
        console.print(f"[yellow]Credentials file not found. Please save it to:[/yellow]")
        console.print(f"  {creds_dir / 'google_credentials.json'}")


@integrations_app.command("setup-outlook")
def setup_outlook(client_id: str = typer.Option(..., prompt=True), client_secret: str = typer.Option(..., prompt=True, hide_input=True), tenant_id: str = typer.Option("common")):
    """Set up Microsoft Outlook integration."""
    config = load_config()
    config.ensure_workspace()
    try:
        from .integrations.outlook import OutlookIntegration
        outlook = OutlookIntegration(config.workspace_dir / "credentials")
        outlook.configure(client_id, client_secret, tenant_id)
        console.print("[green]✅ Credentials saved[/green]")
        auth_url = outlook.authenticate()
        if auth_url != "Already authenticated":
            console.print(f"\nOpen this URL to authenticate:\n{auth_url}\n")
            outlook.complete_auth(Prompt.ask("Paste the callback URL"))
        console.print("[green]✅ Authentication successful![/green]")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")


@integrations_app.command("setup-slack")
def setup_slack(bot_token: str = typer.Option(..., prompt=True), app_token: str = typer.Option(None)):
    """Set up Slack integration."""
    config = load_config()
    config.ensure_workspace()
    try:
        from .integrations.slack import SlackIntegration
        slack = SlackIntegration(config.workspace_dir / "credentials")
        slack.configure(bot_token, app_token)
        result = slack.test_connection()
        console.print(f"[green]✅ Connected to workspace: {result.get('team')}[/green]" if result.get("ok") else f"[red]Connection failed: {result.get('error')}[/red]")
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")


# ==================== Instance Commands ====================
@instances_app.command("list")
def instances_list():
    """List all agent instances."""
    config = load_config()
    config.ensure_workspace()
    from .gateway import InstanceManager
    instances = InstanceManager(config.workspace_dir).list_instances()
    if not instances:
        console.print("[dim]No instances. Create one with: farabi instances create <name>[/dim]")
        return
    table = Table(title="Agent Instances")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Status", style="yellow")
    table.add_column("Messages", style="green")
    for inst in instances:
        table.add_row(inst["id"], inst["name"], inst["status"], str(inst.get("message_count", 0)))
    console.print(table)


@instances_app.command("create")
def instances_create(name: str = typer.Argument(...), model: str = typer.Option(None, "--model"), region: str = typer.Option(None, "--region")):
    """Create a new agent instance."""
    config = load_config()
    config.ensure_workspace()
    from .gateway import InstanceManager
    inst_config = {}
    if model:
        inst_config["model_id"] = model
    if region:
        inst_config["region"] = region
    instance = InstanceManager(config.workspace_dir).create_instance(name, inst_config)
    console.print(f"[green]✅ Created instance: {instance.name} ({instance.id})[/green]")


@instances_app.command("start")
def instances_start(instance_id: str = typer.Argument(...)):
    """Start an agent instance."""
    config = load_config()
    from .gateway import InstanceManager
    console.print(f"[green]✅ Started instance: {instance_id}[/green]" if InstanceManager(config.workspace_dir).start_instance(instance_id) else f"[red]Failed to start instance[/red]")


@instances_app.command("stop")
def instances_stop(instance_id: str = typer.Argument(...)):
    """Stop an agent instance."""
    config = load_config()
    from .gateway import InstanceManager
    console.print(f"[green]✅ Stopped instance: {instance_id}[/green]" if InstanceManager(config.workspace_dir).stop_instance(instance_id) else f"[red]Failed to stop instance[/red]")


@instances_app.command("delete")
def instances_delete(instance_id: str = typer.Argument(...), force: bool = typer.Option(False, "--force", "-f")):
    """Delete an agent instance."""
    config = load_config()
    if not force and Prompt.ask(f"Delete instance {instance_id}?", choices=["y", "n"], default="n") != "y":
        return
    from .gateway import InstanceManager
    console.print(f"[green]✅ Deleted instance: {instance_id}[/green]" if InstanceManager(config.workspace_dir).delete_instance(instance_id) else f"[red]Instance not found[/red]")


@instances_app.command("chat")
def instances_chat(instance_id: str = typer.Argument(...)):
    """Chat with a specific instance."""
    config = load_config()
    from .gateway import InstanceManager
    manager = InstanceManager(config.workspace_dir)
    instance = manager.get_instance(instance_id)
    if not instance:
        console.print(f"[red]Instance not found: {instance_id}[/red]")
        return
    if instance.status != "running":
        manager.start_instance(instance_id)
    console.print(f"\n[bold]Chatting with: {instance.name}[/bold]\nType /quit to exit\n")
    while True:
        try:
            user_input = Prompt.ask("[bold blue]You[/bold blue]")
            if user_input.strip().lower() in ("/quit", "/exit", "/q"):
                break
            if not user_input.strip():
                continue
            result = manager.send_message(instance_id, user_input)
            console.print(f"[red]Error: {result['error']}[/red]" if "error" in result else f"\n[bold green]agent_Farabi:[/bold green] {result.get('text', '')}\n")
        except KeyboardInterrupt:
            break
    console.print("[yellow]Goodbye![/yellow]")


# ==================== Skills Commands ====================
@skills_app.command("list")
def skills_list(category: str = typer.Option(None, "--category", "-c"), all_skills: bool = typer.Option(False, "--all", "-a")):
    """List available skills."""
    config = load_config()
    from .skills import SkillRegistry
    registry = SkillRegistry(config.workspace_dir)
    registry.initialize()
    skills = registry.list_skills()
    if category:
        skills = [s for s in skills if s["category"] == category]
    if not all_skills:
        skills = [s for s in skills if s["enabled"]]
    if not skills:
        console.print("[dim]No skills found.[/dim]")
        return
    table = Table(title="Agent Skills")
    table.add_column("Name", style="cyan")
    table.add_column("Category", style="yellow")
    table.add_column("Status", style="green")
    table.add_column("Description")
    for skill in sorted(skills, key=lambda s: (s["category"], s["name"])):
        table.add_row(skill["name"], skill["category"], "[green]✓[/green]" if skill["enabled"] else "[dim]disabled[/dim]", skill["description"][:50])
    console.print(table)
    console.print(f"\n[dim]Categories: {', '.join(sorted(set(s['category'] for s in skills)))}[/dim]")


@skills_app.command("info")
def skills_info(name: str = typer.Argument(...)):
    """Show detailed information about a skill."""
    config = load_config()
    from .skills import SkillRegistry
    registry = SkillRegistry(config.workspace_dir)
    registry.initialize()
    skill = registry.get_skill(name)
    if not skill:
        console.print(f"[red]Skill not found: {name}[/red]")
        raise typer.Exit(1)
    console.print(f"\n[bold cyan]{skill.name}[/bold cyan] v{skill.version}")
    console.print(f"[dim]Category: {skill.category}[/dim]")
    console.print(f"\n{skill.description}\n")
    console.print(f"[bold]Status:[/bold] {'[green]Enabled[/green]' if skill.enabled else '[dim]Disabled[/dim]'}")


@skills_app.command("enable")
def skills_enable(name: str = typer.Argument(...)):
    """Enable a skill."""
    config = load_config()
    from .skills import SkillRegistry
    registry = SkillRegistry(config.workspace_dir)
    registry.initialize()
    console.print(f"[green]✅ Enabled skill: {name}[/green]" if registry.enable_skill(name) else f"[red]Skill not found: {name}[/red]")


@skills_app.command("disable")
def skills_disable(name: str = typer.Argument(...)):
    """Disable a skill."""
    config = load_config()
    from .skills import SkillRegistry
    registry = SkillRegistry(config.workspace_dir)
    registry.initialize()
    console.print(f"[green]✅ Disabled skill: {name}[/green]" if registry.disable_skill(name) else f"[red]Skill not found: {name}[/red]")


@skills_app.command("categories")
def skills_categories():
    """List skill categories."""
    config = load_config()
    from .skills import SkillRegistry
    registry = SkillRegistry(config.workspace_dir)
    registry.initialize()
    skills = registry.list_skills()
    categories = {}
    for skill in skills:
        categories.setdefault(skill["category"], []).append(skill)
    table = Table(title="Skill Categories")
    table.add_column("Category", style="cyan")
    table.add_column("Skills", style="yellow")
    table.add_column("Enabled", style="green")
    for cat in sorted(categories.keys()):
        enabled = sum(1 for s in categories[cat] if s["enabled"])
        table.add_row(cat, str(len(categories[cat])), f"{enabled}/{len(categories[cat])}")
    console.print(table)


@skills_app.command("reload")
def skills_reload():
    """Reload all skills from disk."""
    config = load_config()
    from .skills import SkillRegistry
    registry = SkillRegistry(config.workspace_dir)
    registry.initialize()
    registry.reload_skills()
    console.print(f"[green]✅ Reloaded {len(registry.list_skills())} skills ({len(registry.get_enabled_skills())} enabled)[/green]")


# ==================== Memory Commands ====================
@memory_app.command("stats")
def memory_stats():
    """Show memory statistics."""
    config = load_config()
    config.ensure_workspace()
    from .memory import MemoryManager
    manager = MemoryManager(config.workspace_dir)
    stats = manager.get_stats()
    console.print("\n[bold]Memory Statistics[/bold]\n")
    console.print(f"Total memories: {stats['total_memories']}")
    console.print(f"Average importance: {stats['average_importance']}")
    if stats['by_type']:
        console.print("\nBy type:")
        for mem_type, count in stats['by_type'].items():
            console.print(f"  {mem_type}: {count}")


@memory_app.command("list")
def memory_list(mem_type: str = typer.Option(None, "--type", "-t"), limit: int = typer.Option(20, "--limit", "-n")):
    """List stored memories."""
    config = load_config()
    config.ensure_workspace()
    from .memory import MemoryManager, MemoryType
    manager = MemoryManager(config.workspace_dir)
    
    mt = MemoryType(mem_type) if mem_type else None
    memories = manager.recall(mem_type=mt, limit=limit)
    
    if not memories:
        console.print("[dim]No memories found.[/dim]")
        return
    
    table = Table(title="Agent Memories")
    table.add_column("ID", style="cyan")
    table.add_column("Type", style="yellow")
    table.add_column("Content")
    table.add_column("Importance", style="green")
    
    for mem in memories:
        table.add_row(mem.id[:8], mem.type.value, mem.content[:50] + "..." if len(mem.content) > 50 else mem.content, f"{mem.importance:.2f}")
    console.print(table)


@memory_app.command("add")
def memory_add(content: str = typer.Argument(...), mem_type: str = typer.Option("fact", "--type", "-t"), importance: float = typer.Option(0.5, "--importance", "-i")):
    """Add a new memory."""
    config = load_config()
    config.ensure_workspace()
    from .memory import MemoryManager, MemoryType
    manager = MemoryManager(config.workspace_dir)
    memory = manager.remember(content, MemoryType(mem_type), importance=importance)
    console.print(f"[green]✅ Added memory: {memory.id}[/green]")


@memory_app.command("forget")
def memory_forget(memory_id: str = typer.Argument(...)):
    """Remove a memory."""
    config = load_config()
    from .memory import MemoryManager
    manager = MemoryManager(config.workspace_dir)
    if manager.forget(memory_id):
        console.print(f"[green]✅ Removed memory: {memory_id}[/green]")
    else:
        console.print(f"[red]Memory not found: {memory_id}[/red]")


@memory_app.command("consolidate")
def memory_consolidate(days: int = typer.Option(7, "--days", "-d")):
    """Consolidate old, low-importance memories."""
    config = load_config()
    from .memory import MemoryManager
    manager = MemoryManager(config.workspace_dir)
    deleted = manager.consolidate(older_than_days=days)
    console.print(f"[green]✅ Consolidated {deleted} memories[/green]")


# ==================== Channel Commands ====================
@channels_app.command("status")
def channels_status():
    """Show status of all messaging channels."""
    config = load_config()
    config.ensure_workspace()
    from .channels import ChannelRouter, ChannelType
    router = ChannelRouter(config.workspace_dir / "credentials")
    status = router.get_channel_status()
    
    table = Table(title="Messaging Channels")
    table.add_column("Channel", style="cyan")
    table.add_column("Configured", style="yellow")
    table.add_column("Connected", style="green")
    
    for channel, info in status.items():
        table.add_row(channel, "✅" if info.get("configured") else "❌", "✅" if info.get("connected") else "❌")
    console.print(table)


@channels_app.command("setup-telegram")
def setup_telegram(bot_token: str = typer.Option(..., prompt=True, hide_input=True)):
    """Set up Telegram bot integration."""
    config = load_config()
    config.ensure_workspace()
    from .channels import TelegramChannel
    channel = TelegramChannel(config.workspace_dir / "credentials")
    channel.configure(bot_token)
    console.print("[green]✅ Telegram configured[/green]")
    console.print("\nTo start receiving messages, run: farabi channels start telegram")


@channels_app.command("setup-discord")
def setup_discord(bot_token: str = typer.Option(..., prompt=True, hide_input=True)):
    """Set up Discord bot integration."""
    config = load_config()
    config.ensure_workspace()
    from .channels import DiscordChannel
    channel = DiscordChannel(config.workspace_dir / "credentials")
    channel.configure(bot_token)
    console.print("[green]✅ Discord configured[/green]")
    console.print("\nTo start receiving messages, run: farabi channels start discord")


@channels_app.command("setup-whatsapp")
def setup_whatsapp(access_token: str = typer.Option(..., prompt=True, hide_input=True), phone_number_id: str = typer.Option(..., prompt=True)):
    """Set up WhatsApp Business API integration."""
    config = load_config()
    config.ensure_workspace()
    from .channels import WhatsAppChannel
    channel = WhatsAppChannel(config.workspace_dir / "credentials")
    channel.configure(access_token, phone_number_id)
    console.print("[green]✅ WhatsApp configured[/green]")


# ==================== Heartbeat Commands ====================
@heartbeat_app.command("list")
def heartbeat_list():
    """List all heartbeat tasks."""
    config = load_config()
    config.ensure_workspace()
    from .heartbeat import HeartbeatScheduler
    scheduler = HeartbeatScheduler(config.workspace_dir)
    tasks = scheduler.list_tasks()
    
    if not tasks:
        console.print("[dim]No heartbeat tasks. Create one with: farabi heartbeat add[/dim]")
        return
    
    table = Table(title="Heartbeat Tasks")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Trigger", style="yellow")
    table.add_column("Status", style="green")
    table.add_column("Runs")
    
    for task in tasks:
        table.add_row(task["id"], task["name"], task["trigger_type"], "✅" if task["enabled"] else "❌", str(task["run_count"]))
    console.print(table)


@heartbeat_app.command("add")
def heartbeat_add(name: str = typer.Argument(...), action: str = typer.Option(..., "--action", "-a", help="Prompt to send to agent"), interval: int = typer.Option(60, "--interval", "-i", help="Minutes between runs")):
    """Add a new heartbeat task."""
    config = load_config()
    config.ensure_workspace()
    from .heartbeat import HeartbeatScheduler, TriggerType
    scheduler = HeartbeatScheduler(config.workspace_dir)
    task = scheduler.add_interval_check(name, interval, action)
    console.print(f"[green]✅ Added heartbeat task: {task.name} ({task.id})[/green]")


@heartbeat_app.command("add-daily")
def heartbeat_add_daily(name: str = typer.Argument(...), action: str = typer.Option(..., "--action", "-a"), hour: int = typer.Option(9, "--hour"), minute: int = typer.Option(0, "--minute")):
    """Add a daily heartbeat task."""
    config = load_config()
    config.ensure_workspace()
    from .heartbeat import HeartbeatScheduler
    scheduler = HeartbeatScheduler(config.workspace_dir)
    task = scheduler.add_daily_reminder(name, hour, minute, action)
    console.print(f"[green]✅ Added daily task: {task.name} at {hour:02d}:{minute:02d}[/green]")


@heartbeat_app.command("remove")
def heartbeat_remove(task_id: str = typer.Argument(...)):
    """Remove a heartbeat task."""
    config = load_config()
    from .heartbeat import HeartbeatScheduler
    scheduler = HeartbeatScheduler(config.workspace_dir)
    if scheduler.remove_task(task_id):
        console.print(f"[green]✅ Removed task: {task_id}[/green]")
    else:
        console.print(f"[red]Task not found: {task_id}[/red]")


@heartbeat_app.command("enable")
def heartbeat_enable(task_id: str = typer.Argument(...)):
    """Enable a heartbeat task."""
    config = load_config()
    from .heartbeat import HeartbeatScheduler
    scheduler = HeartbeatScheduler(config.workspace_dir)
    if scheduler.enable_task(task_id):
        console.print(f"[green]✅ Enabled task: {task_id}[/green]")
    else:
        console.print(f"[red]Task not found: {task_id}[/red]")


@heartbeat_app.command("disable")
def heartbeat_disable(task_id: str = typer.Argument(...)):
    """Disable a heartbeat task."""
    config = load_config()
    from .heartbeat import HeartbeatScheduler
    scheduler = HeartbeatScheduler(config.workspace_dir)
    if scheduler.disable_task(task_id):
        console.print(f"[green]✅ Disabled task: {task_id}[/green]")
    else:
        console.print(f"[red]Task not found: {task_id}[/red]")


# ==================== Shell Commands ====================
@shell_app.command("exec")
def shell_exec(command: str = typer.Argument(...), cwd: str = typer.Option(None, "--cwd", "-C"), timeout: int = typer.Option(60, "--timeout", "-t")):
    """Execute a shell command."""
    import asyncio
    config = load_config()
    config.ensure_workspace()
    from .tools import ShellExecutor
    executor = ShellExecutor(config.workspace_dir, sandbox_mode=config.security.sandbox_mode)
    result = asyncio.run(executor.execute(command, cwd=cwd, timeout=timeout))
    
    if result.returncode == 0:
        console.print(result.stdout)
    else:
        console.print(f"[red]Exit code: {result.returncode}[/red]")
        if result.stderr:
            console.print(f"[red]{result.stderr}[/red]")
        if result.stdout:
            console.print(result.stdout)


@shell_app.command("approve")
def shell_approve(pattern: str = typer.Argument(...)):
    """Approve a command pattern for execution."""
    config = load_config()
    config.ensure_workspace()
    from .tools import ShellExecutor
    executor = ShellExecutor(config.workspace_dir)
    executor.approve(pattern)
    console.print(f"[green]✅ Approved pattern: {pattern}[/green]")


@shell_app.command("approvals")
def shell_approvals():
    """List approved command patterns."""
    config = load_config()
    config.ensure_workspace()
    from .tools import ShellExecutor
    executor = ShellExecutor(config.workspace_dir)
    approvals = executor.list_approvals()
    
    if not approvals:
        console.print("[dim]No custom approvals. Default safe commands are always allowed.[/dim]")
        return
    
    table = Table(title="Approved Commands")
    table.add_column("Pattern", style="cyan")
    table.add_column("Approved", style="yellow")
    table.add_column("Uses", style="green")
    
    for a in approvals:
        table.add_row(a["pattern"], a["approved_at"][:10], str(a["use_count"]))
    console.print(table)


@shell_app.command("revoke")
def shell_revoke(pattern: str = typer.Argument(...)):
    """Revoke a command approval."""
    config = load_config()
    from .tools import ShellExecutor
    executor = ShellExecutor(config.workspace_dir)
    if executor.revoke(pattern):
        console.print(f"[green]✅ Revoked: {pattern}[/green]")
    else:
        console.print(f"[red]Pattern not found: {pattern}[/red]")


# ==================== Git Commands ====================
@git_app.command("status")
def git_status(path: str = typer.Option(".", "--path", "-p")):
    """Show git repository status."""
    import asyncio
    from .tools import GitTools
    git = GitTools(Path(path).resolve())
    status = asyncio.run(git.status())
    
    console.print(f"\n[bold]Branch:[/bold] {status.branch}")
    if status.ahead or status.behind:
        console.print(f"[dim]↑{status.ahead} ↓{status.behind}[/dim]")
    
    if status.staged:
        console.print(f"\n[green]Staged ({len(status.staged)}):[/green]")
        for f in status.staged[:10]:
            console.print(f"  {f}")
    
    if status.modified:
        console.print(f"\n[yellow]Modified ({len(status.modified)}):[/yellow]")
        for f in status.modified[:10]:
            console.print(f"  {f}")
    
    if status.untracked:
        console.print(f"\n[dim]Untracked ({len(status.untracked)}):[/dim]")
        for f in status.untracked[:5]:
            console.print(f"  {f}")


@git_app.command("log")
def git_log(count: int = typer.Option(10, "--count", "-n"), path: str = typer.Option(".", "--path", "-p")):
    """Show recent commits."""
    import asyncio
    from .tools import GitTools
    git = GitTools(Path(path).resolve())
    commits = asyncio.run(git.log(count=count))
    
    for commit in commits:
        console.print(f"[cyan]{commit.short_hash}[/cyan] {commit.message[:60]}")
        console.print(f"  [dim]{commit.author} - {commit.date[:10]}[/dim]")


@git_app.command("diff")
def git_diff(ref: str = typer.Option(None, "--ref", "-r"), staged: bool = typer.Option(False, "--staged", "-s"), path: str = typer.Option(".", "--path", "-p")):
    """Show diff output."""
    import asyncio
    from .tools import GitTools
    git = GitTools(Path(path).resolve())
    diff = asyncio.run(git.diff(ref=ref, staged=staged))
    console.print(diff)


@git_app.command("branches")
def git_branches(all_branches: bool = typer.Option(False, "--all", "-a"), path: str = typer.Option(".", "--path", "-p")):
    """List branches."""
    import asyncio
    from .tools import GitTools
    git = GitTools(Path(path).resolve())
    branches = asyncio.run(git.branches(all_branches=all_branches))
    
    for branch in branches:
        prefix = "* " if branch.is_current else "  "
        style = "green" if branch.is_current else ("dim" if branch.is_remote else "")
        console.print(f"[{style}]{prefix}{branch.name}[/{style}]")


# ==================== Research Commands ====================
@research_app.command("search")
def research_search(query: str = typer.Argument(...), limit: int = typer.Option(10, "--limit", "-n")):
    """Search the web."""
    import asyncio
    from .tools import WebTools
    web = WebTools()
    results = asyncio.run(web.search_duckduckgo(query, max_results=limit))
    
    for r in results:
        console.print(f"\n[cyan]{r.title}[/cyan]")
        console.print(f"[dim]{r.url}[/dim]")
        console.print(r.snippet[:200])


@research_app.command("fetch")
def research_fetch(url: str = typer.Argument(...)):
    """Fetch and display web page content."""
    import asyncio
    from .tools import WebTools
    web = WebTools()
    page = asyncio.run(web.fetch_page(url))
    
    if page:
        console.print(f"\n[bold]{page.title}[/bold]\n")
        console.print(page.content[:2000])
        if len(page.content) > 2000:
            console.print("\n[dim]... content truncated[/dim]")
    else:
        console.print("[red]Failed to fetch URL[/red]")


@research_app.command("deep")
def research_deep(query: str = typer.Argument(...), depth: int = typer.Option(2, "--depth", "-d")):
    """Perform deep research on a topic."""
    import asyncio
    config = load_config()
    config.ensure_workspace()
    from .tools import ResearchTools
    tools = ResearchTools(config.workspace_dir)
    
    console.print(f"[dim]Researching: {query}...[/dim]")
    report = asyncio.run(tools.deep_research(query, depth=depth))
    
    console.print(f"\n[bold]Research Report: {query}[/bold]")
    console.print(f"Sources: {len(report.sources)} | Confidence: {report.confidence:.0%}\n")
    
    console.print("[bold]Key Findings:[/bold]")
    for i, finding in enumerate(report.key_findings[:5], 1):
        console.print(f"  {i}. {finding[:100]}...")
    
    console.print(f"\n[dim]Report saved to workspace/research/[/dim]")


@research_app.command("reports")
def research_reports():
    """List saved research reports."""
    config = load_config()
    config.ensure_workspace()
    from .tools import ResearchTools
    tools = ResearchTools(config.workspace_dir)
    reports = tools.list_reports()
    
    if not reports:
        console.print("[dim]No research reports found.[/dim]")
        return
    
    table = Table(title="Research Reports")
    table.add_column("Date", style="cyan")
    table.add_column("Query")
    table.add_column("Sources", style="green")
    
    for r in reports[:20]:
        table.add_row(r["created_at"][:10], r["query"][:40], str(r["sources_count"]))
    console.print(table)


# ==================== Marketplace Commands ====================
@marketplace_app.command("search")
def marketplace_search(query: str = typer.Argument(...), category: str = typer.Option(None, "--category", "-c")):
    """Search for skills in the marketplace."""
    import asyncio
    config = load_config()
    config.ensure_workspace()
    from .marketplace import SkillsMarketplace
    marketplace = SkillsMarketplace(config.workspace_dir)
    
    results = asyncio.run(marketplace.search(query, category=category))
    
    if not results:
        console.print(f"[dim]No skills found for: {query}[/dim]")
        return
    
    table = Table(title=f"Marketplace Results: {query}")
    table.add_column("Name", style="cyan")
    table.add_column("Version", style="yellow")
    table.add_column("Category")
    table.add_column("Downloads", style="green")
    table.add_column("Rating")
    
    for skill in results:
        table.add_row(
            skill["name"],
            skill.get("version", "1.0.0"),
            skill.get("category", "general"),
            str(skill.get("downloads", 0)),
            f"{'★' * int(skill.get('rating', 0))}{'☆' * (5 - int(skill.get('rating', 0)))}"
        )
    console.print(table)


@marketplace_app.command("install")
def marketplace_install(skill_name: str = typer.Argument(...), version: str = typer.Option(None, "--version", "-v")):
    """Install a skill from the marketplace."""
    import asyncio
    config = load_config()
    config.ensure_workspace()
    from .marketplace import SkillsMarketplace
    marketplace = SkillsMarketplace(config.workspace_dir)
    
    console.print(f"[dim]Installing {skill_name}...[/dim]")
    result = asyncio.run(marketplace.install(skill_name, version=version))
    
    if result.get("success"):
        console.print(f"[green]✅ Installed: {skill_name} v{result.get('version', '1.0.0')}[/green]")
    else:
        console.print(f"[red]Failed to install: {result.get('error', 'Unknown error')}[/red]")


@marketplace_app.command("publish")
def marketplace_publish(skill_path: str = typer.Argument(...)):
    """Publish a skill to the marketplace."""
    import asyncio
    config = load_config()
    config.ensure_workspace()
    from .marketplace import SkillPublisher
    publisher = SkillPublisher(config.workspace_dir)
    
    console.print(f"[dim]Publishing skill from {skill_path}...[/dim]")
    result = asyncio.run(publisher.publish(Path(skill_path)))
    
    if result.get("success"):
        console.print(f"[green]✅ Published: {result.get('name')} v{result.get('version')}[/green]")
        console.print(f"[dim]URL: {result.get('url', 'N/A')}[/dim]")
    else:
        console.print(f"[red]Failed to publish: {result.get('error', 'Unknown error')}[/red]")


@marketplace_app.command("list")
def marketplace_list_installed():
    """List installed marketplace skills."""
    config = load_config()
    config.ensure_workspace()
    from .marketplace import SkillsMarketplace
    marketplace = SkillsMarketplace(config.workspace_dir)
    
    installed = marketplace.list_installed()
    
    if not installed:
        console.print("[dim]No marketplace skills installed.[/dim]")
        return
    
    table = Table(title="Installed Marketplace Skills")
    table.add_column("Name", style="cyan")
    table.add_column("Version", style="yellow")
    table.add_column("Installed", style="green")
    
    for skill in installed:
        table.add_row(skill["name"], skill["version"], skill.get("installed_at", "")[:10])
    console.print(table)


@marketplace_app.command("update")
def marketplace_update(skill_name: str = typer.Argument(None)):
    """Update installed marketplace skills."""
    import asyncio
    config = load_config()
    config.ensure_workspace()
    from .marketplace import SkillsMarketplace
    marketplace = SkillsMarketplace(config.workspace_dir)
    
    if skill_name:
        result = asyncio.run(marketplace.update(skill_name))
        if result.get("updated"):
            console.print(f"[green]✅ Updated: {skill_name} to v{result.get('version')}[/green]")
        else:
            console.print(f"[dim]{skill_name} is already up to date[/dim]")
    else:
        results = asyncio.run(marketplace.update_all())
        updated = [r for r in results if r.get("updated")]
        console.print(f"[green]✅ Updated {len(updated)} skills[/green]")


# ==================== Gmail Commands ====================
@integrations_app.command("setup-gmail")
def setup_gmail():
    """Set up Gmail integration."""
    config = load_config()
    config.ensure_workspace()
    creds_dir = config.workspace_dir / "credentials"
    creds_dir.mkdir(exist_ok=True)
    
    console.print("\n[bold]Gmail Setup[/bold]\n")
    console.print("1. Go to https://console.cloud.google.com/")
    console.print("2. Create a project and enable Gmail API")
    console.print("3. Create OAuth 2.0 credentials (Desktop app)")
    console.print(f"4. Save JSON as: {creds_dir / 'google_credentials.json'}\n")
    console.print("[dim]Note: You can use the same credentials file for both Gmail and Google Calendar[/dim]\n")
    
    if (creds_dir / "google_credentials.json").exists():
        try:
            from .integrations.gmail import GmailIntegration
            gmail = GmailIntegration(creds_dir)
            if gmail.authenticate():
                console.print("[green]✅ Gmail authentication successful![/green]")
                unread = gmail.get_unread_count()
                console.print(f"[dim]You have {unread} unread emails[/dim]")
            else:
                console.print("[red]Authentication failed[/red]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")
    else:
        console.print(f"[yellow]Place credentials file at: {creds_dir / 'google_credentials.json'}[/yellow]")


# ==================== Wizard Command ====================
@app.command()
def wizard():
    """Interactive setup wizard for first-time configuration."""
    config = load_config()
    config.ensure_workspace()
    
    from .onboarding import OnboardingWizard
    wiz = OnboardingWizard(config.workspace_dir)
    
    # Use the wizard's built-in interactive mode
    wiz.run_interactive(console)


# ==================== Provider Commands ====================
@app.command()
def providers():
    """List available LLM providers and their status."""
    from .providers import ProviderRegistry
    
    available = ProviderRegistry.list_available()
    
    table = Table(title="LLM Providers")
    table.add_column("Provider", style="cyan")
    table.add_column("Configured", style="yellow")
    table.add_column("Model")
    
    for p in available:
        status = "✅" if p.get("configured") else "❌"
        model = p.get("model", p.get("error", "N/A"))
        table.add_row(p["name"], status, str(model)[:40])
    
    console.print(table)
    console.print("\n[dim]Use 'farabi wizard' to configure providers[/dim]")


# ==================== Webhook Commands ====================
@webhooks_app.command("list")
def webhooks_list():
    """List all registered webhooks."""
    config = load_config()
    config.ensure_workspace()
    from .events import WebhookServer
    server = WebhookServer(config.workspace_dir)
    webhooks = server.list_webhooks()
    
    if not webhooks:
        console.print("[dim]No webhooks registered. Create one with: farabi webhooks create[/dim]")
        return
    
    table = Table(title="Webhooks")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Path", style="yellow")
    table.add_column("Source")
    table.add_column("Status", style="green")
    
    for wh in webhooks:
        table.add_row(
            wh["id"],
            wh["name"],
            wh["path"],
            wh["source_type"],
            "✅" if wh["enabled"] else "❌"
        )
    console.print(table)


@webhooks_app.command("create")
def webhooks_create(
    name: str = typer.Argument(...),
    path: str = typer.Option(..., "--path", "-p", help="URL path like /webhooks/github"),
    source: str = typer.Option("custom", "--source", "-s", help="Source type: github, gitlab, slack, stripe, custom"),
    secret: str = typer.Option("", "--secret", help="Secret for signature verification"),
    action: str = typer.Option("", "--action", "-a", help="Agent action to trigger"),
):
    """Create a new webhook endpoint."""
    config = load_config()
    config.ensure_workspace()
    from .events import WebhookServer
    server = WebhookServer(config.workspace_dir)
    
    webhook = server.register_webhook(name, path, source, secret, action)
    url = server.get_webhook_url(webhook.id)
    
    console.print(f"[green]✅ Created webhook: {name}[/green]")
    console.print(f"[dim]ID: {webhook.id}[/dim]")
    console.print(f"[dim]URL: {url}[/dim]")


@webhooks_app.command("delete")
def webhooks_delete(webhook_id: str = typer.Argument(...)):
    """Delete a webhook."""
    config = load_config()
    from .events import WebhookServer
    server = WebhookServer(config.workspace_dir)
    
    if server.unregister_webhook(webhook_id):
        console.print(f"[green]✅ Deleted webhook: {webhook_id}[/green]")
    else:
        console.print(f"[red]Webhook not found: {webhook_id}[/red]")


@webhooks_app.command("url")
def webhooks_url(webhook_id: str = typer.Argument(...)):
    """Get the URL for a webhook."""
    config = load_config()
    from .events import WebhookServer
    server = WebhookServer(config.workspace_dir)
    
    url = server.get_webhook_url(webhook_id)
    if url:
        console.print(f"Webhook URL: [cyan]{url}[/cyan]")
    else:
        console.print(f"[red]Webhook not found: {webhook_id}[/red]")


@webhooks_app.command("start")
def webhooks_start(port: int = typer.Option(8765, "--port", "-p"), host: str = typer.Option("127.0.0.1", "--host")):
    """Start the webhook server."""
    import asyncio
    config = load_config()
    config.ensure_workspace()
    from .events import WebhookServer
    server = WebhookServer(config.workspace_dir, host=host, port=port)
    
    console.print(f"[bold]Starting Webhook Server[/bold]")
    console.print(f"URL: http://{host}:{port}")
    console.print("Press Ctrl+C to stop\n")
    
    try:
        asyncio.run(server.start())
    except KeyboardInterrupt:
        console.print("\n[yellow]Webhook server stopped[/yellow]")


# ==================== Trigger Commands ====================
@triggers_app.command("list")
def triggers_list():
    """List all automation triggers."""
    config = load_config()
    config.ensure_workspace()
    from .events import TriggerManager
    manager = TriggerManager(config.workspace_dir)
    triggers = manager.list_triggers()
    
    if not triggers:
        console.print("[dim]No triggers configured. Create one with: farabi triggers create[/dim]")
        return
    
    table = Table(title="Automation Triggers")
    table.add_column("ID", style="cyan")
    table.add_column("Name")
    table.add_column("Events", style="yellow")
    table.add_column("Fires", style="green")
    table.add_column("Status")
    
    for tr in triggers:
        table.add_row(
            tr["id"],
            tr["name"],
            ", ".join(tr["event_types"][:2]) + ("..." if len(tr["event_types"]) > 2 else ""),
            str(tr["fire_count"]),
            "✅" if tr["enabled"] else "❌"
        )
    console.print(table)


@triggers_app.command("create")
def triggers_create(
    name: str = typer.Argument(...),
    events: str = typer.Option(..., "--events", "-e", help="Comma-separated event types"),
    action: str = typer.Option(..., "--action", "-a", help="Agent action/prompt to execute"),
    cooldown: int = typer.Option(0, "--cooldown", "-c", help="Cooldown in seconds between fires"),
):
    """Create a new automation trigger."""
    config = load_config()
    config.ensure_workspace()
    from .events import TriggerManager, EventType, TriggerAction
    manager = TriggerManager(config.workspace_dir)
    
    # Parse event types
    event_types = []
    for e in events.split(","):
        e = e.strip()
        try:
            event_types.append(EventType(e))
        except ValueError:
            console.print(f"[yellow]Unknown event type: {e}[/yellow]")
    
    if not event_types:
        console.print("[red]No valid event types specified[/red]")
        return
    
    trigger = manager.create_trigger(
        name=name,
        description=f"Trigger for: {action[:50]}",
        event_types=event_types,
        actions=[TriggerAction(type="agent_prompt", config={"prompt": action})],
        cooldown_seconds=cooldown,
    )
    
    console.print(f"[green]✅ Created trigger: {name} ({trigger.id})[/green]")


@triggers_app.command("delete")
def triggers_delete(trigger_id: str = typer.Argument(...)):
    """Delete a trigger."""
    config = load_config()
    from .events import TriggerManager
    manager = TriggerManager(config.workspace_dir)
    
    if manager.delete_trigger(trigger_id):
        console.print(f"[green]✅ Deleted trigger: {trigger_id}[/green]")
    else:
        console.print(f"[red]Trigger not found: {trigger_id}[/red]")


@triggers_app.command("enable")
def triggers_enable(trigger_id: str = typer.Argument(...)):
    """Enable a trigger."""
    config = load_config()
    from .events import TriggerManager
    manager = TriggerManager(config.workspace_dir)
    
    if manager.enable_trigger(trigger_id):
        console.print(f"[green]✅ Enabled trigger: {trigger_id}[/green]")
    else:
        console.print(f"[red]Trigger not found: {trigger_id}[/red]")


@triggers_app.command("disable")
def triggers_disable(trigger_id: str = typer.Argument(...)):
    """Disable a trigger."""
    config = load_config()
    from .events import TriggerManager
    manager = TriggerManager(config.workspace_dir)
    
    if manager.disable_trigger(trigger_id):
        console.print(f"[green]✅ Disabled trigger: {trigger_id}[/green]")
    else:
        console.print(f"[red]Trigger not found: {trigger_id}[/red]")


@triggers_app.command("log")
def triggers_log(trigger_id: str = typer.Argument(None), limit: int = typer.Option(20, "--limit", "-n")):
    """Show trigger fire history."""
    config = load_config()
    from .events import TriggerManager
    manager = TriggerManager(config.workspace_dir)
    
    log = manager.get_fire_log(trigger_id, limit)
    
    if not log:
        console.print("[dim]No trigger fires recorded.[/dim]")
        return
    
    table = Table(title="Trigger Fire Log")
    table.add_column("Time", style="cyan")
    table.add_column("Trigger")
    table.add_column("Event", style="yellow")
    
    for entry in log:
        table.add_row(
            entry["timestamp"][:19],
            entry["trigger_name"],
            entry["event_type"]
        )
    console.print(table)


# ==================== Events Commands ====================
@events_app.command("log")
def events_log(event_type: str = typer.Option(None, "--type", "-t"), limit: int = typer.Option(50, "--limit", "-n")):
    """Show recent events."""
    config = load_config()
    config.ensure_workspace()
    from .events import EventDispatcher, EventType
    dispatcher = EventDispatcher(config.workspace_dir)
    
    et = None
    if event_type:
        try:
            et = EventType(event_type)
        except ValueError:
            console.print(f"[yellow]Unknown event type: {event_type}[/yellow]")
    
    log = dispatcher.get_event_log(et, limit)
    
    if not log:
        console.print("[dim]No events recorded.[/dim]")
        return
    
    table = Table(title="Event Log")
    table.add_column("Time", style="cyan")
    table.add_column("Type", style="yellow")
    table.add_column("Source")
    table.add_column("ID", style="dim")
    
    for event in log:
        table.add_row(
            event["timestamp"][:19],
            event["type"],
            event["source"],
            event["id"][:8]
        )
    console.print(table)


@events_app.command("types")
def events_types():
    """List available event types."""
    from .events import EventType
    
    console.print("\n[bold]Available Event Types[/bold]\n")
    
    categories = {}
    for et in EventType:
        cat = et.value.split(".")[0]
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(et.value)
    
    for cat, types in sorted(categories.items()):
        console.print(f"[cyan]{cat}[/cyan]")
        for t in types:
            console.print(f"  • {t}")
        console.print()


def main():
    app()


if __name__ == "__main__":
    main()
