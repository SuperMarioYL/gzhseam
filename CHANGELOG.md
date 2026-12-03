# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.9.0] — 2026-12-04

### Fixed

- **Enforce the inline-style property whitelist** (`gzhseam/whitelist.py`).
  `ALLOWED_STYLE_PROPS` was declared, exported and named in two
  `fonts.normalize_style` docstrings as "enforced by `gzhseam.whitelist`", but
  nothing read it: `_filter_attrs` copied every `style` value verbatim. A deck
  with `style="position:fixed;top:0;left:0"` washed with **zero violations**
  and exited 0 while shipping CSS the editor strips on paste — the silent
  layout collapse the tool exists to pre-empt. Declarations are now split on
  top-level `;` only (quote- and paren-aware, so `url("data:…;…")` and quoted
  strings are never cut), kept verbatim when their property is in the subset,
  stripped and reported as `<tag>: stripped style props [...]` otherwise, and a
  `style` attribute with no surviving declaration is removed entirely.
  `content` was added to the subset: an inline `content` declaration is inert
  on non-pseudo elements, so keeping it cannot change paste layout and dropping
  it would destroy author data. CSS custom properties (`--name`) are kept for
  the same reason a kept `var(--name)` consumer would break without its
  definition. `font:` is not in the subset, so a shorthand declaration is now
  stripped and reported instead of leaking a family the editor resets.
- **Stop the font stage from treating `!important` as a font name**
  (`gzhseam/fonts.py`). `_nearest_family` split the declaration value on `,`
  and kept only exact allowed tokens, so the flag rode on the last family:
  `font-family: Arial !important` was read as the unknown font
  `"Arial !important"`, the already-compliant `Arial` was replaced with the
  sans bucket fallback, and the rebuilt declaration dropped `!important`
  entirely — silently changing which rule wins against the editor's
  stylesheet. A trailing `!important` (any spacing/case) is now split off
  before the family list is remapped, re-appended verbatim, and an unchanged
  chain returns the original declaration byte-for-byte (which also stops the
  old rewriting of whitespace before `;`).
- **Honor an `allowed_tags` override that re-admits a `DROP_TAGS` member**
  (`gzhseam/whitelist.py`). The traversal checked `DROP_TAGS` before
  `allowed_tags`, so re-admitting e.g. `video` through the documented per-call
  override was silently ignored: the tag was still dropped with its contents
  and reported as "platform-incompatible". Membership now decides survival —
  `DROP_TAGS` only decides whether a disallowed tag is decomposed or unwrapped
  — so the override works while the default policy is unchanged.
- **Strip executable-scheme URLs from `href`/`src`** (`gzhseam/whitelist.py`).
  The attribute whitelist was name-only, so `<a href="javascript:alert(1)">`
  (including the entity-encoded, mixed-case and whitespace-padded forms, which
  the HTML parser and browsers normalize) washed with zero violations, while
  `on*` handlers — the same XSS smell — were stripped. `javascript:` and
  `vbscript:` values are now dropped and reported as a stripped attribute;
  `https:`, relative and `data:image` values are untouched.

### Maintenance

- Added regression tests for all four defects (nine tests that fail on the
  v0.8.0 tag), including the style-splitter's quote/paren handling, the
  default-policy drop and the "unknown tags are still unwrapped, not dropped"
  direction of the whitelist-override fix.

## [0.8.0] — 2026-10-31

### Fixed

- **Re-record the public demo record's product version** (`docs/demo-results.json`).
  The record's `version` field sat stale at `0.5.0` through the v0.6.0 and v0.7.0
  releases — while every other surface reported the shipped version — because no
  version guard covered it. The record is public (linked from both READMEs as the
  "Demo record" and consumed by the landing site as `meta.demo_source`), so the
  site presented a record claiming the product was two minors behind. Re-recorded
  against this release: `version` bumped, recorded input hashes refreshed after
  the lint cleanup reordered `examples/presentation_inspect.py`, and both recorded
  step outputs verified byte-identical to a fresh run at a fixed wide console.

### Maintenance

- **Extended the version-lockstep regression guard** (`tests/test_version.py`) to
  the surfaces it was blind to: `docs/demo-results.json` `version`,
  `web/site.json` `meta.content_version`, the `web/site.json` `footer.tag`
  version prefix, and the backticked `vX.Y.Z` token in both READMEs. The guard's
  docstring claimed `web/site.json` carried no `content_version` field — true
  when it was written (v0.6.0), false since the v0.7.0 site refresh added it;
  the demo-record drift shipped through two releases through exactly that blind
  spot. A release that bumps the guarded ring but forgets a public surface now
  fails CI instead of shipping the drift.
- **`ruff check .` is clean** under the repo's own configured rules
  (`[tool.ruff]` in `pyproject.toml`): 20 findings fixed on the v0.7.0 tag —
  duplicate `"monospace"` literal in `ALLOWED_FONTS` (`gzhseam/fonts.py`), unused
  imports, unsorted import blocks, and typing modernizations
  (`Optional` → `X | None`, quoted-annotation removal, `typing` →
  `collections.abc`). All behavior-preserving; the full suite is unchanged.

## [0.7.0] — 2026-09-21

### Fixed

- **Make the font-family remap quote-aware** (`gzhseam/fonts.py`). The v0.6.0
  declaration-boundary anchor `(?:^|;)` still matched at a `;` *inside* a quoted
  CSS value — e.g. the one in `content: 'step 1; font-family: bar'`. With a real
  font-family remap on the same element, the in-quote match made `[^;]+` eat the
  value's closing quote, leaving the content string unclosed and swallowing every
  subsequent declaration — the exact structural corruption v0.6.0 fixed for the
  in-quote case without a preceding `;`. `normalize_style` now precomputes a
  per-character in-quote mask (honoring backslash escapes and per-quote-character
  state) and leaves any match starting inside a quoted value verbatim; real
  out-of-quote boundaries remap exactly as before, idempotency and the v0.2.0
  data-URL fix are preserved.
- **Stop `_attr_allowed` from crashing on a per-call `allowed_attrs` override
  without a `"*"` key** (`gzhseam/whitelist.py`). Overrides *replace* the
  defaults (documented since v0.5.0), but the fallback was a direct
  `allowed_attrs["*"]` subscript — so a tag-scoped strict policy such as
  `{"img": {"src", "alt"}}` raised a bare `KeyError: '*'` on the first tag the
  mapping did not name, aborting the whole wash with a traceback. The fallback
  is now `allowed_attrs.get("*", frozenset())`: unlisted tags deny all
  attributes (the safe direction for a whitelist primitive) and the stripped
  attrs are reported in the violations list instead of crashing.

## [0.6.0] — 2026-09-04

### Fixed

- **Stop `_FONT_FAMILY_RE` from remapping `font-family` text inside quoted CSS
  values** (`gzhseam/fonts.py`). The font-family regex matched `font-family:`
  *anywhere* in the style string, including inside a quoted CSS `content` value
  such as `content: "font-family: bar"`. When such an in-quote font-family
  co-occurred with a real font-family remap on the same element, `[^;]+` ate the
  content value's closing quote and the replacement dropped it — leaving the
  content string unclosed and swallowing every subsequent declaration into it,
  so the whole inline style was structurally broken (not merely one font name
  rewritten). The regex is now anchored to a CSS declaration boundary
  (start-of-string or after a `;`), so only real `font-family` declarations are
  remapped; quoted content strings and every adjacent declaration survive
  verbatim. The v0.2.0 data-URL fix is not regressed, and font-stage idempotency
  is preserved.

### Maintenance

- Added a version-lockstep regression test (`tests/test_version.py`) asserting
  `VERSION == __version__ == pyproject.toml version == gzhseam --version`, so a
  future release that bumps one surface and forgets another fails CI instead of
  shipping a silent drift. (`web/site.json` carries no `content_version` field,
  so it is not part of the lockstep.)

## [0.5.0] — 2026-08-25

### Fixed

- `wash()` now honors `GzhCtx.whitelisted_tags` / `allowed_attrs` /
  `allowed_fonts` per-call config overrides instead of silently swallowing them.
  The overrides are threaded through `whitelist.filter_html` and
  `fonts.normalize_fonts` via backward-compatible optional params defaulting to
  the module-level constants.

## [0.4.0]

### Fixed

- `_serialize_fragment` no longer leaks the `<html><head></head></html>` wrapper
  when lxml creates no `<body>` (head-only decks now wash to an empty fragment).
- `gzhseam wash` on empty / whitespace-only input now fails cleanly (red `✗` +
  exit 2, no output file) instead of writing a 0-byte file with a green `✓`.

## [0.3.0]

### Fixed

- Create the output parent dir (or fail cleanly) before `write_text`, so
  `-o subdir/out.html` with a missing parent no longer tracebacks mid-run.
- Catch `UnicodeDecodeError` on the UTF-8 deck read and print a clean red
  error + exit 2 instead of a cryptic traceback on non-UTF-8 input.
- `gzhseam init` / `auth login` stubs now fail with a clean red `✗` + exit 2
  instead of a bare `NotImplementedError` traceback.

## [0.2.0]

### Fixed

- Guard `_drop_disallowed_tags` against decomposed/detached tags so
  `noscript`/`video`/`template`/`form` children no longer crash `gzhseam wash`
  with a `ValueError`.
- `normalize_style` now touches only `font-family` declarations and leaves the
  rest verbatim, so `;`-bearing values (data-URL backgrounds) survive a
  co-occurring font-family remap.

### Added

- `gzhseam feedback` subcommand (stdlib `webbrowser`, no new dep) +
  `.github/ISSUE_TEMPLATE/*.md` prefilled templates to convert cloners into
  issue filers.

## [0.1.0] — 2026-07-24

### Added

- Initial release: the GzhWash pipeline (m1, local-only) — tag-whitelist
  filter + font-constraint normalize → 公众号-editor-pasteable, in-place-editable
  HTML. CLI `gzhseam wash deck.html -o out.html`, bilingual README, demo cast.
