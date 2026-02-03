# Agent Farabi - Setup Guide

A complete guide to setting up Agent Farabi with all integrations.

## Quick Start

```bash
# 1. Install
cd farabi_gone_autonomous
pip install -e ".[all]"

# 2. Initialize workspace
agent_farabi onboard

# 3. Copy and edit the config file
cp config.example.yaml ~/.agent_farabi/config.yaml
# Edit ~/.agent_farabi/config.yaml with your settings

# 4. Verify setup
agent_farabi doctor

# 5. Start using
agent_farabi chat
agent_farabi dashboard
agent_farabi agents
```

## Configuration

All configuration is stored in `~/.agent_farabi/`:

```
~/.agent_farabi/
├── config.yaml              # Main configuration file
├── credentials/             # API credentials (auto-created)
│   ├── google_credentials.json   # Google OAuth (Gmail + Calendar)
│   ├── gmail_token.json          # Gmail auth token (auto-generated)
│   ├── google_calendar_token.json # Calendar token (auto-generated)
│   └── slack_config.json         # Slack bot token
├── history/                 # Chat history
├── logs/                    # Application logs
└── memory.db               # Agent memory database
```

## AWS Bedrock Setup

### Option 1: Bedrock API Key (Recommended for Amazon employees)

1. Go to AWS Bedrock Console → API Keys
2. Create a long-term API key
3. Add to your shell profile (`~/.zshrc`):

```bash
export AWS_BEARER_TOKEN_BEDROCK="your-api-key-here"
export AWS_REGION="us-west-2"
export AGENT_FARABI_MODEL__MODEL_ID="anthropic.claude-3-5-sonnet-20241022-v2:0"
```

4. Reload: `source ~/.zshrc`

### Option 2: AWS Credentials (IAM)

```bash
# Using AWS CLI
aws configure

# Or set environment variables
export AWS_ACCESS_KEY_ID="your-key"
export AWS_SECRET_ACCESS_KEY="your-secret"
export AWS_REGION="us-west-2"
```

### Option 3: Ada (Amazon internal)

```bash
ada credentials setup
# Select: isengard → your-account-id → Admin → aws
ada credentials update --profile default
```

## Gmail Setup

1. Go to https://console.cloud.google.com/
2. Create a new project (or select existing)
3. Enable Gmail API:
   - APIs & Services → Library → Search "Gmail API" → Enable
4. Create OAuth credentials:
   - APIs & Services → Credentials → Create Credentials → OAuth client ID
   - Application type: Desktop app
   - Download JSON
5. Save the file:
   ```bash
   mv ~/Downloads/client_secret_*.json ~/.agent_farabi/credentials/google_credentials.json
   ```
6. Authenticate:
   ```bash
   agent_farabi integrations setup-gmail
   ```
   - Click "Advanced" → "Go to app (unsafe)" when prompted
   - Grant permissions

## Google Calendar Setup

Uses the same credentials as Gmail.

1. Enable Google Calendar API:
   - Go to https://console.cloud.google.com/
   - APIs & Services → Library → Search "Google Calendar API" → Enable
2. Authenticate:
   ```bash
   agent_farabi integrations setup-google
   ```

## Slack Setup (Optional)

Requires workspace admin approval for corporate Slack.

1. Go to https://api.slack.com/apps
2. Create New App → From scratch
3. Add Bot Token Scopes (OAuth & Permissions):
   - `channels:read`
   - `channels:history`
   - `users:read`
4. Install to Workspace
5. Copy Bot User OAuth Token (`xoxb-...`)
6. Configure:
   ```bash
   agent_farabi integrations setup-slack --bot-token xoxb-your-token
   ```

## Verify Setup

```bash
# Check all integrations
agent_farabi integrations status

# Run diagnostics
agent_farabi doctor

# Check agent status
agent_farabi status
```

## Running the Dashboards

```bash
# Unified dashboard (emails, meetings)
agent_farabi dashboard
# Open http://127.0.0.1:8080

# Multi-agent dashboard
agent_farabi agents
# Open http://127.0.0.1:8081
```

## CLI Commands

```bash
# Chat
agent_farabi chat                    # Interactive chat
agent_farabi chat -m "Hello"         # Single message

# Dashboards
agent_farabi dashboard               # Emails + Meetings
agent_farabi agents                  # Multi-agent control

# Integrations
agent_farabi integrations status     # Check status
agent_farabi integrations setup-gmail
agent_farabi integrations setup-google
agent_farabi integrations setup-slack

# Memory
agent_farabi memory stats
agent_farabi memory list

# Skills
agent_farabi skills list
agent_farabi skills enable <name>
```

## Troubleshooting

### Port already in use
```bash
lsof -ti:8080 | xargs kill -9   # Dashboard
lsof -ti:8081 | xargs kill -9   # Agents dashboard
```

### AWS credentials expired
```bash
# For API Key users - check your token is set
echo $AWS_BEARER_TOKEN_BEDROCK

# For Ada users
ada credentials update --profile default
```

### Gmail/Calendar not showing
```bash
# Re-authenticate
rm ~/.agent_farabi/credentials/gmail_token.json
agent_farabi integrations setup-gmail
```

### Model not supported error
Use Claude 3.5 Sonnet (Opus requires inference profile):
```bash
export AGENT_FARABI_MODEL__MODEL_ID="anthropic.claude-3-5-sonnet-20241022-v2:0"
```
