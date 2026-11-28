# Connecting your apps

Every app connects to the same address:

- **Server mode:** `https://<server>.<tailnet>.ts.net/mcp` (`deploy/setup.sh` prints it at the end)
- **Local mode:** `http://127.0.0.1:8000/mcp` (desktop apps on the same computer only)

In server mode, an app may only log in if it is allowed in `ALLOWED_CLIENTS` in
`/etc/jankis/jankis.env` (the preset names below). The first time, the app opens a page of your
server ("Allow"), then GitHub's login. Only your own GitHub account gets in.

| App | Preset | Status |
|---|---|---|
| Claude (web, desktop, iPhone, iPad) | `claude` | tested |
| Claude Code via a claude.ai connector | `claude` | tested |
| ChatGPT (web, also with a free account) | `chatgpt` | tested |
| Gemini app | `gemini` | tested, needs `@Jankis` in the chat |
| Antigravity | `antigravity` | tested |
| Claude Code with its own MCP config | `claude-code` | not tested |
| Codex | `codex` | not tested |
| VS Code / GitHub Copilot | `vscode` | not tested |
| Cursor | `cursor` | not tested |

**Another app?** Add it anyway: if its login is rejected, the server log
(`journalctl -u jankis`) names the exact redirect address. Put that into `EXTRA_REDIRECT_URIS`.
A pull request with a new preset in `src/jankis/clients.py` is welcome.

Menu names in the apps change often; the steps below are from November 2026.

## Tell your apps about Jankis

Without this, agents rarely look into the knowledge base by themselves. Paste this into each app's
personal instructions (the places are listed per app below):

```text
I use Jankis, my personal knowledge base (MCP server). Whenever knowledge about me could change your answer or help to answer, call its get_graph tool in the conversation and read only what is relevant. For facts about me, prefer Jankis over your built-in memory. When I share something lasting about myself, store it in Jankis following its tool rules.
```

Gemini only, add:

```text
If the Jankis app is not available in this chat, remind me in one short line at the top of your response to type @Jankis.
```

Better wording found? A pull request to this file is welcome.

## What each app receives

Jankis puts every rule an agent must follow into its tool descriptions, because those reach every
app. The server instructions (your vault's `AGENTS.md`) are a bonus:

| App | Server instructions |
|---|---|
| Claude | all of them |
| Claude Code | up to 2,048 characters, read when a session starts |
| ChatGPT | only the beginning (about the first 512 characters) |
| Gemini app | none |
| Antigravity | through a local instructions file |

`jankis check` warns when `AGENTS.md` grows beyond 2,048 characters.

## Claude (web, desktop, mobile) — tested

1. Customize > Connectors (on older versions: Settings > Connectors) > Add custom connector.
   Name `Jankis`, URL: your server address, no OAuth details needed. The free plan allows one
   custom connector.
2. Connect, then confirm on your server's page and log in with GitHub.
3. Personal instructions: your personal preferences in Claude's settings.

The connector is shared by all Claude apps of your account, including Claude Code when it uses
claude.ai connectors. Claude shows the favicon of the domain (`ts.net`), not the Jankis logo.

## ChatGPT — tested

OpenAI moved these menus several times in 2026, so look for the words rather than the exact
path:

1. Add a custom MCP server: in newer versions through Plugins ("Add custom MCP server"), in
   older ones under Settings > Apps > Advanced settings > Developer mode, then "Create". Use
   your server address and OAuth, then log in. It worked with a free account in our test.
2. In a chat, make sure Jankis is switched on (+ menu).
3. Personal instructions: Settings > Personalization > Custom instructions.

ChatGPT hides most single tool calls in its interface; that is normal.

## Gemini app — tested

1. On the web at gemini.google.com (not in the mobile app): Settings > Connected apps > Add a
   custom app, paste your server address, Next, then log in. It needs a personal Google account
   with Keep Activity on. Afterwards it works in the mobile app too.
2. Start each chat that needs your knowledge with `@Jankis`. Gemini decides by itself whether to
   use custom connectors otherwise, and in tests it mostly did not. No setting changes that.
3. Personal instructions: Gemini's saved info / instructions, with the Gemini line above.

## Antigravity — tested

1. Edit `~/.gemini/config/mcp_config.json`:

   ```json
   {
     "mcpServers": {
       "jankis": { "url": "https://<server>.<tailnet>.ts.net/mcp" }
     }
   }
   ```

2. Quit Antigravity completely (Cmd+Q) and start it again.
3. Ask the agent in the chat to use Jankis; the login starts there and shows a code to paste back.
4. Personal instructions: `~/.gemini/GEMINI.md`.

The "MCP Tools" screen in its settings only allows or denies single tools; servers are added in
the file above.

## Claude Code with its own config — not tested

```bash
claude mcp add --transport http jankis https://<server>.<tailnet>.ts.net/mcp
```

Then run `/mcp` in Claude Code to log in. Personal instructions: `~/.claude/CLAUDE.md`. Allow
`claude-code` in `ALLOWED_CLIENTS` (its login returns to `localhost`).

## Codex — not tested

```bash
codex mcp add jankis --url https://<server>.<tailnet>.ts.net/mcp
codex mcp login jankis
```

Personal instructions: `~/.codex/AGENTS.md`. Allow `codex` in `ALLOWED_CLIENTS`.

## VS Code / GitHub Copilot — not tested

Add to `.vscode/mcp.json` in a workspace, or to your user profile (command "MCP: Add Server"):

```json
{
  "servers": {
    "jankis": { "type": "http", "url": "https://<server>.<tailnet>.ts.net/mcp" }
  }
}
```

VS Code opens the login in the browser on the first connection. Allow `vscode` in
`ALLOWED_CLIENTS`.

## Cursor — not tested

Add to `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "jankis": { "url": "https://<server>.<tailnet>.ts.net/mcp" }
  }
}
```

Personal instructions: Cursor Settings > Rules (user rules). Allow `cursor` in
`ALLOWED_CLIENTS`. Some users report problems with Cursor's automatic client registration for
remote servers; if the login fails, please open an issue with the server log.
