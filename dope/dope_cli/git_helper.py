"""Utilities to manipulate Git repositories."""

import argparse
import json
import logging
import os
import pathlib
import subprocess
from datetime import date
from typing import Any

from colorama import Fore, Style

from dope.config import get_config


class _DirtyJupyterNotebook(Exception):
    """Cannot commit."""


class GitHelper:
    """
    Git utilities.
    """

    @staticmethod
    def add_arguments(parser: argparse.ArgumentParser) -> None:
        """
        Add arguments to the provided argument parser.

        This method is expected to run before parser.parse_args() is invoked.
        """
        parser.add_argument(
            "-g",
            "--git-commit-daily",
            dest="git_commit_daily",
            nargs="?",
            default=False,  # When not provided.
            help=(
                "Create a daily git commit - with message YYYY-MM-DD. "
                "Only works in configured directories "
                "(show them with '-g list', process them all with '-g all')."
            ),
        )

    @staticmethod
    def process(args: dict[str, Any]) -> int:
        """
        Executing user's requests related to Git version control.
        """
        match args["git_commit_daily"]:
            case False:  # -g not given
                return 0
            case None:  # -g without parameters
                return GitHelper._process_cwd()
            case "list":
                return GitHelper._list_repos()
            case "all":
                return GitHelper._process_all()
            case _:
                raise ValueError("Unknown option to '--git-commit-daily / -g'.")

    @staticmethod
    def _get_daily_repos() -> list[pathlib.PosixPath]:

        logger = logging.getLogger(__name__)

        daily_repos = get_config().get("git-commit-daily-repos", None)
        if daily_repos is None:
            raise ValueError("'git-commit-daily-repos' not found in configuration.")
        if not isinstance(daily_repos, list) or not any(isinstance(r, str) for r in daily_repos):
            raise TypeError("'git-commit-daily-repos' is not a list of paths.")

        daily_repos = [pathlib.PosixPath(p).expanduser().absolute() for p in daily_repos]

        for dr in daily_repos:
            assert dr.exists(), f"'{dr}' not found."
            assert dr.is_dir(), f"'{dr}' is not a directory."
            assert dr.is_relative_to(pathlib.PosixPath.home()), (
                f"'{dr}' is not in my home directory."
            )

        logger.info("git-commit-daily-repos: %s", daily_repos)
        return daily_repos

    @staticmethod
    def _process_cwd() -> int:

        daily_repos = GitHelper._get_daily_repos()

        cwd = pathlib.Path.cwd()
        if cwd not in daily_repos:
            raise ValueError("Your directory is not configured to support -g/--git-commit-daily.")

        prefix = f"{Style.BRIGHT}~/{cwd.relative_to(pathlib.PosixPath.home())}{Style.RESET_ALL}"

        print(f"{prefix}: CLEANING UP Jupyter notebooks.")
        for file_path in cwd.rglob("*.ipynb"):
            try:
                GitHelper._clean_up_ipynb(file_path=file_path)
            except _DirtyJupyterNotebook:
                print("EXITING\n")
                return 0
        print()

        print(f"{prefix}: ADDING files to staging area.")
        _ = GitHelper._run_git_command(args=["add", ".", "-v"])
        print()

        print(f"{prefix}: STATUS")
        lines_status = GitHelper._run_git_command(args=["status", "-u", "--short", "--branch"])
        for line in lines_status:
            print(f"\t{line}")
        print()
        assert len(lines_status) >= 1
        if len(lines_status) == 1:
            branch_status = lines_status[0]
            if "[ahead" in branch_status and branch_status.endswith("]"):
                print(f"{prefix}: PUSHING")
                for line in GitHelper._run_git_command(args=["push", "--force"]):
                    print(f"\t{line}")
                print()
            print(f"{prefix}: Nothing in staging area, EXITING.\n")
            return 1

        actual_commit_log = date.today().isoformat()
        print(f"{prefix}: ACTUAL COMMIT: {actual_commit_log}")
        print()

        lines_latest_commit = GitHelper._run_git_command(args=["show", "-s", "--format=%s"])
        assert len(lines_latest_commit) == 1
        latest_commit_log = lines_latest_commit[0]
        print(f"{prefix}: LATEST COMMIT: {latest_commit_log}")
        print()

        if latest_commit_log == actual_commit_log:
            print(f"{prefix}: AMENDING '{actual_commit_log}'")
            _ = GitHelper._run_git_command(args=["commit", "--amend", "--no-edit"])
        else:
            print(f"{prefix}: COMMITTING '{actual_commit_log}'")
            _ = GitHelper._run_git_command(args=["commit", "-m", actual_commit_log, "-v"])
        print()

        print(f"{prefix}: FETCHING")
        _ = GitHelper._run_git_command(args=["fetch"])
        lines_status = GitHelper._run_git_command(args=["status", "--branch", "--short"])
        for line in lines_status:
            print(f"\t{line}")
        print()

        print(f"{prefix}: PUSHING")
        for line in GitHelper._run_git_command(args=["push", "--force"]):
            print(f"\t{line}")
        print()

        print(f"{prefix}: CLEANING_UP")
        _ = GitHelper._run_git_command(args=["gc"])
        print()

        print(f"{prefix}: EXITING\n")
        return 1

    @staticmethod
    def _process_all() -> int:
        for dr in GitHelper._get_daily_repos():
            os.chdir(dr)
            GitHelper._process_cwd()
        return 1

    @staticmethod
    def _list_repos() -> int:
        print("Configured git repositories with daily commits:\n")
        for dr in GitHelper._get_daily_repos():
            print(
                Style.BRIGHT
                + "~/"
                + str(dr.relative_to(pathlib.PosixPath.home()))
                + Style.RESET_ALL
            )
            os.chdir(dr)
            subprocess.run(
                ["/usr/bin/git", "status", "--untracked-files", "--short", "--branch"], check=True
            )
            print()
        return 1

    @staticmethod
    def _run_git_command(args: list[str]) -> list[str]:
        logger = logging.getLogger(__name__)
        logger.debug("git args: %s", args)
        proc: subprocess.CompletedProcess[str] = subprocess.run(
            ["/usr/bin/git", *args],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        lines = [x.strip() for x in proc.stdout.splitlines()]
        if proc.returncode != 0:
            for line in lines:
                line_ = line.strip()
                if line_:
                    print(f"\t{Fore.BLUE}{line}{Style.RESET_ALL}")
            print(f"\t{Fore.BLUE}----------------{Style.RESET_ALL}")
        for line in lines:
            line_ = line.strip()
            if line_:
                logger.info("%s", line_)
        logger.info("%s", "----------------")
        proc.check_returncode()
        return lines

    @staticmethod
    def _clean_up_ipynb(file_path: pathlib.Path) -> None:
        """Remove run-time data from a Jupyter Notebook file."""
        file_path_rel = file_path.relative_to(pathlib.PosixPath.cwd())

        assert file_path.exists()
        assert file_path.is_file()
        assert file_path.suffix == ".ipynb"
        logger = logging.getLogger(__name__)
        logger.info("Looking into '%s'", file_path)
        with file_path.open("rb") as fp:
            data = json.load(fp=fp)
        file_changed = False
        assert "cells" in data
        for i, cell in enumerate(data["cells"]):
            if "execution_count" in cell and cell["execution_count"] is not None:
                data["cells"][i]["execution_count"] = None
                file_changed = True
            if "outputs" in cell:
                assert isinstance(cell["outputs"], list)
                if cell["outputs"]:
                    data["cells"][i]["outputs"] = []
                    file_changed = True

        if file_changed:
            print(f"\t\t'{file_path_rel}' needs cleaning, proceed? [y/N]")
            if input() in ("y", "Y"):
                with file_path.open("w", encoding="utf-8") as fp:
                    json.dump(obj=data, fp=fp, indent=2)
                print("\t\t\tDone.")
            else:
                print("\t\t\tSkipped.")
                raise _DirtyJupyterNotebook
        else:
            logger.info("'%s' is clean.", file_path_rel)
        return
