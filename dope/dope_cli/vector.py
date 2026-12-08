"""
Executing user requests related to vector images.
"""

import argparse
import logging
import pathlib
import subprocess as sp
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

        ok_count, fail_count = 0, 0
        vault_dirs = get_vault_paths(filter=args["vault"])
        for vault_dir in vault_dirs:
            for path in vault_dir.glob("**/*.toml"):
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
                    case True:
                        if Vector._run_toml2svg(path=path, vault_dir=vault_dir):
                            ok_count += 1
                        else:
                            fail_count += 1
                    case _:
                        print(f"VECTOR: '{path_}' has unexpected 'svg' value: {svg!r}.")
        print(f"\nVECTOR: DONE, {ok_count} converted, {fail_count} failed.\n")
        return 0

    @staticmethod
    def _run_toml2svg(path: pathlib.PosixPath, vault_dir: pathlib.PosixPath) -> bool:
        _logger = logging.getLogger(__name__)
        print(f"VECTOR: '{path.relative_to(vault_dir)}', converting to SVG ...")
        conversion_proc = sp.run(
            ["toml2svg", path],
            check=False,
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            text=True,
        )
        if conversion_proc.returncode == 0:
            print("\t...OK")
            return True
        else:
            _logger.error("\t...FAIL")
            for line in conversion_proc.stdout.splitlines():
                _logger.debug(line)
            return False

    @staticmethod
    def add_arguments(parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--vector",
            dest="vector",
            action="store_true",
            help="Find all descriptions of vector images and regenerate them.",
        )
