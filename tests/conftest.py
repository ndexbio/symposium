"""The top-level test suite's lifecycle (tests/suite.py): setUp once before any test, tearDown
once after the last, and the fixtures its tests share.

With SYMPOSIUM_TEST_DOCKER=false (`make test DOCKER=false`, CI's Windows job) no container is
started: the suites that need none run in full, and a test that asks for the server is skipped."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from suite import Suite, found_demo

ROOT = pytest.StashKey[Path]()
DOCKER = os.environ.get("SYMPOSIUM_TEST_DOCKER", "true") != "false"


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    """The suite's one directory, in the platform's temporary directory; pytest's own temporary
    paths live inside it, so deleting it at the end leaves nothing from the run behind."""
    root = Path(tempfile.mkdtemp(prefix="symposium-suite-"))
    config.option.basetemp = str(root / "tmp")
    config.stash[ROOT] = root


def pytest_unconfigure(config):
    root = config.stash.get(ROOT, None)
    if root is not None:
        Suite(root).purge()


@pytest.fixture(scope="session", autouse=True)
def suite(request) -> Suite:
    """setUp before the first test, tearDown after the last, whatever the tests did."""
    suite = Suite(request.config.stash[ROOT])
    if not DOCKER:
        yield suite  # no container: only the suites that need none run
        return
    try:
        suite.set_up()
        yield suite
    finally:
        suite.tear_down()


def needs_docker():
    if not DOCKER:
        pytest.skip("needs Docker")


@pytest.fixture(scope="session")
def server(suite):
    needs_docker()
    return suite.server


@pytest.fixture(scope="session")
def cli(suite):
    needs_docker()
    return suite.cli


@pytest.fixture(scope="session")
def skill(suite):
    needs_docker()
    return suite.skill


@pytest.fixture(autouse=True)
def clean_slate(request, suite):
    """Every test starts with no skill sessions on the suite's machine, and one that uses the
    data server from an empty, operational one (`Suite.clean`)."""
    suite.clean(request.node)
    yield


@pytest.fixture
def root_dir(tmp_path, server, cli) -> Path:
    """A working directory whose context is root's session for an existing `demo`
    community, whose first community admin, `steward`, is invited."""
    return found_demo(cli, server, tmp_path)
