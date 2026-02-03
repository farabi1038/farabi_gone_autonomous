# agent_agent_Farabi Kiro Extension

Integrates agent_Farabi autonomous AI agent with Kiro IDE.

## Installation

### Step 1: Install agent_Farabi (Python)

```bash
# Clone the repository
git clone https://github.com/your-org/farabi_gone_autonomous.git
cd farabi_gone_autonomous

# Install with all features
pip install -e ".[all]"

# Run setup wizard
agent_farabi wizard
```

### Step 2: Build the Kiro Extension

```bash
# Navigate to extension directory
cd editors/kiro

# Install dependencies
npm install

# Compile TypeScript
npm run compile

# Package the extension (optional)
npx vsce package
```

### Step 3: Install in Kiro

**Option A: Development Mode**
1. Open Kiro
2. Press `Ctrl+Shift+P` (or `Cmd+Shift+P` on Mac)
3. Type "Developer: Install Extension from Location..."
4. Select the `editors/kiro` folder

**Option B: From VSIX Package**
1. Run `npx vsce package` to create `farabi-kiro-0.1.0.vsix`
2. In Kiro, go to Extensions view
3. Click "..." menu → "Install from VSIX..."
4. Select the `.vsix` file

## Usage

### Step 1: Start the Gateway Server

The gateway server enables communication between Kiro and agent_Farabi:

```bash
# In a terminal, run:
agent_farabi gateway

# You should see:
# 🔌 agent_Farabi Gateway Server
#    WebSocket: ws://127.0.0.1:18789
```

Keep this running while using the extension.

### Step 2: Use in Kiro

1. **Start Agent**: Press `Ctrl+Shift+P` → "agent_Farabi: Start Agent"
2. **Open Chat**: Press `Ctrl+Shift+F` or click the agent_Farabi icon in the sidebar
3. **Run Task**: Right-click in editor → "agent_Farabi: Run Task"

## Features

- **Chat Interface**: Interactive chat with agent_Farabi agent
- **Skills Management**: Browse, enable/disable skills
- **Multi-Marketplace**: Install skills from ClawHub and Agent Farabi marketplace
- **Webhooks**: Create and manage webhook endpoints for external integrations
- **Triggers**: Set up event-driven automation rules
- **Memory View**: Browse and manage agent memory
- **MCP-UI Support**: Rich UI components in chat responses

## Commands

| Command | Shortcut | Description |
|---------|----------|-------------|
| `agent_Farabi: Start Agent` | | Start the agent_Farabi agent |
| `agent_Farabi: Stop Agent` | | Stop the agent_Farabi agent |
| `agent_Farabi: Open Chat` | `Ctrl+Shift+F` | Open the chat panel |
| `agent_Farabi: Run Task` | | Run a one-off task |
| `agent_Farabi: Manage Skills` | | Open skills management |
| `agent_Farabi: Open Marketplace` | | Browse skill marketplaces |
| `agent_Farabi: Manage Webhooks` | | Configure webhook endpoints |
| `agent_Farabi: Manage Triggers` | | Set up automation triggers |
| `agent_Farabi: View Memory` | | Browse agent memory |
| `agent_Farabi: Show Status` | | Show agent status |

## Configuration

Open Kiro Settings and search for "agent_Farabi":

| Setting | Description | Default |
|---------|-------------|---------|
| `farabi.workspaceDir` | Farabi workspace directory | `~/.farabi` |
| `farabi.provider` | LLM provider (bedrock, openai, anthropic, ollama) | `bedrock` |
| `farabi.model` | Model ID | `anthropic.claude-3-5-sonnet-20241022-v2:0` |
| `farabi.sandboxMode` | Enable sandbox mode | `true` |
| `farabi.autoStart` | Auto-start agent on IDE launch | `false` |
| `farabi.webhookPort` | Port for webhook server | `8765` |

## Quick Start Example

```bash
# Terminal 1: Start the gateway
agent_farabi gateway

# Terminal 2 (optional): Start dashboards
agent_farabi dashboard    # Emails, meetings, Slack
agent_farabi agents       # Multi-agent control
```

Then in Kiro:
1. Click the agent_Farabi icon in the sidebar
2. Use `Ctrl+Shift+P` → "agent_Farabi: Start Agent"
3. Start chatting!

## Troubleshooting

### "Connection refused" error
Make sure the gateway server is running:
```bash
agent_farabi gateway
```

### "Agent not initialized" error
1. Check that Farabi is installed: `agent_farabi doctor`
2. Ensure AWS credentials are configured (for Bedrock)
3. Or set a different provider in settings

### Extension not showing
1. Reload Kiro window: `Ctrl+Shift+P` → "Developer: Reload Window"
2. Check the Output panel for errors

## Development

```bash
# Install dependencies
npm install

# Compile
npm run compile

# Watch mode (auto-recompile on changes)
npm run watch

# Lint
npm run lint

# Package for distribution
npx vsce package
```

## License

MIT
