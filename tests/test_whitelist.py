"""Tests for the whitelist stage (:mod:`gzhseam.whitelist`).

These pin the m1 contract:

- platform-incompatible tags (``script``, ``canvas``, ``iframe``, ...) are
  removed *with* their contents;
- non-allowlisted but non-dangerous tags (``<agent-deck>``) are *unwrapped*
  (contents lifted into the parent);
- non-allowlisted attributes (including every ``on*`` event handler) are
  stripped;
- HTML comments are removed;
- the stage is idempotent (a second pass produces zero new violations).
"""

from __future__ import annotations

import sys
from pathlib import Path

# allow running tests from inside the build dir without installing the package
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gzhseam import whitelist  # noqa: E402


def test_empty_input_returns_empty_with_violation():
    out, v = whitelist.filter_html("")
    assert out == ""
    assert v == ["empty input"]


def test_drops_script_with_contents():
    out, v = whitelist.filter_html(
        "<p>before</p><script>alert('x')</script><p>after</p>"
    )
    assert "<script" not in out
    assert "alert" not in out
    assert "before" in out
    assert "after" in out
    assert any("script" in s for s in v)


def test_drops_canvas_iframe_video_with_contents():
    src = (
        "<section>"
        "<canvas id='c'>fallback</canvas>"
        "<iframe src='https://x.invalid'>x</iframe>"
        "<video src='https://x.invalid/v.mp4'></video>"
        "<p>kept</p>"
        "</section>"
    )
    out, v = whitelist.filter_html(src)
    assert "kept" in out
    assert "<canvas" not in out
    assert "<iframe" not in out
    assert "<video" not in out
    assert "fallback" not in out  # dropped with the canvas
    assert sum("dropped" in s for s in v) >= 3


def test_unwraps_non_allowlisted_tags_keep_contents():
    """Custom agent tags (<agent-deck>, <footer data-agent=...>) are unwrapped,
    their visible text is lifted into the parent so the body survives."""
    out, v = whitelist.filter_html(
        "<agent-deck><p>hello</p></agent-deck>"
    )
    assert "<agent-deck" not in out
    assert "hello" in out
    assert any("unwrapped" in s for s in v)


def test_strips_on_event_handlers():
    out, v = whitelist.filter_html(
        '<div onclick="x()" onmouseover="y()">content</div>'
    )
    assert "onclick" not in out
    assert "onmouseover" not in out
    assert "content" in out
    assert any("onclick" in s for s in v)


def test_strips_non_allowlisted_attrs_on_allowed_tag():
    out, v = whitelist.filter_html('<p data-agent="x" role="banner">copy</p>')
    assert "data-agent" not in out
    assert "role" not in out
    assert "copy" in out
    assert any("data-agent" in s for s in v)


def test_keeps_allowlisted_attrs():
    out, _ = whitelist.filter_html(
        '<img src="https://x.invalid/a.png" alt="alt" width="100" style="color:red">'
    )
    assert "src=" in out
    assert "alt=" in out
    assert "width=" in out
    assert "style=" in out


def test_removes_html_comments():
    out, v = whitelist.filter_html("<p>a</p><!-- comment --><p>b</p>")
    assert "comment" not in out
    assert "<!--" not in out
    assert any("comment" in s for s in v)


def test_drops_head_meta_link_title():
    """A full HTML document scaffold (DOCTYPE/html/head/body) collapses to a
    fragment — head children (meta/link/title) are dropped entirely."""
    src = (
        "<!DOCTYPE html><html><head>"
        "<meta charset='utf-8'><title>t</title><link rel='stylesheet' href='x'>"
        "</head><body><p>body</p></body></html>"
    )
    out, v = whitelist.filter_html(src)
    assert "body" in out  # text survives
    assert "<meta" not in out
    assert "<link" not in out
    assert "<title" not in out


def test_idempotent_second_pass_zero_violations():
    src = (
        "<agent-deck><p onclick='x()'>hi</p>"
        "<script>bad()</script></agent-deck>"
    )
    once, v1 = whitelist.filter_html(src)
    twice, v2 = whitelist.filter_html(once)
    assert once == twice
    assert v2 == []


def test_drop_tag_with_children_does_not_crash():
    """Regression for v0.2.0 ``fix-whitelist-crash-on-drop-tag-with-children``.

    A DROP_TAG parent whose element children are also in the ``find_all``
    snapshot must not crash with ``ValueError: Cannot replace an element with
    its contents when that element is not part of a tree``. bs4 ``decompose()``
    on the parent recursively destroys the children (blanks ``.name``, orphans
    ``.parent``); the snapshot still references those destroyed tags, so a
    later iteration hits the ``unwrap()`` branch on a detached tag. The guard
    at the top of the loop skips already-destroyed/detached tags.

    Covers the four ordinary coding-agent HTML patterns that reproduced the
    crash: ``<noscript>``, ``<video>``, ``<template>``, ``<form>`` — each with
    element children. Asserts no exception is raised AND the wash completes
    (a string fragment is returned and a drop violation is reported).
    """
    cases = {
        "noscript": "<noscript><p>x</p></noscript>",
        "video": '<video><source src="a"><track kind="subtitles"></video>',
        "template": "<template><div>y</div></template>",
        "form": "<form><label>L</label><input><button>b</button></form>",
    }
    for name, src in cases.items():
        out, v = whitelist.filter_html(src)  # must not raise
        assert isinstance(out, str), f"{name}: expected a string output"
        assert f"<{name}" not in out, f"{name}: dropped parent leaked into output"
        assert any("dropped" in s for s in v), (
            f"{name}: expected at least one 'dropped' violation"
        )


def test_head_only_input_serializes_empty_no_html_wrapper_leak():
    """Regression for v0.4.0 ``fix-serialize-fragment-leaks-html-head-wrapper``.

    A deck containing ONLY head-level DROP_TAGS (``script``/``style``/
    ``meta``/``title``/``link``) makes lxml place them in ``<head>`` and create
    NO ``<body>``. After :func:`_drop_disallowed_tags` decomposes those tags,
    ``soup.body is None`` and the pre-fix fallback
    ``container = soup.body or soup`` (whitelist.py) serialized the entire
    ``<html><head></head></html>`` document — exactly the document scaffolding
    the wash is contractually supposed to strip. The fix returns an empty
    fragment when ``soup.body is None`` (no body = no article content to emit).

    Covers the three head-only patterns that reproduced the leak end-to-end
    in the bug-hunt finding: script-only, style-only, meta+title. Pre-fix each
    case returned ``<html><head></head></html>``; post-fix each returns ``""``.
    """
    cases = {
        "script-only": "<script>alert(1)</script>",
        "style-only": "<style>body{}</style>",
        "meta+title": "<meta charset='utf-8'><title>T</title>",
    }
    for name, src in cases.items():
        out, v = whitelist.filter_html(src)
        # the document wrapper must NOT leak into the fragment
        assert "<html" not in out, f"{name}: <html> wrapper leaked into fragment: {out!r}"
        assert "<head" not in out, f"{name}: <head> wrapper leaked into fragment: {out!r}"
        assert out == "", f"{name}: expected empty fragment, got {out!r}"
        # the head-level tags are still reported as dropped (diagnostics survive)
        assert any("dropped" in s for s in v), f"{name}: expected a 'dropped' violation"


def test_normalize_fonts_head_only_input_no_wrapper_leak():
    """Regression for v0.4.0 ``fix-serialize-fragment-leaks-html-head-wrapper``
    (fonts stage).

    :func:`gzhseam.fonts.normalize_fonts` carried the identical
    ``container = soup.body or soup`` fallback (fonts.py), so a head-only input
    re-parsed through the font stage leaked the ``<html><head>...</html>``
    wrapper unchanged. The fix applies the same ``soup.body is None`` guard so
    the font stage returns an empty fragment rather than the document wrapper.

    Called directly (not through the pipeline) so the fonts-stage guard is
    exercised in isolation — the normal pipeline never reaches this path
    because :func:`whitelist.filter_html` already returns ``""`` for head-only
    input and ``normalize_fonts("")`` early-returns.
    """
    from gzhseam import fonts
    cases = {
        "script-only": "<script>alert(1)</script>",
        "meta+title": "<meta charset='utf-8'><title>T</title>",
    }
    for name, src in cases.items():
        out, _ = fonts.normalize_fonts(src)
        assert "<html" not in out, f"{name}: <html> wrapper leaked from fonts stage: {out!r}"
        assert "<head" not in out, f"{name}: <head> wrapper leaked from fonts stage: {out!r}"
        assert out == "", f"{name}: expected empty fragment from fonts stage, got {out!r}"


def test_sample_deck_fixture_washes_clean():
    """The committed sample deck (coding-agent output) must wash without
    leaving any platform-incompatible tag in the output."""
    deck = (
        Path(__file__).parent / "fixtures" / "sample_deck.html"
    ).read_text(encoding="utf-8")
    out, v = whitelist.filter_html(deck)
    assert "<script" not in out
    assert "<canvas" not in out
    assert "<iframe" not in out
    assert "<video" not in out
    assert "onclick" not in out
    assert "<!--" not in out
    assert v  # at least one violation reported (we expect several)


# --- v0.9.0 regressions ------------------------------------------------------


def test_style_property_whitelist_strips_disallowed_props():
    """v0.9.0 ``fix-style-property-whitelist-never-enforced``.

    ``ALLOWED_STYLE_PROPS`` was declared, exported and referenced from two
    `fonts.normalize_style` docstrings, but ``_filter_attrs`` copied every
    ``style`` value verbatim — so ``position:fixed``/``top``/``left`` shipped
    as a "clean" wash (zero violations, exit 0) and the editor stripped them
    on paste. Pre-fix: the whole style survived and ``v == []``.
    """
    out, v = whitelist.filter_html(
        '<p style="position:fixed;top:0;left:0;color:red">x</p>'
    )
    assert "position" not in out
    assert "top" not in out
    assert "left" not in out
    assert "color:red" in out
    assert any(
        "stripped style props" in s and "position" in s for s in v
    ), v
    # idempotent: the already-filtered output reports nothing new
    out2, v2 = whitelist.filter_html(out)
    assert out2 == out
    assert v2 == []


def test_style_property_whitelist_keeps_quoted_semicolon_values():
    """The property splitter is quote/paren-aware: a ``;`` inside a quoted
    value or ``url(...)`` is not a declaration boundary, so a ``data:`` URI
    survives a co-occurring strip; custom properties stay (a kept
    ``var(--x)`` consumer would break if its definition were dropped)."""
    src = (
        "<p style='background: url(\"data:image/png;base64,iVBOR=;x\") "
        "no-repeat; color: red; overflow: hidden'>q</p>"
    )
    out, v = whitelist.filter_html(src)
    assert 'url("data:image/png;base64,iVBOR=;x") no-repeat' in out
    assert "color: red" in out
    assert "overflow" not in out  # outside the subset, reported (fails pre-v0.9.0)
    assert any("overflow" in s and "stripped style props" in s for s in v), v

    src = '<p style="--brand: red; color: var(--brand)">v</p>'
    out, v = whitelist.filter_html(src)
    assert "--brand: red" in out
    assert "color: var(--brand)" in out
    assert v == []


def test_style_property_whitelist_drops_emptied_style_attr():
    """A style whose every declaration is outside the subset is removed
    entirely rather than emitted as ``style=""``."""
    out, v = whitelist.filter_html('<p style="position:fixed;top:0">z</p>')
    assert "style" not in out
    assert out == "<p>z</p>"
    assert any("stripped style props" in s for s in v)


def test_allowed_tags_override_can_relax_a_drop_tag():
    """v0.9.0 ``fix-allowed-tags-override-cannot-relax-drop-tags``.

    ``_drop_disallowed_tags`` checked ``DROP_TAGS`` before ``allowed_tags``, so
    an override that re-admitted a DROP_TAGS member was silently ignored: the
    tag was still dropped (contents and all) and reported as
    "platform-incompatible" — a flag accepted and then doing nothing. Pre-fix:
    ``('<video src="x">keep me</video>', {'video'}-relaxed)`` returned ``''``.
    """
    relaxed = whitelist.ALLOWED_TAGS | frozenset({"video"})
    out, v = whitelist.filter_html(
        '<video src="x">keep me</video>', allowed_tags=relaxed
    )
    assert "<video" in out
    assert "keep me" in out
    assert not any("dropped <video>" in s for s in v)

    # the default policy still drops it with its contents
    out_default, v_default = whitelist.filter_html('<video src="x">keep me</video>')
    assert out_default == ""
    assert any("dropped <video>" in s for s in v_default)


def test_allowed_tags_override_still_unwraps_non_drop_tags():
    """Relaxing the whitelist must not turn ordinary unknown tags into drops:
    they are still unwrapped and their text survives."""
    relaxed = whitelist.ALLOWED_TAGS | frozenset({"video"})
    out, v = whitelist.filter_html("<marquee>hi</marquee>", allowed_tags=relaxed)
    assert "<marquee" not in out
    assert "hi" in out
    assert any("unwrapped <marquee>" in s for s in v)


def test_script_url_href_is_stripped():
    """v0.9.0 ``fix-script-url-in-href-survives-wash``.

    The attribute whitelist was name-only, so an allowed ``href`` carrying an
    executable-scheme URL shipped with zero violations while ``on*`` handlers
    (the same XSS smell) were stripped. Character references are already
    decoded by the parser, and scheme resolution ignores whitespace/control
    characters, so all four forms must be caught. Pre-fix: every case kept the
    href and reported ``[]``.
    """
    cases = [
        '<a href="javascript:alert(1)">x</a>',
        '<a href="java&#115;cript:alert(1)">x</a>',
        '<a href="  JavaScript:alert(1)">x</a>',
        '<a href="vbscript:msgbox(1)">x</a>',
    ]
    for src in cases:
        out, v = whitelist.filter_html(src)
        assert "javascript" not in out.lower(), (src, out)
        assert "vbscript" not in out.lower(), (src, out)
        assert ">x</a>" in out, (src, out)  # the visible link text survives
        assert any("stripped attrs" in s and "href" in s for s in v), (src, v)


def test_script_url_guard_keeps_legitimate_urls():
    """The URL guard is value-level only for the two script schemes: normal
    links and inline ``data:image`` URIs are untouched."""
    out, v = whitelist.filter_html('<a href="https://example.invalid/x">ok</a>')
    assert 'href="https://example.invalid/x"' in out
    assert v == []

    out, v = whitelist.filter_html('<img src="data:image/png;base64,iVBOR=">')
    assert 'src="data:image/png;base64,iVBOR="' in out
    assert v == []
