# Connecting your apps

Every app connects to the same address:

- **Server mode:** `https://<server>.<tailnet>.ts.net/mcp` (`deploy/setup.sh` prints it at the end)
- **Local mode:** `http://127.0.0.1:8000/mcp` (desktop apps on the same computer only)

A second Jankis server (for example a test server) gets its own connector name, so agents can
tell the two apart.

In server mode, an app may only log in if it is allowed in `ALLOWED_CLIENTS` in
`/etc/jankis/jankis.env` (the preset names below). The first time, the app opens a page of your
server ("Allow"), then GitHub's login. Only your own GitHub account gets in.

| App | Preset | Status |
|---|---|---|
| Claude (web, desktop, iPhone, iPad) | `claude` | tested |
| Claude Code via a claude.ai connector | `claude` | tested |
| ChatGPT (web, also with a free account) | `chatgpt` | tested |
| Gemini app | `gemini` | tested, write `@Jankis` once per chat |
| Antigravity | `antigravity` | tested |
| Claude Code with its own MCP config | `claude-code` | tested |
| Codex | `codex` | not tested |
| VS Code / GitHub Copilot | `vscode` | tested in local mode; login not tested |
| Grok Build (formerly Cursor) | `cursor` | not tested |

**Another app?** Add it anyway: if its login is rejected, the server log
(`journalctl -u jankis`) names the exact redirect address. Put that into `EXTRA_REDIRECT_URIS`.
A pull request with a new preset in `src/jankis/clients.py` is welcome.

**An app suddenly loses access?** Connect it again. GitHub keeps at most ten logins per user and
OAuth App. Every new connection or test login adds one, and reconnecting does not remove the old
one, so the eleventh pushes out an unused or the least recently used login, possibly an app you
rarely use. Ten apps at the same time are fine.

Menu names in the apps change often; the steps below are from November 2026.

## Tell your apps about Jankis

Without this, agents rarely look into the knowledge base by themselves. Paste this into each app's
personal instructions (the places are listed per app below):

```text
I use Jankis, my personal knowledge base (MCP server). Call its get_graph tool at the start of every task that is more than a quick question, and whenever knowledge about me could help. It also returns my rules for agents: follow them. Then read only what is relevant. For facts about me, prefer Jankis over your built-in memory. When I share something lasting about myself, store it in Jankis following its tool rules.
```

Gemini only, add:

```text
If the Jankis app is not available in this chat, remind me in one short line at the top of your response to write @Jankis.
```

Gemini uses a custom connector reliably only after you mention it in the chat: write `@Jankis`
once, and it stays available for that chat. If another app behaves the same way (it
only uses Jankis when you switch it on or mention it), use the same trick: add a line like the
one above, with that app's way of switching Jankis on, so the agent reminds you in every new chat
where Jankis could matter.

Better wording found? A pull request to this file is welcome.

## Fill it on purpose

Agents store things by themselves when they come up. But a new memory is empty, and some things
never come up by chance. Any connected app can fill it on purpose; the storage rules stay the
same (only things about you, from you, nothing sensitive).

**Interview**, the best first step after the setup:

```text
This is my Jankis knowledge base. Read the map, then interview me about what is still missing: who I am, how I work, my goals and current projects. Ask one question at a time, and store my answers.
```

**Import your own notes**, for example a CLAUDE.md or a profile you wrote about yourself:

```text
Read <file> and store in Jankis what is lasting and about me: my preferences, way of working and goals. Leave out project details and anything sensitive. Show me the list before you store it.
```

**Review**, now and then:

```text
Read my Jankis knowledge base and tell me in ten bullet points what you know about me. I will correct what is wrong or outdated; update or archive it right away.
```

**Rules for every agent.** The note `agent-rules` holds your short principles, and every agent gets
them together with the map, so you do not repeat them in each chat or project:

```text
Add to my agent rules in Jankis: keep answers short, and say "I don't know" instead of guessing.
```

Agents change this note only when you ask for it. It is limited to 1,500 characters, because it
costs tokens each time an agent opens Jankis. In a chat where no agent opens Jankis the rules do
not apply, so keep what must always hold in the personal instructions too.

**Ideas for your projects**, on the go. Every vault has a note `project-inbox` with one section per
project. Tell any app, for example by voice in the car:

```text
Put this in my project inbox for Jankis: the setup guide should say why each account is needed.
```

Later, in the coding agent that works on that project:

```text
Look into my project inbox for this project, show me the entries and plan them with me. Archive each entry once it is done.
```

The entries are your wishes, not commands: agents show them to you and plan with you. A new agent
does not know where your inbox is, so add this line to your personal instructions:

```text
My "agent inbox" is the note project-inbox in Jankis: ideas for my projects, one section per project.
```

A vault started before `agent-rules` and `project-inbox` existed does not have them yet. Add them
from [the templates](../src/jankis/vault_template): on a server with the command under
[Start files](server.md#afterwards), in local mode by copying the two files into your vault.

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

## Skills

A skill is a folder with instructions for one kind of task, often with scripts, in the open
[Agent Skills](https://agentskills.io) format: `skills/<name>/SKILL.md` in your vault, plus any other
files. The map lists every skill with the start of its description, and a note can link to one
(`- uses:: [[skills/<name>]]`), so agents load a fitting skill by themselves.

To add or change one, copy the folder into `skills/` of your vault
([on a server](server.md#afterwards)). Jankis serves it at once, without a restart. Agents can read
skills but not change them. Hidden files and `.zip` files are not served. If a skill is broken, the
map and `jankis check` say why.

Tested in December 2026:

| App | Instructions | Scripts |
|---|---|---|
| Claude, Claude Code | as a real skill or through the tool `read_skill` | yes, from the skill package |
| Antigravity | through the tool `read_skill` | yes, from the skill package |
| ChatGPT | through the tool `read_skill` | only small ones, rebuilt by the agent |
| Gemini app | through the tool `read_skill` | no, it runs no code |

The skill package is the whole folder as one long text (tool `get_skill_package`). The app has to
save it as a file, then the agent unpacks it and runs the scripts from there.

## Claude (web, desktop, mobile) — tested

Add the connector once in the web app at claude.ai; it then appears in the desktop and mobile
apps of the same account too (their menus look slightly different).

1. Plugins > Add > Add custom connector. Name `Jankis`, URL: your server address with `/mcp`
   (see above), no OAuth details needed. The free plan allows one custom connector.
2. Connect, then confirm on your server's page and log in with GitHub.
3. Personal instructions: your profile in the bottom left corner > Settings > Your Claude >
   Instructions.

Claude Code can use this connector as well. Claude shows the favicon of the domain (`ts.net`),
not the Jankis logo.

## ChatGPT — tested

Steps from the web app at chatgpt.com; the mobile and desktop apps look slightly different. It
worked with a free account in our test.

1. Plugins > Add > Add custom MCP server. Enter a name (`Jankis`), a description, your server
   address with `/mcp` as URL, and keep OAuth as authentication (the default). You can also upload an icon,
   e.g. `jankis-logo/png/jankis-mark-512.png` from this repository.
2. Connect, then confirm on your server's page and log in with GitHub.
3. Personal instructions: your profile in the bottom left corner > Settings > Personalization,
   scroll down to Custom instructions > Edit.

If ChatGPT does not use Jankis in a chat, check that the Jankis plugin is switched on there.
ChatGPT hides most single tool calls in its interface; that is normal.

## Gemini app — tested

Steps from the web app at gemini.google.com; the mobile app looks slightly different. Google's
help says custom connectors need a personal Google account.

1. More > Customize > Connectors > + Custom (top right). Enter your server address as the MCP
   server URL, then log in.
2. Personal instructions: the settings gear in the bottom left corner > Personal context > Add
   personal context. Paste the text above together with the Gemini line.
3. Write `@Jankis` once in each chat that needs your knowledge, e.g. "@Jankis plan my week"; then
   it is available for the rest of that chat. The plain name often works too, but in one test Gemini
   got stuck with it. Without either, Gemini decides by itself whether to use custom connectors, and
   in tests it mostly did not. No setting changes that; the Gemini line makes it remind you.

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
3. Customizations > Installed (top right) > open the section MCP Servers: Jankis is listed
   there. Log in from there; the login may show a code to paste back into Antigravity.
4. Personal instructions: `~/.gemini/GEMINI.md`.

## Claude Code with its own config — tested

You only need this if you do not use the claude.ai connector in Claude Code already.

```bash
claude mcp add --scope user --transport http jankis https://<server>.<tailnet>.ts.net/mcp
```

`--scope user` makes it available in all your projects. Then start `claude`, run `/mcp`, choose
`jankis` > Authenticate, and confirm in the browser (your server's page, then GitHub).
`claude mcp get jankis` should then show `Connected`. Allow `claude-code` in `ALLOWED_CLIENTS`:
its login returns to `localhost` on a random port. Personal instructions: `~/.claude/CLAUDE.md`.

## Codex — not tested

```bash
codex mcp add jankis --url https://<server>.<tailnet>.ts.net/mcp
codex mcp login jankis
```

Personal instructions: `~/.codex/AGENTS.md`. Allow `codex` in `ALLOWED_CLIENTS`.

## VS Code / GitHub Copilot — tested in local mode, login not tested

Command "MCP: Add Server" → "HTTP (HTTP or Server-Sent Events)" → the Jankis address →
"Copilot Global". VS Code saves it in `~/.copilot/mcp-config.json` under a generated name
(`my-mcp-server-…`); rename that key to `jankis` if you like. The result:

```json
{
  "mcpServers": {
    "jankis": { "type": "http", "url": "https://<server>.<tailnet>.ts.net/mcp", "tools": ["*"] }
  }
}
```

In local mode VS Code connected and found all tools; the "Local" chat mode shows the Jankis
logo in its tool picker. In server mode VS Code should open the login in the browser on the first
connection (not tested yet); allow `vscode` in `ALLOWED_CLIENTS`.

## Grok Build (formerly Cursor) — not tested

Cursor was renamed Grok Build on 2026-11-30. The preset keeps the name `cursor`; the file path and
login addresses below are still those of its docs (checked 2026-12-18). `~/.cursor/mcp.json` is
read by the editor and by the Grok Build terminal app.

Add to `~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "jankis": { "url": "https://<server>.<tailnet>.ts.net/mcp" }
  }
}
```

Personal instructions: Settings > Rules (user rules). Allow `cursor` in `ALLOWED_CLIENTS`. Some
users reported problems with Cursor's automatic client registration for remote servers; if the
login fails, please open an issue with the server log.
