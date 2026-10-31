"""Version-lockstep test — every version surface must agree.

Pins the single-source-of-truth invariant: the ``VERSION`` file, the package
``__version__``, the ``pyproject.toml`` ``[project] version``, and the CLI
``--version`` output must all report the same version string. A drift here
(e.g. a release that bumps ``pyproject.toml`` but forgets ``VERSION``) is the
canonical silent-release defect this guard catches going forward.

``web/site.json`` carries ``meta.content_version`` and a ``footer.tag`` that
leads with the bare version (both introduced by the v0.7.0 site refresh), the
``README.md`` / ``README.en.md`` hero lines carry ``vX.Y.Z``, and
``docs/demo-results.json`` — the README-linked "Demo record" and the site's
``meta.demo_source`` — carries its own ``version`` field. Those surfaces are
the second lockstep ring below (``test_version_lockstep_public_surfaces``):
docs/demo-results.json sat stale at 0.5.0 through the v0.6.0 and v0.7.0
releases because no guarded surface covered it, so a release that bumps the
first ring but forgets the second must fail here too.
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

from click.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gzhseam import __version__  # noqa: E402
from gzhseam import cli as cli_mod  # noqa: E402


def _read_version_file() -> str:
    return (ROOT / "VERSION").read_text(encoding="utf-8").strip()


def _read_pyproject_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)["project"]["version"]


def _read_cli_version() -> str:
    r = CliRunner().invoke(cli_mod.cli, ["--version"])
    assert r.exit_code == 0, r.output
    # click version_option prints "gzhseam, version X.Y.Z"
    return r.output.strip().split()[-1]


def test_version_lockstep():
    """VERSION == __version__ == pyproject.toml version == CLI --version."""
    surfaces = {
        "VERSION file": _read_version_file(),
        "__version__": __version__,
        "pyproject.toml": _read_pyproject_version(),
        "CLI --version": _read_cli_version(),
    }
    distinct = set(surfaces.values())
    assert len(distinct) == 1, f"version surfaces drifted: {surfaces}"


def test_version_lockstep_public_surfaces():
    """The public version surfaces agree with the VERSION file.

    docs/demo-results.json sat stale at 0.5.0 through the v0.6.0 and v0.7.0
    releases (both shipped with the first lockstep ring green) because no test
    covered it — it is the README-linked "Demo record" and the site's
    ``meta.demo_source``, so the drift was public. web/site.json gained
    ``meta.content_version`` + a version-leading ``footer.tag`` in the v0.7.0
    site refresh; both READMEs carry the version as ``vX.Y.Z``.
    """
    version = _read_version_file()
    v_prefixed = f"v{version}"

    demo_record = json.loads(
        (ROOT / "docs" / "demo-results.json").read_text(encoding="utf-8")
    )
    site = json.loads(
        (ROOT / "web" / "site.json").read_text(encoding="utf-8")
    )
    surfaces = {
        "docs/demo-results.json version": demo_record["version"],
        "web/site.json meta.content_version": site["meta"]["content_version"],
    }
    for name, value in surfaces.items():
        assert value == version, (
            f"{name} is {value!r} but VERSION is {version!r} — bump it in the "
            f"release commit so the public record cannot lag the release"
        )

    footer_tag = site["footer"]["tag"]
    assert footer_tag.startswith(f"{version} "), (
        f"web/site.json footer.tag {footer_tag!r} does not lead with "
        f"{version!r}"
    )

    for readme in ("README.md", "README.en.md"):
        text = (ROOT / readme).read_text(encoding="utf-8")
        assert f"`{v_prefixed}`" in text, (
            f"{readme} no longer carries the backticked `{v_prefixed}` "
            f"version token"
        )
