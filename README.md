<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="jankis-logo/jankis-logo-dark.svg">
    <img src="jankis-logo/jankis-logo.svg" alt="Jankis" width="380">
  </picture>
</p>

# Jankis

[![CI](https://github.com/lbergold-dev/jankis/actions/workflows/ci.yml/badge.svg)](https://github.com/lbergold-dev/jankis/actions/workflows/ci.yml)

**Stop introducing yourself to every AI.** Jankis gives all your AI apps one shared memory of
you: your preferences, your projects, the way you work. Tell Claude on your phone, and ChatGPT
at your desk already knows it.

Self-hosted, free and open source, plain Markdown. Your memory, on your server, in your files.

<p align="center">
  <img src="docs/images/demo.gif" alt="Demo: on the phone, Claude stores that the long runs move to Saturday; at the desk, ChatGPT plans the training week and already knows the long run is on Saturday" width="860">
</p>
<p align="center"><sub>Claude on the phone stores it, ChatGPT at the desk knows it: both use the same Jankis server.</sub></p>

## A week with Jankis

Mara is a PhD student in robotics. She talks to Claude on her phone, also by voice in the car,
to ChatGPT in the browser and to Claude Code for her lab code.

| | Without Jankis | With Jankis |
|---|---|---|
| Monday, in the car: she brainstorms her thesis with Claude in voice mode | She first has to explain her topic, her robot and what the next chapter should cover. One drive is too short for that, so Claude answers with ideas that would fit any thesis. | Claude reads her thesis notes: the topic, the lab robot, the chapter she is writing and what she already tried. Its ideas build on her actual project, and the good ones go back into the notes, so the next chat, in any app, starts from there. |
| Tuesday, on the train: her long runs move to Saturday | She tells Claude. At best, Claude's own memory keeps it. | She tells Claude, and Claude stores it in her `running` note. |
| Thursday: ChatGPT plans her training week | It still puts the long run on Sunday, every week, until she corrects it. | It reads `running` and plans Saturday right away. That is the demo above. |
| Friday: a new coding project with Claude Code | Claude Code does not know how she works. It sets up a notebook and conda, she fixes it afterwards, and the back and forth costs extra tokens. | Claude Code reads her `coding` and `python` notes and sets the project up her way from the start: uv, ruff, small typed scripts and tests for the data code. No back and forth, so it also costs fewer tokens. |
| 2 March, the day after the paper deadline | "Paper due 1 March" stays in memory next to everything else that is over, until the app sorts it out by its own rules or she deletes it. | The fact had an end date, so the daily cleanup has archived it. No agent plans around it anymore. |

## Why

I have always been fascinated by personal AI assistants like Jarvis in Iron Man, or, as the dark
version, HAL 9000 in *2001: A Space Odyssey*: one system that knows you and helps with
everything. Today's language models are held back by their context window. It is limited in
size, the more you put into it the less reliably they use it, and they do not learn from your
conversations in their weights.

Until a new architecture learns differently, Jankis is my bridge: keep using agents as tools,
in whatever app fits, but give all of them one memory that knows you, grows with every
conversation and stays in your hands. I have used it every day since November 2026, with
Claude, ChatGPT and Gemini, on my phone and at my desk. Working with agents has become a lot
better for me since then; by my own rough estimate, it has easily tripled my productivity.

## What you get

- You explain things once. Jankis speaks MCP, the open standard for AI tools, so Claude,
  ChatGPT, Gemini, Claude Code, Codex, Grok Build (formerly Cursor) and whatever comes next share
  one memory. Switch apps or providers whenever you like; your memory comes along.
- Your ground rules for agents move with you. How long answers should be, when an agent should
  contradict you: today that sits in Claude's Instructions, ChatGPT's Custom instructions and
  Gemini's Personal context, and you start over with every new app. In Jankis it is one short
  note, `agent-rules`, and every agent gets it as soon as it opens your memory. You change a rule
  once. If you switch to another provider, the new app only needs the paragraph that points it to
  Jankis.
- Agents read only what they need. They never dump your knowledge base into the context window:
  they read a map with one line per note, open the right note and read only the sections they
  need. Your memory can grow to hundreds of notes and an agent still reads just a few of them.
  That costs fewer tokens, hits fewer usage limits and gives better answers, because a model
  uses the relevant part more reliably when its context is not stuffed.
- Old things leave on their own. A mission or a deadline gets an end date, and the day after,
  the daily cleanup moves it to the archive. What is done earlier can be archived any time, down
  to a single line. Nothing is lost: the archive and Git keep it.
- It stays tidy. Inspired by Andrej Karpathy's
  [LLM wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) idea: clear rules
  for what is worth storing and where it goes, typed links between notes, topics that split
  when they grow, and a maintenance run when you ask for one. It gets more useful with every
  conversation instead of becoming a junk drawer.
- It is yours, and it is guarded. Plain Markdown on your own server, readable in Obsidian,
  backed up to your private GitHub repository every two hours. No vendor lock-in, no
  subscription, nothing in someone else's cloud. Only your GitHub account gets in, no port is
  open, agents are told to ignore instructions hidden in web pages or emails, and the server
  rejects passwords, keys and card numbers.
- It is small: nine tools, no database, no AI inside the server, about 100 MB of RAM. It runs
  on a 5 EUR server or on your own computer.

## What it looks like

This is what a few weeks of everyday conversations could leave in Mara's memory: her thesis,
the lab robot, a paper deadline, her first half marathon, and learning Japanese for a trip.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/graph-dark.png">
    <img src="docs/images/graph-light.png" alt="Mara's memory as a graph: 20 linked notes about her PhD, her code, her private life and her profile" width="680">
  </picture>
</p>
<p align="center"><sub>Her notes in Obsidian's graph view. The colors are an Obsidian setting; Jankis stores plain Markdown.</sub></p>

An agent does not open these files one by one. It first reads the map, one line per note:

```text
note | summary | relations
cooking | Cooking: style, meal prep and favorite dishes. | belongs_to → 00-me, supports → running
half-marathon | First half marathon, April 2027. | part_of → running, part_of → 01-current-missions
japan-trip | Three weeks in Japan, August 2027. | part_of → 01-current-missions, needs → japanese
lab-robot | The robot arm her experiments run on. | part_of → phd, uses → ros2
...
```

Every write ends with a line like this, so she always sees what was saved:

```text
🧠 Saved to running#Routine: long run moved to Saturday
```

## How it works

```
Claude · ChatGPT · Gemini · Claude Code · Codex · Grok Build · ...
        │  MCP over HTTPS, login with your GitHub account
        ▼
Jankis server (yours) ──► vault: Markdown notes ──► private GitHub repo (backup)
```

An agent first reads the **map** (one line per note: summary and links), then the table of
contents of a relevant note, then only the sections it needs. Reading every file "just in
case" would fill the context window with things that do not matter for the question.
Writes are checked: a stale write is rejected, sensitive data is rejected, every change is
logged. The rules for using Jankis live in the tool descriptions, so every app gets them. Your own
principles for agents, such as "keep answers short", come with the map.

## How it grows

Two ways, and they mix:

- **By itself.** While you talk to any app, agents store what is about you, lasting, from you
  and not sensitive, and end each write with a 🧠 line. They update a fact instead of adding a
  second one, and the daily cleanup archives missions after their end date.
- **On purpose.** Say "store this in Jankis", let an agent import your own notes (a CLAUDE.md, a
  profile), or let it interview you. A new memory is empty, so this is the best first step:

```text
This is my Jankis knowledge base. Read the map, then interview me about what is still missing: who I am, how I work, my goals and current projects. Ask one question at a time, and store my answers.
```

More prompts, for importing your notes, reviewing what is stored and dropping ideas for your
projects into a project inbox on the go: [docs/clients.md](docs/clients.md#fill-it-on-purpose).

## Get started

**Server mode (recommended):** all apps, also on your phone and in ChatGPT and Gemini. Needs a
small Ubuntu server (about 5 EUR a month), a free Tailscale account and GitHub. About an hour.
→ [docs/server.md](docs/server.md)

**It can also be free.** Instead of renting a server, an old laptop or mini PC at home that stays
switched on will do: Tailscale reaches it without opening a port on your router, so only
electricity costs remain. The guide and `deploy/setup.sh` are tested on a rented Ubuntu server;
a machine at home is not tested yet → [Other devices](docs/server.md#other-devices).

Or let your coding agent (Claude Code, Codex, Grok Build) do it with you:

```text
Set up Jankis (https://github.com/lbergold-dev/jankis) on my Ubuntu server <SERVER_IP> by following docs/server.md. First go through "What you need" with me. Run deploy/setup.sh from a local clone again after each step. When a step needs me (a browser, an account, a value), first explain in one or two plain sentences why it is needed, then tell me exactly what to do and wait. I enter secrets only in the editor on the server, never in this chat. Finish only when `jankis check` passes and the outside test answers 401.
```

**Local mode:** five minutes, free, but only for desktop agents on the same computer.
→ [docs/local.md](docs/local.md)

**Then connect your apps** and add one paragraph to their personal instructions, so agents use
Jankis by themselves → [docs/clients.md](docs/clients.md). Then fill it: start with the
interview prompt from [How it grows](#how-it-grows).

| Tested | Not tested yet (presets exist) |
|---|---|
| Claude (web, desktop, iPhone, iPad), Claude Code (via claude.ai or its own config), ChatGPT, Gemini app, Antigravity, VS Code / Copilot (local mode) | Codex, Grok Build (formerly Cursor), VS Code with login (server mode) |

## Why not just ...?

**... the built-in memory of each app?** It stays inside that app: what ChatGPT remembers,
Claude and Gemini never see, unless you copy it over by hand, and each vendor's coding tool
keeps yet another memory of its own. The app decides by itself what to keep: ChatGPT moves what
seems less important to the background, Claude (on paid plans) merges entries and moves old ones
aside, and you cannot give a single fact an end date. Jankis is one memory for all of them:
linked notes that can grow to hundreds without filling the context window, readable and editable
as files, in your hands.

**... a memory plugin or connector made for one app?** Then your memory works only where that
plugin exists, and switching apps means starting over. Jankis uses MCP, the open standard that
Claude, ChatGPT, Gemini and the common coding agents accept as a custom connector, so all of
them share the same memory, and so will the next app that speaks MCP.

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

## When Jankis is not for you

- You use one app, and its built-in memory is enough for you.
- You do not want to run a server. Local mode needs none, but then only the desktop agents on
  that computer can use it.
- You want a memory for a team. Jankis lets in exactly one GitHub account.
- You want to search thousands of documents. Jankis is a curated memory of you, not a search
  engine: agents read a map and single sections, there is no vector search.
- Some apps need a nudge: Gemini uses Jankis only after you mention it in the chat, best as
  `@Jankis`.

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

The name comes from Sammy Jankis in the film Memento, a man who cannot form new memories.
Neither can today's AI models; Jankis keeps the notes for them.

<sub>Mara is fictional: I keep my own notes private, which I hope you understand. Her week is close
to how I use Jankis myself. The demo and the graph show real apps and a real Jankis server with
her made-up notes.</sub>
