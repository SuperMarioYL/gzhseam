"""公众号 HTML tag/attribute whitelist — the hard floor of the seam.

The 公众号 native editor enforces a conservative HTML subset: a fixed tag
whitelist, a fixed attribute whitelist (mostly ``style`` + media src/alt), and
zero ``on*`` event handlers. Pasting HTML that violates the whitelist results in
silent tag/attr stripping — the layout collapses and the creator has to fall
back to re-running the agent. This module is the deterministic translation that
pre-empts the strip.

The whitelist here is a *conservative* subset derived from observed 公众号
editor behavior. It is intentionally narrower than what some decks ship
(``<canvas>``, ``<iframe>``, ``<script>`` are dropped outright; ``<video>``
and ``<audio>`` are dropped too — the 公众号 editor does not accept them in
article body). Schema is remote-platform and unverifiable locally — field-check
before relying on it for production (see ``mvp_plan.md`` §5 m2 kill-gate).
"""

from __future__ import annotations

from collections.abc import Mapping

from bs4 import BeautifulSoup, Comment, Tag

# --- tag whitelist ----------------------------------------------------------

#: Tags the 公众号 editor accepts in article body. Membership decides survival:
#: anything else is either unwrapped (contents lifted into the parent) or
#: dropped (contents discarded) — :data:`DROP_TAGS` decides which, it does not
#: override membership. An ``allowed_tags`` override that re-admits a
#: :data:`DROP_TAGS` member therefore keeps that tag.
ALLOWED_TAGS: frozenset[str] = frozenset(
    {
        # structure
        "section", "div", "span", "p", "br", "hr",
        # headings
        "h1", "h2", "h3", "h4", "h5", "h6",
        # lists
        "ul", "ol", "li",
        # emphasis
        "strong", "b", "em", "i", "u", "s", "del", "ins", "sub", "sup", "small",
        "mark",
        # tables
        "table", "thead", "tbody", "tfoot", "tr", "td", "th", "caption",
        "colgroup", "col",
        # media (src must be 公众号 CDN for <img>; enforced in cdn stage)
        "img", "figure", "figcaption",
        # links (公众号 strips href in body except in some contexts; we keep
        # the tag so the editor can decide)
        "a",
        # code (often stripped by the editor, but harmless to keep)
        "pre", "code",
        # blockquote
        "blockquote",
    }
)

#: Tags whose *contents* are also discarded (not lifted into parent) when they
#: are not in :data:`ALLOWED_TAGS`. They are either actively dangerous
#: (``script``), platform-incompatible
#: (``canvas``, ``iframe``, ``video``, ``audio``, ``object``, ``embed``), or
#: meta/structural noise from a coding-agent's HTML scaffold
#: (``style``, ``link``, ``meta``, ``base``, ``title``). Note: ``html``,
#: ``body``, ``head`` are intentionally NOT in this set — they are parser
#: scaffolding and are skipped silently (see :data:`PARSER_SCAFFOLD_TAGS`).
#:
#: This set only decides *how* a non-allowed tag is removed; an explicit
#: ``allowed_tags`` override that re-admits one of these tags keeps it (the
#: caller owns the policy — see :func:`filter_html`).
DROP_TAGS: frozenset[str] = frozenset(
    {
        "script", "style", "noscript", "template",
        "canvas", "svg", "math",
        "iframe", "video", "audio", "source", "track",
        "object", "embed", "applet", "param",
        "form", "input", "button", "textarea", "select", "option", "label",
        "fieldset", "legend", "optgroup", "datalist", "output", "progress",
        "meter",
        "link", "meta", "base", "title",
        "frame", "frameset", "noframes",
        "portal",
    }
)

# --- attribute whitelist ----------------------------------------------------

#: Attributes the 公众号 editor tolerates on the tags above. Anything else is
#: dropped. ``style`` survives (with its CSS subset normalized in :mod:`fonts`);
#: ``on*`` event handlers are always dropped (they are stripped by the editor
#: anyway and are an XSS smell).
ALLOWED_ATTRS: Mapping[str, frozenset[str]] = {
    "*": frozenset({"style", "class", "id", "title", "align"}),
    "img": frozenset({"src", "alt", "width", "height", "style", "class"}),
    "a": frozenset({"href", "title", "style", "class"}),
    "table": frozenset({"border", "cellpadding", "cellspacing", "style", "class", "width"}),
    "td": frozenset({"colspan", "rowspan", "style", "class", "align", "valign", "width", "height"}),
    "th": frozenset({"colspan", "rowspan", "style", "class", "align", "valign", "scope", "width", "height"}),
    "col": frozenset({"span", "style", "width"}),
    "colgroup": frozenset({"span", "style", "width"}),
    "ol": frozenset({"start", "type", "style", "class"}),
    "ul": frozenset({"style", "class"}),
    "br": frozenset({"clear"}),
    "hr": frozenset({"style", "class"}),
}

#: CSS properties allowed inside inline ``style``. The 公众号 editor allows a
#: rich inline-style subset (it is how 秀米/135 style content) — we keep a
#: generous allow-list and normalize ``font-family`` separately in
#: :mod:`gzhseam.fonts`. Declarations whose property is outside this set are
#: stripped and reported by :func:`_filter_attrs` (v0.9.0 — before that the set
#: was declared and documented but never enforced, so layout-breaking CSS such
#: as ``position:fixed`` shipped as a "clean" wash).
ALLOWED_STYLE_PROPS: frozenset[str] = frozenset(
    {
        "color", "background-color", "background",
        "font-size", "font-weight", "font-style", "font-family",
        "line-height", "letter-spacing", "text-indent",
        "text-align", "text-decoration", "text-transform",
        # inert on non-pseudo elements (``content`` only applies to ::before /
        # ::after, which inline style cannot target), so keeping it cannot
        # change paste layout and dropping it would destroy author data.
        "content",
        "margin", "margin-top", "margin-bottom", "margin-left", "margin-right",
        "padding", "padding-top", "padding-bottom", "padding-left", "padding-right",
        "border", "border-top", "border-bottom", "border-left", "border-right",
        "border-color", "border-width", "border-style", "border-radius",
        "width", "height", "max-width", "min-width", "max-height", "min-height",
        "display", "float", "clear",
        "list-style", "list-style-type",
        "vertical-align", "white-space", "word-break", "word-spacing",
        "box-sizing", "opacity",
        "box-shadow",
    }
)

#: Attributes whose *value* is validated, not just their name. ``on*`` handlers
#: are stripped as an XSS smell (see :func:`_attr_allowed`); an allowed
#: ``href``/``src`` carrying an executable-scheme URL is the same smell and was
#: previously shipped with zero violations.
URL_ATTRS: frozenset[str] = frozenset({"href", "src"})

#: URL schemes that execute script. ``data:`` is deliberately absent: inline
#: ``data:image`` URIs on ``<img src>`` are a normal deck pattern.
SCRIPT_URL_SCHEMES: frozenset[str] = frozenset({"javascript", "vbscript"})


# ---------------------------------------------------------------------------


def _attr_allowed(
    tag_name: str,
    attr_name: str,
    allowed_attrs: Mapping[str, frozenset[str]] = ALLOWED_ATTRS,
) -> bool:
    """Whether ``attr_name`` is allowed on ``tag_name`` per the whitelist."""
    name = attr_name.lower()
    if name.startswith("on"):  # event handlers always stripped
        return False
    # v0.7.0 ``fix-allowed-attrs-override-without-star-key-crashes-wash``: a
    # per-call override Mapping that omits the ``"*"`` key (documented usage —
    # overrides replace the defaults, see :func:`filter_html`) used to raise a
    # bare ``KeyError: '*'`` on the first tag the mapping does not name,
    # aborting the whole wash. Fall back to deny-all instead: an incomplete
    # override strips more (reported in the violations list), never crashes.
    allowed = allowed_attrs.get(tag_name, allowed_attrs.get("*", frozenset()))
    return name in allowed


def _has_script_scheme(value: str) -> bool:
    """Whether ``value`` is a URL in an executable scheme.

    v0.9.0 ``fix-script-url-in-href-survives-wash``: the attribute whitelist was
    name-only, so ``href="javascript:alert(1)"`` passed a wash with zero
    violations while ``on*`` handlers (the same XSS smell) were stripped. The
    URL is normalized the way a browser resolves it — the HTML parser has
    already decoded character references (``java&#115;cript:``), and ASCII
    whitespace/control characters between the scheme and the colon are ignored.
    """
    compact = "".join(
        ch
        for ch in value
        if not (ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F)
    ).lower()
    scheme, sep, _ = compact.partition(":")
    return bool(sep) and scheme in SCRIPT_URL_SCHEMES


def _split_css_declarations(style: str) -> list[str]:
    """Split an inline style value on top-level ``;`` only.

    A quote- and paren-aware single pass, so a ``;`` inside a quoted value
    (``content: "a; b"``) or inside ``url(...)`` (a ``data:`` URI) is not a
    declaration boundary. Backslash escapes inside quotes are honored and only
    the quote character that opened a string closes it.
    """
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    depth = 0
    i = 0
    n = len(style)
    while i < n:
        ch = style[i]
        if quote is not None:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(style[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch == "'" or ch == '"':
            quote = ch
            buf.append(ch)
        elif ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(depth - 1, 0)
            buf.append(ch)
        elif ch == ";" and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def _filter_style(style: str) -> tuple[str, list[str]]:
    """Keep only declarations whose property is in :data:`ALLOWED_STYLE_PROPS`.

    Returns ``(new_style, dropped_props)``. Kept declarations are copied
    verbatim (property spacing, ``!important`` and quoting untouched) and the
    original ``;`` separators are reproduced, so an all-allowed style comes
    back unchanged apart from outer whitespace. CSS custom properties
    (``--name``) are kept: they are inert unless referenced, and dropping a
    definition while keeping a ``var(--name)`` consumer would break the kept
    declaration.
    """
    kept: list[str] = []
    dropped: list[str] = []
    parts = _split_css_declarations(style)
    for decl in parts:
        if not decl.strip():
            continue
        prop, sep, _ = decl.partition(":")
        prop = prop.strip().lower()
        if not sep or (not prop.startswith("--") and prop not in ALLOWED_STYLE_PROPS):
            dropped.append(prop or decl.strip())
            continue
        kept.append(decl)
    new_style = ";".join(kept).strip()
    if new_style and not parts[-1].strip():
        new_style += ";"  # preserve a trailing separator (unchanged bytes)
    return new_style, dropped


def _filter_attrs(
    tag: Tag,
    allowed_attrs: Mapping[str, frozenset[str]] = ALLOWED_ATTRS,
) -> tuple[dict[str, str], list[str]]:
    """Return the attributes on ``tag`` that survive the whitelist, plus reports.

    Three filters apply, in this order: the attribute-name whitelist
    (:func:`_attr_allowed`, which already strips every ``on*``), a value-level
    script-scheme guard for :data:`URL_ATTRS` (:func:`_has_script_scheme`), and
    the inline-style property subset (:func:`_filter_style`). A ``style``
    attribute whose declarations are all outside the subset is removed
    entirely rather than emitted as ``style=""``.

    Font normalization happens later in :mod:`gzhseam.fonts` as a separate
    pipeline stage so the two concerns stay independently testable.
    """
    kept: dict[str, str] = {}
    violations: list[str] = []
    dropped: list[str] = []
    for name, value in tag.attrs.items():
        if not _attr_allowed(tag.name, name, allowed_attrs):
            dropped.append(name)
            continue
        if name in URL_ATTRS and isinstance(value, str) and _has_script_scheme(value):
            dropped.append(name)
            continue
        if name == "style" and isinstance(value, str):
            new_style, dropped_props = _filter_style(value)
            if dropped_props:
                violations.append(
                    f"<{tag.name}>: stripped style props {sorted(set(dropped_props))}"
                )
            if not new_style:
                continue  # every declaration was outside the subset
            kept[name] = new_style
            continue
        kept[name] = value
    if dropped:
        violations.append(f"<{tag.name}>: stripped attrs {sorted(dropped)}")
    return kept, violations


#: Tags BeautifulSoup's lxml parser synthesizes around any fragment
#: (``<html><body>...</body></html>``). They are *parser scaffolding*, not
#: input violations — we unwrap them silently so the violation list reports
#: only real agent-HTML drift, and the second pass is violation-free
#: (idempotency contract).
PARSER_SCAFFOLD_TAGS: frozenset[str] = frozenset({"html", "body", "head"})


def _drop_disallowed_tags(
    soup: BeautifulSoup,
    allowed_tags: frozenset[str] = ALLOWED_TAGS,
) -> list[str]:
    """Walk the tree and remove/unwrap tags per ``allowed_tags`` (default :data:`ALLOWED_TAGS`) / :data:`DROP_TAGS`.

    Returns the list of violation descriptions (for :class:`GzhArtifact`).
    Dropped-content tags (``script``/``canvas``/``iframe``/...) are removed
    with their contents; other non-allowed tags (e.g. agent's ``<div
    data-agent="...">`` scaffold wrappers) are *unwrapped* — contents lifted
    into the parent so the visible body survives. ``<html>/<body>/<head>``
    are parser scaffolding and are skipped silently (not reported as
    violations, not unwrapped) so the second pass is violation-free; the
    serializer (:func:`filter_html`) emits only the body's inner HTML so
    these wrappers never reach the output.
    """
    violations: list[str] = []
    # iterate over a static list — we mutate the tree as we go.
    for tag in list(soup.find_all(True)):
        # bs4 ``decompose()`` (called on a DROP_TAG parent below) recursively
        # destroys descendants: it blanks ``.name`` and orphans them from the
        # tree. The snapshot above still holds those destroyed tags, so a later
        # iteration would otherwise call ``.unwrap()`` on a tree-detached tag
        # and raise ``ValueError`` — crashing the entire wash with NO output on
        # ordinary coding-agent HTML like ``<noscript><p>…</p></noscript>``,
        # ``<video><source>…</video>``, ``<template>…</template>``,
        # ``<form>…</form>``. Skip any tag already destroyed/detached by an
        # earlier ``decompose()`` in this same pass.
        if getattr(tag, "decomposed", False) or tag.parent is None:
            continue
        name = tag.name
        if name in PARSER_SCAFFOLD_TAGS:
            # parser scaffolding — leave in tree, serializer drops it.
            continue
        # v0.9.0 ``fix-allowed-tags-override-cannot-relax-drop-tags``: the
        # whitelist decides survival; DROP_TAGS only decides *how* a
        # disallowed tag is removed. Checking DROP_TAGS first made every
        # ``allowed_tags`` override that re-admitted one of its members a
        # no-op (the tag was still dropped as "platform-incompatible").
        if name not in allowed_tags:
            if name in DROP_TAGS:
                violations.append(f"dropped <{name}> (platform-incompatible)")
                tag.decompose()
            else:
                violations.append(f"unwrapped <{name}> (not in whitelist)")
                tag.unwrap()
            continue
    return violations


def _drop_disallowed_attrs(
    soup: BeautifulSoup,
    allowed_tags: frozenset[str] = ALLOWED_TAGS,
    allowed_attrs: Mapping[str, frozenset[str]] = ALLOWED_ATTRS,
) -> list[str]:
    """Strip non-allowlisted attributes (including all ``on*``) in place."""
    violations: list[str] = []
    for tag in soup.find_all(True):
        if tag.name not in allowed_tags:
            continue  # already unwrapped/dropped
        kept, v = _filter_attrs(tag, allowed_attrs)
        violations.extend(v)
        tag.attrs = kept
    return violations


def _strip_comments(soup: BeautifulSoup) -> list[str]:
    """Drop HTML comments (the editor ignores them and they bloat paste)."""
    n = 0
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
        n += 1
    return [f"removed {n} HTML comment(s)"] if n else []


def _serialize_fragment(soup: BeautifulSoup) -> str:
    """Emit only the article body — strip the ``<!DOCTYPE>``/``<html>``/
    ``<body>``/``<head>`` scaffolding the lxml parser synthesizes around any
    fragment. Output is a pure fragment, the shape the 公众号 editor expects
    on paste.

    If the document has a ``<body>`` tag (the normal case — lxml synthesizes
    one around any fragment with body-level elements), serialize its inner
    HTML. When lxml created no ``<body>`` — which happens when the input
    contained only head-level elements (``script``/``style``/``meta``/
    ``title``/``link``, all :data:`DROP_TAGS`, decomposed earlier by
    :func:`_drop_disallowed_tags`) — there is no article content to emit,
    so return an empty fragment rather than leaking the
    ``<html><head></head></html>`` document wrapper the wash is
    contractually supposed to strip.
    """
    if soup.body is None:
        return ""
    return soup.body.decode_contents().strip()


def filter_html(
    html: str,
    *,
    allowed_tags: frozenset[str] = ALLOWED_TAGS,
    allowed_attrs: Mapping[str, frozenset[str]] = ALLOWED_ATTRS,
) -> tuple[str, list[str]]:
    """Run the whitelist stage: tag drop/unwrap + attribute strip + comment strip.

    ``allowed_tags`` / ``allowed_attrs`` default to the module-level
    :data:`ALLOWED_TAGS` / :data:`ALLOWED_ATTRS`, so a bare
    ``filter_html(html)`` call is unchanged. Pass them to apply a per-call
    policy (e.g. a stricter enterprise no-``<a>`` allowlist, or a relaxed one
    once the platform rules loosen) — the overrides *replace* the defaults,
    they are not merged with them. ``allowed_tags`` is authoritative: a member
    of :data:`DROP_TAGS` that it re-admits survives (v0.9.0).

    ``style`` attribute values are filtered against
    :data:`ALLOWED_STYLE_PROPS` (v0.9.0) and ``href``/``src`` values against
    :data:`SCRIPT_URL_SCHEMES`; both are reported like any other strip.

    Returns ``(washed_html, violations)``. Idempotent: running twice produces
    the same output and zero new violations on the second pass.

    The returned HTML is a fragment (no ``<html>/<head>/<body>`` wrapper, no
    ``<!DOCTYPE>``) — that is the shape the 公众号 editor expects on paste.
    """
    if not html or not html.strip():
        return "", ["empty input"]
    soup = BeautifulSoup(html, "lxml")
    violations: list[str] = []
    violations += _drop_disallowed_tags(soup, allowed_tags)
    violations += _strip_comments(soup)
    violations += _drop_disallowed_attrs(soup, allowed_tags, allowed_attrs)
    out = _serialize_fragment(soup)
    return out, violations


__all__ = [
    "ALLOWED_TAGS",
    "DROP_TAGS",
    "ALLOWED_ATTRS",
    "ALLOWED_STYLE_PROPS",
    "filter_html",
]
