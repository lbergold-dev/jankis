# Server mode: Jankis for all your apps, also on the phone

Jankis runs on a small server of your own. Your apps reach it over a public HTTPS address from
[Tailscale Funnel](https://tailscale.com/kb/1223/funnel), and only your GitHub account can log
in. No port of the server is open to the internet; you administer it over your private tailnet.

```
Claude · ChatGPT · Gemini · coding agents
        │  HTTPS, login with your GitHub account
        ▼
Tailscale Funnel ──► your server: Jankis (localhost:8000) ──► vault (Markdown)
                                                               │ git push every two hours
                                                               ▼
                                                   private GitHub repo (backup)
```

**Tested:** Ubuntu 26.04 on small VPSs (1 vCore, 1 and 2 GB RAM; Jankis needs about 100 MB).
Other Ubuntu versions should work; other systems: see [Other devices](#other-devices).
**Cost:** the server, about 5 EUR a month, or only electricity on an always-on machine at home
(see [Other devices](#other-devices)). Tailscale (personal plan) and GitHub are free.
**Time:** about an hour, most of it in browser steps.

## What you need

1. **An Ubuntu server** where you can log in as `root` with your SSH key. Jankis runs there day
   and night, so your phone and cloud apps like ChatGPT reach it even when your computer is off.
   Order the smallest plan of any provider; add your public SSH key when you create it. The
   first `ssh` asks you to confirm the server's key: answer `yes` (if your provider shows its
   fingerprint, compare first).
2. **A [Tailscale](https://tailscale.com) account**, with Tailscale on your computer. Tailscale
   is a private network between your devices: you administer the server through it, so no port
   of the server is open to the internet, and its Funnel gives Jankis a public HTTPS address for
   your apps ([how Tailscale works](https://tailscale.com/blog/how-tailscale-works),
   [Funnel](https://tailscale.com/kb/1223/funnel)). In the admin console under DNS, turn on
   MagicDNS (names for your devices) and HTTPS certificates (for the public address).
3. **A GitHub account** with two-factor authentication. You log in to Jankis with it, and only
   your account gets in. And an **empty private repository** for your vault, e.g.
   `jankis-vault`: the server pushes your notes there every two hours, as a backup. It is ready
   when its page on GitHub shows only the "Quick setup" instructions. Already have a Jankis? Then
   use its repository as it is, with your notes in it: [Move to a new server](#move-to-a-new-server).
4. **This repository on your computer**: the setup script runs from there and is sent to the
   server.

   ```bash
   git clone https://github.com/lbergold-dev/jankis.git
   cd jankis
   ```

## Run the setup script, again and again

`deploy/setup.sh` does everything it can and stops at the next step that needs you, with exact
instructions. Then you run it again. Nothing is done twice, and nothing gets lost when it stops.
In the commands below, `ops` and `jankis` stand for your `ADMIN_USER` and `HOST_NAME`.

**If an agent runs the setup for you**, it should know:

- The user enters secrets only in the editor on the server, never in the chat. `setup.conf` holds
  no secrets, so the agent may fill it in; in `jankis.env` only `GITHUB_CLIENT_SECRET` and
  `JWT_SIGNING_KEY` are secret. Do not write to a file while the user has it open in the editor.
- Step 2 prints a login link and then waits up to ten minutes. Run it in the background with the
  output in a file, so you can read the link. The SSH lock of step 3 follows in the same run.
- Without a terminal, `ssh` cannot ask about a new host key. Show the user the fingerprint, then use
  `-o StrictHostKeyChecking=accept-new`.

### 1. Settings

```bash
ssh root@SERVER_IP 'bash -s' < deploy/setup.sh
```

It creates `/etc/jankis/setup.conf` and stops. Fill it in, then save and close the editor (in
nano: Ctrl+O, Enter, Ctrl+X). `-t` gives the editor a terminal:

```bash
ssh -t root@SERVER_IP nano /etc/jankis/setup.conf
```

| Setting | Meaning |
|---|---|
| `VAULT_REPO` | SSH address of your vault repo, e.g. `git@github.com:you/jankis-vault.git`; create it first, private and empty (no README), or use the one of the Jankis you are moving |
| `TIMEZONE` | decides the date of every stored fact, e.g. `Europe/Berlin` |
| `HOST_NAME` | name in your tailnet (default `jankis`), not used by another device; also part of the public address |
| `ADMIN_USER` | the only user who may log in over SSH (default `ops`) |
| `CODE_REPO` | where the code comes from (keep the default) |

### 2. Base system and Tailscale

```bash
ssh root@SERVER_IP 'bash -s' < deploy/setup.sh
```

It installs updates, turns on automatic security updates, creates the admin user and the user
`jankis` (which runs the app and cannot log in), installs Tailscale and prints a login link.
Open exactly this link and click **Connect**; only then does the server appear under Machines.

Then, in the Tailscale admin console: Machines > your server > Disable key expiry. Otherwise the
server drops out of your tailnet after 180 days.

### 3. Lock SSH

The same run continues right after the Tailscale login, so stay at your computer: SSH now
accepts only keys, only the admin user and only over the tailnet; the firewall closes everything
else. A safety net undoes this after five minutes unless you confirm. Test a **new** login, then
confirm. `ssh` asks about the host key once more, because the server now has a new name:

```bash
ssh ops@jankis sudo true
ssh ops@jankis 'sudo bash -s -- confirm' < deploy/setup.sh
```

From now on, always use `ssh ops@jankis 'sudo bash -s' < deploy/setup.sh` (with your names).
If the test fails, wait five minutes and everything is as before.

### 4. Vault

The run installs the code and creates a deploy key for the vault, then stops and prints it. If
you have not created the vault repo yet, do it now on GitHub: private and empty (no README,
.gitignore or license). Then in the repo: Settings > Deploy keys > Add deploy key, paste the key
and tick **Allow write access** (the backup pushes with it). The key opens only this one
repository.

Run again. It checks GitHub's host key against GitHub's published fingerprints, clones the
vault, and if the repository is empty, starts it from the template. Notes that are already there
stay as they are; the last line of this step says how many it found.

### 5. Login with GitHub

Jankis keeps no passwords: GitHub checks who you are, and Jankis lets in only your GitHub account
([what an OAuth App is](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app)).
The next run writes `/etc/jankis/jankis.env` and stops with your public address. Create a
GitHub OAuth App (GitHub > Settings > Developer settings > OAuth Apps > New OAuth App):

- Homepage URL: `https://jankis.<tailnet>.ts.net`
- Redirect URI (in older forms: Authorization callback URL):
  `https://jankis.<tailnet>.ts.net/auth/callback`, exactly one, without wildcard matching

Keep the other options as they are (Device Flow off, expiring user access tokens on: Jankis
renews the login by itself). Then fill in the settings. `sudoedit` saves the file only when you
save and close the editor (in nano: Ctrl+O, Enter, Ctrl+X):

```bash
ssh -t ops@jankis sudoedit /etc/jankis/jankis.env
```

| Setting | Where it comes from |
|---|---|
| `GITHUB_CLIENT_ID` | the OAuth App's page |
| `GITHUB_CLIENT_SECRET` | the OAuth App's page, "Generate a new client secret" |
| `OWNER_GITHUB_ID` | the number `id` at `https://api.github.com/users/<your-username>` |
| `ALLOWED_CLIENTS` | the apps you use, comma-separated, e.g. `claude,chatgpt,gemini` ([presets](clients.md)) |

`PUBLIC_URL` and `JWT_SIGNING_KEY` are already filled in. The file is readable only by root and
the app; never commit it anywhere, and never paste the client secret into a chat with an agent.

Was everything saved? This lists what is still missing, and nothing when the file is complete:

```bash
ssh ops@jankis sudo grep CHANGE_ME /etc/jankis/jankis.env
```

### 6. Start

Run again. It starts the service and the backup timer, turns on Funnel (if Funnel is not yet
allowed in your tailnet, Tailscale prints a link to allow it), waits up to a minute for the first
HTTPS certificate and ends with `jankis check`:

```text
ok    settings  server mode, clients: claude, chatgpt, gemini
ok    vault     /var/lib/jankis/vault, AGENTS.md 1,895 of 2,048 characters
warn  backup    origin reachable, but no successful backup yet
ok    address   https://jankis.<tailnet>.ts.net/mcp answers 401 (login required)
All checks passed, 1 with a warning.
```

The backup warning goes away after the first backup (every two hours). Within minutes of going
public, bots start requesting the address; they get 404 or 401, which is expected.

### 7. Test from outside

On the server and on your computer, the address goes through your tailnet, so `jankis check`
there does not prove that the internet gets through. Test the public way:

- open `https://jankis.<tailnet>.ts.net/mcp` on your phone **without Wi-Fi**: an error page
  with `401` means it works; or
- on your computer:

  ```bash
  IP=$(dig +short @1.1.1.1 jankis.<tailnet>.ts.net | head -1)
  curl -s -o /dev/null -w "%{http_code}\n" --resolve "jankis.<tailnet>.ts.net:443:$IP" \
      https://jankis.<tailnet>.ts.net/mcp
  ```

  It prints `401`.

### 8. Connect your apps

[docs/clients.md](clients.md): connectors and the personal instructions that make agents use
Jankis.

## Afterwards

- **Update Jankis:** `ssh ops@jankis 'sudo bash -s' < deploy/update.sh` (after `git pull` on your
  computer). It fetches the new code, restarts the service and runs `jankis check`. The server
  never updates its code by itself. Apps may keep the old list of tools after an update: reload
  the tools in the app's connector settings if it offers that (Claude and ChatGPT do), otherwise
  disconnect and connect Jankis again (Gemini, Antigravity).
- **Check the installation:** run the update again. Without new code it only restarts Jankis and
  runs `jankis check`.
- **Start files:** an update never touches your vault, so a better `AGENTS.md` or a new start note
  like `agent-rules` does not arrive by itself. `update.sh` tells you when they changed. Add
  missing notes (existing ones are never overwritten) and compare `AGENTS.md`:

  ```bash
  ssh ops@jankis 'sudo -u jankis cp --update=none /opt/jankis/src/jankis/vault_template/*.md /var/lib/jankis/vault/'
  ssh ops@jankis 'sudo diff /var/lib/jankis/vault/AGENTS.md /opt/jankis/src/jankis/vault_template/AGENTS.md'
  ```

  Take over the differences you want as described under "Edit `AGENTS.md`" below. `conventions`
  belongs to your agents, and `00-me` and `01-current-missions` hold your notes: leave them alone.
- **Backup:** the server commits and pushes the vault every two hours, only when something
  changed. If no backup succeeded for two days, your agents tell you. To back up now:

  ```bash
  ssh ops@jankis 'sudo systemctl start jankis-backup && sudo journalctl -u jankis-backup -o cat -n 6'
  ```
- **Read your notes in Obsidian:** clone the vault repo on your computer and pull only (for
  example with the Obsidian Git plugin, auto pull on, commit and push off). Never edit there:
  only the server writes.
- **Add or change a skill** (what skills are: [clients.md](clients.md#skills)): copy its folder to the
  server, here `my-skill` from the current folder. The next backup includes it.

  ```bash
  COPYFILE_DISABLE=1 tar -cz --exclude .DS_Store my-skill | ssh ops@jankis 'sudo -u jankis sh -c "mkdir -p /var/lib/jankis/vault/skills && tar -xz -C /var/lib/jankis/vault/skills"'
  ```

  This adds and replaces files. A file you removed from the skill stays on the server until you
  delete it there.
- **Edit `AGENTS.md`:** on the server only (`sudoedit /var/lib/jankis/vault/AGENTS.md`), then
  `sudo systemctl restart jankis`.

Where everything lives on the server:

```
/etc/jankis/setup.conf   settings of the setup script (root only)
/etc/jankis/jankis.env   the app's settings and secrets (root writes, the app reads)
/opt/jankis              code, owned by root: the app cannot change it
/var/lib/jankis          vault and login data: the only place the app can write
```

## Move to a new server

Your notes are in the vault repository, so a new server only needs that repository. Tested on
2026-12-20 with a filled vault and a new server name.

1. On the old server, back up one last time and stop it. Two servers must not write to the same
   repository:

   ```bash
   ssh ops@jankis 'sudo systemctl start jankis-backup && sudo systemctl disable --now jankis jankis-backup.timer'
   ```

2. Remove the old server in the Tailscale admin console if the new one should get the same name.
3. Follow this guide from the start with the **same** vault repository. `setup.sh` clones it and
   adds nothing to it. The new server makes its own deploy key.
4. Same name as before: your GitHub OAuth App stays as it is. New name: change its Homepage URL and
   Redirect URI. GitHub shows the client secret only once, so take it from the old `jankis.env` or
   generate a new one.
5. Bring the start files up to date, see "Start files" above.
6. Remove the old Jankis connector from your apps before you add the new one, so no agent writes to
   the wrong server. In the vault repository, delete the old deploy key.

## Other devices

Not tested, contributions welcome. Jankis itself is a plain Python app; what `setup.sh` adds is
Ubuntu-specific (apt, ufw, systemd). On another always-on machine (an old laptop or PC, a Mac
mini, a Raspberry Pi, another Linux) you need: Tailscale with Funnel, a service that keeps
`jankis` running with the settings from `.env.example`, and a timer for `jankis backup`. The
machine must not go to sleep, or your apps cannot reach Jankis. A pull request with a tested guide
is very welcome.

### A NAS (Synology, QNAP, TrueNAS, Unraid)

Not tested. A NAS is always on, so it suits Jankis, but its system is not Ubuntu. Three ways, the
least work first:

1. **Ubuntu in a virtual machine**, if your NAS runs VMs: a small VM (1 CPU, 1 to 2 GB RAM), then
   follow this guide unchanged. This is the closest to the tested path.
2. **Directly on the NAS:** `uv` brings its own Python 3.12 (Linux on x86_64 or ARM64). Run
   `jankis` as a user without admin rights that may write only to the vault folder, and keep the
   `.env` readable for that user only. Start it at boot and after a crash, and run `jankis
   backup` every two hours, with the NAS's own task scheduler or init system.
   - **Tailscale:** install the NAS package ([Tailscale's NAS guides](https://tailscale.com/docs/integrations/nas)).
     These guides do not mention Funnel, so test it before anything else: `tailscale funnel --bg
     8000`, then the outside test in step 7.
   - **If Funnel does not work there:** use the way under "Without Tailscale" below. Synology,
     for example, has a reverse proxy and Let's Encrypt certificates built in; this way opens
     port 443 on your router.
3. **A container:** there is no Jankis image yet. Open an issue if you need one.

Either way: open the vault in Obsidian on the NAS read-only (only Jankis writes to it), open no
port for Tailscale, and you are done when `jankis check` passes and the outside test in step 7
answers 401.

## Without Tailscale

Possible but not scripted: put a reverse proxy with automatic HTTPS (e.g. Caddy) and your own
domain in front of `localhost:8000`, open port 443 only, and set `PUBLIC_URL` to your domain.
The app itself stays the same.
