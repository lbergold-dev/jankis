# Local mode: Jankis on your own computer

Local mode runs Jankis on `http://127.0.0.1:8000/mcp`, without login, reachable only from the
same computer. It takes about five minutes and costs nothing.

**What it cannot do:** apps that call from their provider's cloud (Claude web and mobile,
ChatGPT, Gemini) cannot reach your computer. For them, and for your phone, use the
[server mode](server.md). Local mode is for desktop agents: Claude Code, Codex, Cursor, VS Code,
Antigravity.

The steps work on macOS, Linux and Windows (tested so far on macOS).

## 1. Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv tool install jankis
```

Or from source:

```bash
git clone https://github.com/lbergold-dev/jankis.git
cd jankis
uv sync
```

From source, run every `jankis` command below as `uv run jankis` inside that folder.

## 2. Create your vault

The vault is a plain folder of Markdown notes. Create it with the start files:

```bash
jankis init ~/jankis-vault
```

It refuses a folder that already has content, so it never overwrites a vault.

Optional but recommended: make it a Git repository and push it to a **private** GitHub repo, so
you have a backup (step 5).

## 3. Settings

Create a file `.env` in the folder where you will start Jankis, e.g. `~/.jankis` (from source:
the repository folder):

```text
MODE=local
VAULT_PATH=/Users/you/jankis-vault
GIT_BACKUP=off
```

Always start `jankis` from this folder: it reads the `.env` there (or in a parent folder). All
settings with comments: [`.env.example`](../.env.example).

## 4. Start and check

```bash
cd ~/.jankis
jankis
```

It prints `Starting jankis in local mode on 127.0.0.1:8000`. In a second terminal:

```bash
cd ~/.jankis
jankis check
```

Expected:

```text
ok    settings  local mode (no login, this machine only)
ok    vault     /Users/you/jankis-vault, AGENTS.md 1,895 of 2,048 characters
ok    backup    off (GIT_BACKUP=off), nothing to check
ok    address   http://127.0.0.1:8000/mcp answers
All checks passed.
```

Jankis only works while it runs. To start it automatically, use your system's service manager
(launchd on macOS, a systemd user service on Linux, Task Scheduler on Windows).

## 5. Backup (optional)

With the vault in a Git repository that has a remote `origin`, set `GIT_BACKUP=on` in `.env`.
Then `jankis backup` commits and pushes everything that changed. It never pulls and never
overwrites anything. Let your system run it every two hours, for example:

- **macOS / Linux (cron):** `crontab -e`, then add
  `0 */2 * * * cd ~/.jankis && ~/.local/bin/jankis backup`
- **Windows (Task Scheduler):**
  `schtasks /create /tn "Jankis backup" /sc hourly /mo 2 /tr "cmd /c cd /d %USERPROFILE%\.jankis && jankis backup"`

If the last successful backup is more than two days old, Jankis tells your agents, and they tell
you. `jankis check` shows the state too.

These scheduler lines are not tested yet; corrections are welcome.

## 6. Connect your apps

Use `http://127.0.0.1:8000/mcp` as the address, for example in Claude Code:

```bash
claude mcp add --transport http jankis http://127.0.0.1:8000/mcp
```

The other apps and the personal instructions that make agents use Jankis:
[docs/clients.md](clients.md). In local mode there is no login.
