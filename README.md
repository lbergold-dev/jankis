<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="logo-kit/jankis-logo-dark.svg">
    <img src="logo-kit/jankis-logo.svg" alt="Jankis" width="380">
  </picture>
</p>

# Jankis

**One shared knowledge base for all your AI agents.** Claude, ChatGPT, Gemini and your coding
agents read and write the same plain Markdown notes about you, on your computer and on your
phone, through a small MCP server that you host yourself.

*Named after Sammy Jankis in the film Memento, a man who cannot form new memories. Neither can
today's AI models. Jankis keeps the notes for them.*

## Why

I have always been fascinated by personal AI assistants like Jarvis in Iron Man, or, as the dark
version, HAL 9000 in *2001: A Space Odyssey*: one system that knows you and helps with
everything. Today's language models are held back by their context window. It is limited in
size, the more you put into it the less reliably they use it, and they do not learn from your
conversations in their weights.

Until a new architecture learns differently, Jankis is my bridge: keep using agents as tools,
in whatever app fits, but give all of them one memory that knows you, grows with every
conversation and stays in your hands.

## What it does

- **Every app, one memory.** Tell ChatGPT about a new project on your phone; Claude Code knows
  it at your desk. Jankis speaks MCP, the open standard for AI tools, so it works with any
  provider that supports remote MCP servers, today and tomorrow.
- **Reads little, finds much.** Agents navigate a graph: a map with one line per note, then a
  note's table of contents, then only the sections they need. Your knowledge base can grow to
  hundreds of notes while an agent reads just the map and a few sections. That saves tokens, and
  it keeps the answer good: the more text sits in a model's context window, the less reliably
  it uses the part that matters.
- **Plain Markdown and Git.** Your notes are files you can read in Obsidian, back up, move or
  delete. Nothing is locked in.
- **Agents keep it tidy.** They store only lasting facts that come from you, link related notes
  with typed relations, split topics that grow, and archive what is finished. A maintenance
  checklist and a daily cleanup do the rest.
- **Safe by design.** Only your GitHub account gets in, no port is open, agents are told to
  ignore instructions hidden in web pages or emails, and the server rejects passwords, keys and
  card numbers.
- **Small.** Seven tools, no database, no AI inside the server, about 100 MB of RAM.

## How it works

```
Claude · ChatGPT · Gemini · Claude Code · Codex · Cursor · ...
        │  MCP over HTTPS, login with your GitHub account
        ▼
Jankis server (yours) ──► vault: Markdown notes ──► private GitHub repo (backup)
```

An agent first reads the **map** (one line per note: summary and links), then the table of
contents of a relevant note, then only the sections it needs. Reading every file "just in
case" would fill the context window with things that do not matter for the question.
Writes are checked: a stale write is rejected, sensitive data is rejected, every change is
logged. The rules for agents live in the tool descriptions, so every app gets them.

## Get started

**Server mode (recommended):** all apps, also on your phone and in ChatGPT and Gemini. Needs a
small Ubuntu server (about 5 EUR a month), a free Tailscale account and GitHub. About an hour.
→ [docs/server.md](docs/server.md)

Or let your coding agent (Claude Code, Codex, Cursor) do it with you:

```text
Set up Jankis (https://github.com/lbergold-dev/jankis) on my Ubuntu server <SERVER_IP> by following docs/server.md. Run deploy/setup.sh from a local clone again after each step. When a step needs me (a browser, an account, a value), tell me exactly what to do and wait. Finish only when `jankis check` passes and the outside test answers 401.
```

**Local mode:** five minutes, free, but only for desktop agents on the same computer.
→ [docs/local.md](docs/local.md)

**Then connect your apps** and add one paragraph to their personal instructions, so agents use
Jankis by themselves → [docs/clients.md](docs/clients.md)

| Tested | Not tested yet (presets exist) |
|---|---|
| Claude (web, desktop, iPhone, iPad), Claude Code via claude.ai, ChatGPT, Gemini app, Antigravity | Claude Code with its own config, Codex, VS Code / Copilot, Cursor |

## Why not just ...?

**... the built-in memory of each app?** It stays inside that app: what ChatGPT remembers,
Claude and Gemini never see, and you cannot read or move it as files. Jankis is one memory for
all of them, in your hands.

**... point a local agent at my Obsidian vault?** That is simpler and a good start: no server,
and you edit everything in Obsidian. Jankis adds what a plain folder lacks:

- it works from your phone and from cloud apps (ChatGPT, Gemini, Claude on the web), not only
  on the computer where the files are;
- agents read a map and single sections instead of listing folders and opening whole files,
  so they spend their context window on what matters;
- every agent follows the same rules for what to store and where, with typed links, dates,
  expiry and archive, instead of each one inventing its own;
- the server guards every write: stale edits are rejected, secrets are filtered, every change is
  logged and backed up with Git.

**... another memory tool?** There are good ones, and Jankis learned from several of them. It
aims to be the lean choice: free and open source, self-hosted on a small server or your own
computer, about 100 MB of RAM, plain files instead of a database, and still everything a
personal memory needs: every app, a navigable graph, rules that agents follow, and backups.

## Security

Only your GitHub account (checked by its numeric ID on every request), only the apps you allow,
no open port, a hardened service, and filters for secrets. What Jankis does not protect against
is just as important: [docs/security.md](docs/security.md).

## Development

```bash
uv sync
uv run pytest
uv run ruff format && uv run ruff check
```

Issues and pull requests are welcome, especially tested guides for other systems and better
personal instructions for apps.

## License

[Apache-2.0](LICENSE)

## About

Built by [Leonhard Bergold](https://www.linkedin.com/in/leonhard-bergold/), AI student, as a
step towards a personal AI that really knows you.
