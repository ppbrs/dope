"""
Executing user requests related to vector images.
"""

import argparse
import logging
import pathlib
import subprocess
from typing import Any

import tomli

from dope.config import get_vault_paths


class Vector:
    """Namespace for functions that generate vector images."""

    @staticmethod
    def process(args: dict[str, Any]) -> int:
        """
        Executing user's requests related to vector images.
        """
        if not args["vector"]:
            return 0

        ok_count, fail_count, skip_count = 0, 0, 0
        vault_dirs = get_vault_paths(filter=args["vault"])
        for vault_dir in vault_dirs:
            for path in vault_dir.glob("**/*.*"):
                match path.suffix:
                    case ".toml":
                        match Vector._process_toml(path=path, vault_dir=vault_dir):
                            case True:
                                ok_count += 1
                            case False:
                                fail_count += 1
                            case None:
                                skip_count += 1
                    case ".py":
                        match Vector._process_py(path=path, vault_dir=vault_dir):
                            case True:
                                ok_count += 1
                            case False:
                                fail_count += 1
                            case None:
                                skip_count += 1

        print(f"\nVECTOR: DONE, {ok_count} converted, {fail_count} failed, {skip_count} skipped.\n")
        return 0

    @staticmethod
    def _process_toml(path: pathlib.PosixPath, vault_dir: pathlib.PosixPath) -> bool | None:
        with path.open("rb") as f:
            try:
                svg = tomli.load(f).get("svg")
            except tomli.TOMLDecodeError as err:
                toml_rel_path = path.relative_to(vault_dir.parent)
                err.add_note(f"Error parsing '{toml_rel_path}'.")
                raise err
        path_ = path.relative_to(vault_dir)
        match svg:
            case None:
                print(f"VECTOR: '{path_}' is TOML but not compatible with TOML2SVG.")
                return None
            case True:
                return Vector._run_toml2svg(path=path, vault_dir=vault_dir)
            case _:
                print(f"VECTOR: '{path_}' has unexpected 'svg' value: {svg!r}.")
                return None

    @staticmethod
    def _process_py(path: pathlib.PosixPath, vault_dir: pathlib.PosixPath) -> bool | None:
        logger = logging.getLogger(__name__)
        path_ = path.relative_to(vault_dir)
        try:
            line1 = path.read_text(encoding="utf-8").splitlines()[0]
        except Exception:
            logger.exception(f"Error opening {vault_dir.name}/{path_}.")
            return False
        if line1 == "#!dope":
            print(
                f"VECTOR: '{vault_dir.name}/{path.relative_to(vault_dir)}', running in PYTHON ..."
            )
            conversion_proc = subprocess.run(
                ["python3", path],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            if conversion_proc.returncode == 0:
                print("\t...OK")
                return True
            else:
                print("\t...FAIL")
                print("----------------------------------------------------------------")
                for line in conversion_proc.stdout.splitlines():
                    print(line)
                print("----------------------------------------------------------------")
                return False
        return None

    @staticmethod
    def _run_toml2svg(path: pathlib.PosixPath, vault_dir: pathlib.PosixPath) -> bool:
        print(
            f"VECTOR: '{vault_dir.name}/{path.relative_to(vault_dir)}', converting to SVG with TOML2SVG ..."
        )
        conversion_proc = subprocess.run(
            ["toml2svg", path],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if conversion_proc.returncode == 0:
            print("\t...OK")
            return True
        else:
            print("\t...FAIL")
            print("----------------------------------------------------------------")
            for line in conversion_proc.stdout.splitlines():
                print(line)
            print("----------------------------------------------------------------")
            return False

    @staticmethod
    def add_arguments(parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--vector",
            dest="vector",
            action="store_true",
            help="Find all descriptions of vector images and regenerate them.",
        )
