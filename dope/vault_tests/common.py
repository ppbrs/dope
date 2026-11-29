"""Common code for tests."""

import argparse
from pathlib import PosixPath
from typing import Any

import pytest

from dope.config import get_vault_paths

# Notes and other files cannot contain these symbols:
RESERVED_SYMBOLS = ["`", "[", "]", "'", '"']


def _get_vault_paths_tests() -> list[PosixPath]:
    """
    A wrapper around get_vault_paths() that filters vault names.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", nargs="*", action="store")
    pytest_args, _ = parser.parse_known_args()
    return get_vault_paths(filter=pytest_args.vault)


# pytest parametrization iterating over all configured vaults.
vault_dirs = pytest.mark.parametrize(
    argnames="vault_dir",
    argvalues=(v_dirs := _get_vault_paths_tests()),
    ids=[v_dir.name for v_dir in v_dirs],
)


def _get_vault_dirs_subdirs_parametrization() -> dict[str, Any]:
    """
    Prepare parametrization parameters for @vault_dirs_subdirs
    """
    argnames = "vault_dir_subdir"
    argvalues: list[tuple[PosixPath, PosixPath]] = []
    ids: list[str] = []
    v_dirs_ = _get_vault_paths_tests()
    for v_dir in v_dirs_:
        assert v_dir.is_absolute()
        dirs_with_md = {p.parent for p in v_dir.rglob("*.md")}
        for d in sorted(dirs_with_md):
            assert d.is_absolute()
            argvalues.append((v_dir, d))
            ids.append(f"{v_dir.name}/{d.relative_to(v_dir)}")
    return {
        "argnames": argnames,
        "argvalues": argvalues,
        "ids": ids,
    }


# pytest parametrization iterating over all subdirectories of configured vaults that
# contain markdown notes.
vault_dirs_subdirs = pytest.mark.parametrize(**_get_vault_dirs_subdirs_parametrization())
