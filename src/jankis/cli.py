"""Command line: `jankis` starts the server, `jankis init` creates a vault, `jankis backup` backs
it up once and `jankis check` checks the installation."""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from jankis import check, server
from jankis.backup import BackupError, back_up
from jankis.config import ConfigError, load_settings
from jankis.template import InitError, create_vault


def main() -> None:
    parser = argparse.ArgumentParser(prog="jankis", description="Start the Jankis server.")
    commands = parser.add_subparsers(dest="command")
    init = commands.add_parser("init", help="create a new vault from the template")
    init.add_argument("folder", type=Path, help="a new or empty folder, e.g. ~/jankis-vault")
    commands.add_parser("backup", help="commit and push the vault once (needs GIT_BACKUP=on)")
    commands.add_parser("check", help="check settings, vault, backup and address (changes nothing)")
    arguments = parser.parse_args()
    try:
        if arguments.command == "init":
            run_init(arguments.folder)
        elif arguments.command == "backup":
            run_backup()
        elif arguments.command == "check":
            run_check()
        else:
            server.main()
    except (ConfigError, BackupError, InitError) as error:
        sys.exit(f"Error: {error}")


def run_init(folder: Path) -> None:
    created = create_vault(folder)
    print(f"Created a vault in {folder.expanduser()}: {', '.join(created)}")
    print("Next: put this line into your .env, then start jankis:")
    print(f"VAULT_PATH={folder.expanduser().resolve()}")


def run_backup() -> None:
    settings = load_settings()
    if not settings.git_backup:
        print("Backup is off. Set GIT_BACKUP=on in .env to use it.")
        return
    print(back_up(settings.vault_path, datetime.now()))


def run_check() -> None:
    results = check.run_checks(datetime.now())
    print(check.report(results))
    if not check.all_passed(results):
        sys.exit(1)
