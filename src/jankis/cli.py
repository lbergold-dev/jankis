"""Command line: `jankis` starts the server, `jankis backup` backs up the vault once."""

import argparse
import sys
from datetime import datetime

from jankis import server
from jankis.backup import BackupError, back_up
from jankis.config import ConfigError, load_settings


def main() -> None:
    parser = argparse.ArgumentParser(prog="jankis", description="Start the Jankis server.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("backup", help="commit and push the vault once (needs GIT_BACKUP=on)")
    command = parser.parse_args().command
    try:
        if command == "backup":
            run_backup()
        else:
            server.main()
    except (ConfigError, BackupError) as error:
        sys.exit(f"Error: {error}")


def run_backup() -> None:
    settings = load_settings()
    if not settings.git_backup:
        print("Backup is off. Set GIT_BACKUP=on in .env to use it.")
        return
    print(back_up(settings.vault_path, datetime.now()))
