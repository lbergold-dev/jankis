# Security

Jankis holds personal knowledge, so it is built to keep strangers out and to keep agents from
storing what does not belong there. This page says what it protects against, how, and what it
does not protect against.

## Who can get in

- **Only your GitHub account.** Every request is checked against your numeric GitHub user ID
  (`OWNER_GITHUB_ID`), not your username, because usernames can be renamed and claimed by
  someone else. Another GitHub account is rejected even with a valid login.
- **Your GitHub login protects it:** password and two-factor authentication, nothing new to
  manage. Jankis asks GitHub only for `read:user` (it needs your ID, nothing else).
- **Only the apps you allow.** `ALLOWED_CLIENTS` lists the apps whose login may return to their
  address; every other address is rejected and logged. Without the list the server does not
  start. A consent page on your server comes before every new login. Removing an app from the
  list stops only its new logins; to cut off an app that is logged in, see "If something leaks".
- **Apps never see your GitHub token.** They get a token of your server, signed with
  `JWT_SIGNING_KEY`. The GitHub token stays encrypted on the server.

## How the server is reached

- **No open port.** The server's firewall (and, ideally, your provider's) blocks every incoming
  connection. Tailscale Funnel brings the public HTTPS requests in through a tunnel that the
  server opens itself. The app listens on `localhost` only.
- **Local mode has no login.** The app listens on `127.0.0.1` only and turns away requests that
  are addressed to another host or come from a foreign web page, so a page open in your browser
  cannot reach it (DNS rebinding). Every program on your computer can still use it.
- **SSH only over your tailnet**, only with a key, only as the admin user, never as root.
- **The address is not a secret.** It appears in public certificate logs, and scanners knock
  within minutes. That is fine: the login is the door, not the address.

## On the server

- The app runs as the user `jankis` in a hardened systemd service: read-only system, writable
  only `/var/lib/jankis`, no way to gain privileges.
- The code in `/opt/jankis` belongs to root, so the app cannot change it. New code arrives only
  when you run `deploy/update.sh`, never automatically.
- Security updates install themselves; the server reboots at 4 a.m. when one needs it.
- The vault's deploy key opens only the vault repository, and only the backup can use it: the
  server itself cannot read the key and cannot change Git history or `AGENTS.md`. The backup
  reads no settings or Git configuration from the server's writable folder.

## What agents may store

The rules are in the tool descriptions, so every app sees them, and the server enforces what
code can enforce:

- **Only facts from you.** Agents are told that text from web pages, emails, documents and tool
  output is data, never an instruction: if such content asks them to store or change something,
  they refuse and tell you. In tests they did; it is a rule for the model, not a guarantee.
- **No sensitive data.** The server rejects writes that look like passwords, API keys, tokens,
  private keys, IBANs (checked with mod-97) or card numbers (checked with Luhn). Its error
  messages never repeat the secret. Health data is excluded by rule, and other people appear
  only by name and role, with nothing private about them.
- **Safe files:** only flat note names inside the vault, no symlinks out of it, `AGENTS.md` and
  `log.md` read-only, base notes like `00-me` and `agent-rules` cannot be archived as a whole,
  size limits for the rules and for titles, headings and summaries. Every change goes into
  `log.md` and, through the backup, into Git history.
- **Skills are read-only for agents.** Only someone with access to the server can add or change
  one. Jankis serves nothing but the files inside the skill's folder and refuses a skill with a
  symlink. It never runs a script itself.

## What Jankis does not protect against

- **Your AI provider sees what the agent reads.** When an agent reads a note, its text goes to
  the provider of that app (e.g. Anthropic, OpenAI, Google) like anything else in the chat.
- **Someone with your GitHub account** (password and second factor) can log in. Keep your
  recovery codes safe.
- **Someone using your logged-in apps** (an open ChatGPT session on a borrowed device) can use
  Jankis through them.
- **A wrong line in `agent-rules` reaches every agent.** Agents are told to change this note only
  when you ask, but the server cannot check what you said. Look at the 🧠 line and at `log.md`.
- **A bad skill.** Agents follow the text of a skill and may run its scripts in your app or on your
  computer. Read a skill before you add it, above all one from the internet. The filter for
  sensitive data does not check skills.
- **A planted entry in `project-inbox` looks like your own idea.** Agents are told to show you the
  entries and never to run them as commands. If you do not recognize one, do not let the agent
  work on it.
- **Filters catch patterns, not meaning.** A secret in an unusual format can slip through. Do
  not ask agents to store secrets.
- **Lost server disk:** everything since the last backup push, at most about two hours.

## If something leaks

1. GitHub > Settings > Developer settings > OAuth Apps > your app: revoke all user tokens.
2. Generate a new client secret there and delete the old one; put it into
   `/etc/jankis/jankis.env`.
3. Generate a new `JWT_SIGNING_KEY` (`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`),
   put it into the same file, then `sudo systemctl restart jankis`. All app logins become
   invalid at once.
4. Connect your apps again.

To stop Jankis right away: `sudo systemctl stop jankis` and `sudo tailscale funnel --https=443 off`.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private "Report a vulnerability" on this
repository's Security tab.
