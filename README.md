# Agent Farabi

An autonomous AI agent framework built for developers. Secure, extensible, and ready for production.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://opensource.org/licenses/MIT)

## Background

Agent Farabi started as a personal project I built for my own day-to-day tasks. I'd been using it privately for a while to automate workflows, manage emails, and interact with various AI models through a unified interface.

When I came across OpenClaw and saw its complexity and the value it provides to developers, it made me think—why not open source what I've been using and make it available for others? So I polished it up, added more features, improved the documentation, and here we are.

This project also includes a **Kiro IDE extension** for seamless integration with your development workflow.

## What is Agent Farabi?

Agent Farabi is a Python-based AI agent that connects to multiple LLM providers (AWS Bedrock, OpenAI, Anthropic, Ollama) and integrates with your tools—Gmail, Google Calendar, Slack, and more. It features a skills system, persistent memory, event-driven automation, and web dashboards for monitoring.

**Key highlights:**
- Multi-provider LLM support with unified API
- Gmail and Google Calendar integration
- Skills marketplace (compatible with OpenClaw format)
- Secure by default: sandbox mode, rate limiting, encrypted storage
- Web dashboards for emails, meetings, and multi-agent management
- Kiro IDE extension for in-editor AI assistance

## Quick Start

```bash
# Install
git clone https://github.com/your-org/farabi_gone_autonomous.git
cd farabi_gone_autonomous
pip install -e ".[all]"

# Configure
agent_farabi onboard
cp config.example.yaml ~/.agent_farabi/config.yaml

# Set your Bedrock API key (or other provider)
export AWS_BEARER_TOKEN_BEDROCK="your-api-key"
export AWS_REGION="us-west-2"

# Verify
agent_farabi doctor

# Start
agent_farabi chat
```

> **Detailed setup instructions**: See [SETUP.md](SETUP.md)

## Features

| Category | Features |
|----------|----------|
| **LLM Providers** | AWS Bedrock, OpenAI, Anthropic, Ollama (local) |
| **Integrations** | Gmail, Google Calendar, Outlook, Slack |
| **Automation** | Webhooks, event triggers, scheduled tasks |
| **Development** | Shell execution, Git tools, code analysis |
| **Security** | Sandbox mode, rate limiting, AES-256 encryption |
| **UI** | Unified dashboard, multi-agent dashboard, Kiro IDE extension |

## Usage

### Chat

```bash
# Interactive
agent_farabi chat

# Single message
agent_farabi chat -m "Explain async/await in Python"

# Different models
agent_farabi chat --model llama3.2              # Ollama
agent_farabi chat --model gpt-4o                # OpenAI
```

### Dashboards

```bash
# Unified dashboard (emails, meetings)
agent_farabi dashboard
# → http://127.0.0.1:8080

# Multi-agent dashboard
agent_farabi agents
# → http://127.0.0.1:8081
```

### Integrations

```bash
# Check status
agent_farabi integrations status

# Setup
agent_farabi integrations setup-gmail
agent_farabi integrations setup-google
agent_farabi integrations setup-slack --bot-token xoxb-...
```

### Skills

```bash
agent_farabi skills list
agent_farabi skills enable deep-research
agent_farabi marketplace search "code review"
```

## Kiro IDE Extension

A full-featured Kiro IDE extension is included in `editors/kiro/`: The reason for Kiro extention is I am to lazy to build the VS code one. It might be buggy . So do check and test before using it. 

```bash
cd editors/kiro
npm install
npm run compile
```

**Features:**
- Chat panel for in-editor AI conversations
- Skills browser to manage and enable skills
- Memory viewer for persistent agent memory
- Webhook and trigger management
- Marketplace integration

## Configuration

All configuration lives in `~/.agent_farabi/`:

```
~/.agent_farabi/
├── config.yaml           # Main config (copy from config.example.yaml)
├── .env                  # Secrets (copy from .env.example)
├── credentials/          # OAuth tokens
└── memory.db            # Persistent memory
```

### Environment Variables

```bash
# Required: LLM Provider
export AWS_BEARER_TOKEN_BEDROCK="your-key"   # Bedrock API Key
export AWS_REGION="us-west-2"

# Or use other providers
export OPENAI_API_KEY="sk-..."
export ANTHROPIC_API_KEY="sk-..."

# Model selection
export AGENT_FARABI_MODEL__MODEL_ID="anthropic.claude-3-5-sonnet-20241022-v2:0"
```

## Architecture

```
agent_farabi/
├── agent.py           # Core agent logic
├── cli.py             # Command-line interface
├── config.py          # Configuration management
├── providers/         # LLM providers (Bedrock, OpenAI, Anthropic, Ollama)
├── integrations/      # Gmail, Calendar, Outlook, Slack
├── tools/             # Shell, filesystem, git, web, code analysis
├── skills/            # Skills system + 14 bundled skills
├── memory/            # Persistent SQLite-based memory
├── events/            # Webhooks, triggers, event dispatcher
├── dashboard/         # Web dashboards
└── crypto/            # AES-256-GCM encrypted storage
```

## CLI Reference

```bash
# Core
agent_farabi chat              # Interactive chat
agent_farabi dashboard         # Unified dashboard
agent_farabi agents            # Multi-agent dashboard
agent_farabi doctor            # Diagnostics
agent_farabi status            # Show config

# Integrations
agent_farabi integrations status
agent_farabi integrations setup-gmail
agent_farabi integrations setup-google
agent_farabi integrations setup-slack

# Skills
agent_farabi skills list
agent_farabi skills enable <name>
agent_farabi marketplace search <query>

# Memory
agent_farabi memory stats
agent_farabi memory list

# Development
agent_farabi shell exec "command"
agent_farabi git status
agent_farabi research search "query"
```

## Bundled Skills

| Category | Skills |
|----------|--------|
| **Coding** | code-assistant, debug-expert, git-workflow, api-designer, test-writer, documentation-writer |
| **DevOps** | docker-devops, aws-architect |
| **Research** | deep-research |
| **Productivity** | email-manager, task-manager, calendar-assistant, meeting-notes |
| **Integrations** | slack-assistant |

## Security

Agent Farabi is built with security as a priority:

- **Sandbox mode**: Restricts file system and command access (enabled by default)
- **Rate limiting**: Prevents API abuse (30 requests/minute default)
- **Command approval**: Dangerous commands require explicit approval
- **Encrypted storage**: AES-256-GCM for sensitive data
- **No hardcoded credentials**: All secrets via environment variables or encrypted config

## Comparison

| Feature | OpenClaw | Agent Farabi |
|---------|----------|--------------|
| Language | TypeScript | Python |
| MCP Support | ❌ | ✅ |
| Multi-Provider | ✅ | ✅ |
| Local Models | ❌ | ✅ |
| Skills System | ✅ | ✅ |
| Email Integration | ✅ | ✅ |
| Persistent Memory | ✅ | ✅ |
| Webhooks | ✅ | ✅ |
| IDE Extension | ❌ | ✅ |
| Security Focus | Low | High |

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests: `pytest`
5. Submit a pull request

## License

MIT License. See [LICENSE](LICENSE) for details.

---

Built with ❤️ by Ibne Farabi Shihab.
