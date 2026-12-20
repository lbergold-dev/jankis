# Local mode: Jankis on your own computer

Local mode runs Jankis on `http://127.0.0.1:8000/mcp`, without login, reachable only from the
same computer. It takes about five minutes and costs nothing.

**What it cannot do:** apps that call from their provider's cloud (Claude web and mobile,
ChatGPT, Gemini) cannot reach your computer. For them, and for your phone, use the
[server mode](server.md). Local mode is for desktop agents: Claude Code, Codex, Grok Build
(formerly Cursor), VS Code, Antigravity.

The steps work on macOS, Linux and Windows (tested so far on macOS).

## 1. Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git.

```bash
uv tool install git+https://github.com/lbergold-dev/jankis
```

This gives you the command `jankis`. Jankis is not on PyPI yet, so this installs it from GitHub.

**Or from source:**

```bash
git clone https://github.com/lbergold-dev/jankis.git ~/jankis
cd ~/jankis
uv sync
```

From source, the command is `~/jankis/.venv/bin/jankis` (Windows:
`~\jankis\.venv\Scripts\jankis.exe`). Use that full path wherever this guide says `jankis`; it
works from any folder.

## 2. Create your vault

The vault is a plain folder of Markdown notes. Create it with the start files:

```bash
jankis init ~/jankis-vault
```

It refuses a folder that already has content, so it never overwrites a vault. Its last line is
`VAULT_PATH=...` with the full path: copy it into your settings in the next step. The notes `log`
and `maintenance` appear later: the server creates them when it starts.

## 3. Settings

Jankis reads its settings from a file `.env` in the folder you start it from. Create a folder
for it and the file:

```bash
mkdir -p ~/.jankis
```

Put this into `~/.jankis/.env`, with the `VAULT_PATH` line that `jankis init` printed:

```text
MODE=local
VAULT_PATH=/Users/you/jankis-vault
GIT_BACKUP=off
```

Use the full path: `~` and `$HOME` are not expanded in this file. If port 8000 is taken on your
computer, add `PORT=8001` (or another free port). All settings with comments:
[`.env.example`](../.env.example).

## 4. Start and check

Always start Jankis from the settings folder:

```bash
cd ~/.jankis
jankis
```

After a banner from FastMCP it prints `Starting jankis in local mode on 127.0.0.1:8000`. It keeps
running in this terminal (stop it with Ctrl+C). In a second terminal:

```bash
cd ~/.jankis
jankis check
```

Expected (your path may differ):

```text
ok    settings  local mode (no login, this machine only)
ok    vault     /Users/you/jankis-vault, AGENTS.md 1,964 of 2,048 characters
ok    backup    off (GIT_BACKUP=off), nothing to check
ok    address   http://127.0.0.1:8000/mcp answers
All checks passed.
```

If Jankis is not running, the last check says `FAIL address … does not answer` and the command
ends with an error; that is expected.

Jankis only works while it runs. To start it automatically, use your system's service manager
(launchd on macOS, a systemd user service on Linux, Task Scheduler on Windows), with the
settings folder as working directory.

## 5. Backup (optional)

Make the vault a Git repository and connect it to an empty **private** GitHub repository:

```bash
cd ~/jankis-vault
git init
git add --all
git commit -m "Start my Jankis vault"
git remote add origin git@github.com:you/jankis-vault.git
git push -u origin HEAD
```

Then set `GIT_BACKUP=on` in `~/.jankis/.env`. From now on `jankis backup` commits and pushes
everything that changed. It never pulls and never overwrites anything. Let your system run it
every two hours, for example:

- **macOS / Linux (cron):** `crontab -e`, then add
  `0 */2 * * * cd ~/.jankis && ~/.local/bin/jankis backup`
  (from source: `~/jankis/.venv/bin/jankis` instead of `~/.local/bin/jankis`)
- **Windows (Task Scheduler):**
  `schtasks /create /tn "Jankis backup" /sc hourly /mo 2 /tr "cmd /c cd /d %USERPROFILE%\.jankis && jankis backup"`

Cron runs with a minimal `PATH`; if the backup cannot find `git` or `ssh`, put their full paths
into the line or use a launchd job instead. If the last successful backup is more than two days
old, Jankis tells your agents, and they tell you. `jankis check` shows the state too.

These scheduler lines are not tested yet; corrections are welcome.

## 6. Connect your apps

Use `http://127.0.0.1:8000/mcp` as the address, for example in Claude Code:

```bash
claude mcp add --scope user --transport http jankis http://127.0.0.1:8000/mcp
```

The other apps and the personal instructions that make agents use Jankis:
[docs/clients.md](clients.md). In local mode there is no login.
