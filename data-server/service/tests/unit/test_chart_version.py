"""The Helm chart deploys a data server that exists: its appVersion, the image tag it installs
by default, is a released Data Server version (a dated `[Data Server <version>]` heading in
CHANGELOG.md) no newer than this data server. A data-server release does not need a chart
release of its own: the chart keeps deploying the release it was made for until it is bumped."""

import re
from pathlib import Path

DATA_SERVER = Path(__file__).resolve().parents[3]
REPO = DATA_SERVER.parent


def semver(text: str) -> tuple:
    return tuple(int(n) for n in text.split("."))


def test_the_chart_deploys_a_released_data_server_no_newer_than_this_one():
    pyproject = (DATA_SERVER / "service" / "pyproject.toml").read_text()
    chart = (DATA_SERVER / "helm" / "symposium-helm" / "Chart.yaml").read_text()
    changelog = (REPO / "CHANGELOG.md").read_text()
    version = re.search(r'^version = "(.+)"$', pyproject, re.MULTILINE).group(1)
    app_version = re.search(r'^appVersion: "(.+)"$', chart, re.MULTILINE).group(1)
    released = re.findall(
        r"^## \[Data Server (\d+\.\d+\.\d+)\] - \d{4}-\d{2}-\d{2}$",
        changelog,
        re.MULTILINE,
    )
    assert app_version in released, (
        f"Chart.yaml's appVersion {app_version} is not a released Data Server version "
        f"in CHANGELOG.md ({', '.join(released)})"
    )
    assert semver(app_version) <= semver(version), (
        f"Chart.yaml's appVersion {app_version} is newer than the data server, {version}"
    )
