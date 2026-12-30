# Build & SEO Reference

Complete reference for `build.py`, `SEO/seo.py`, `template.xml`, and all configuration variables in this repository.

## Commands

Run from this directory (or pass the path from a parent directory—all paths resolve relative to `build.py` and `SEO/seo.py`):

```bash
python3 build.py            # Validate and build output/theme.xml + output/<page>.html
python3 SEO/seo.py --check  # Validate config.json files and pages/*/seo.json only
python3 SEO/seo.py          # Print generated <!-- {{SEO_TAGS}} --> block to stdout
```

| Command | Exit `0` | Exit `1` |
| :--- | :--- | :--- |
| `python3 build.py` | Build succeeded (warnings still exit `0`) | `BuildError` or `SeoError` (nothing written to `output/`) |
| `python3 SEO/seo.py --check` | Prints `SEO validation passed.` | Prints `SEO error: ...` to stderr |
| `python3 SEO/seo.py` | Prints XML block to stdout (warnings to stderr) | Prints `SEO error: ...` to stderr |

Colorized output is enabled automatically when stdout/stderr is a TTY, `NO_COLOR` is unset, and `TERM` is not `dumb`.

---

## Directory Layout & Build Order

```text
.
├── build.py          # Bundler, token hydrator, XML/icon validator
├── build.md          # This reference
├── template.xml      # Base Blogger XML shell (never modified by builds)
├── global/
│   ├── config.json   # Site tokens (merged with SEO/config.json)
│   ├── global.css    # Injected at /* {{GLOBAL_CSS}} */
│   ├── global.js     # First module inside IIFE at /* {{APP_JS}} */
│   └── icons.svg     # <symbol id="..."> sprite -> <!-- {{SVG_SPRITE}} -->
├── SEO/
│   ├── config.json   # Global SEO defaults & title/description templates
│   └── seo.py        # Generates <!-- {{SEO_TAGS}} --> branches
├── pages/
│   ├── home/         # Required: home.html, home.css; optional: seo.json
│   └── <page>/       # Optional: <page>.html, <page>.css, <page>.js, seo.json
└── output/
    ├── theme.xml     # Final validated Blogger theme
    └── <page>.html   # Hydrated standalone page HTML
```

### Injection & Validation Order (`prepare_build()`)

1. Read `template.xml` and `global/icons.svg`; extract all `<symbol id="...">` IDs.
2. Discover standalone page folders under `pages/` (sorted by folder name, ignoring `home`, `.*`, `__*`, and non-directories).
3. Load and merge `global/config.json` + `SEO/config.json`, then resolve `{{KEY}}` references between config values.
4. Inject `global/global.css` at `/* {{GLOBAL_CSS}} */` and `pages/home/home.css` at `/* {{HOME_CSS}} */` (CDATA-checked).
5. Build `<style>` blocks for each standalone page with a non-empty `<page>.css` (CDATA-checked) and inject at `<!-- {{CUSTOM_PAGES_CSS}} -->`.
6. Bundle `global/global.js` + each non-empty `<page>.js` into one `(function () { 'use strict'; ... })();` IIFE (CDATA-checked and icon-checked) and inject at `/* {{APP_JS}} */`.
7. Inject `global/icons.svg` at `<!-- {{SVG_SPRITE}} -->`.
8. Read `pages/home/home.html` (icon-checked, token-hydrated) and inject at `<!-- {{HOME_HTML}} -->`.
9. Generate SEO tags with `build_seo_tags()` and inject at `<!-- {{SEO_TAGS}} -->`.
10. Run `hydrate_config_tokens()` over the full rendered `template.xml`.
11. Validate no `{{...}}` remains and parse `output/theme.xml` with `xml.etree.ElementTree.fromstring()`.
12. For each standalone page with a non-empty `<page>.html`, run icon check, token hydration, and optional `REQUIRED_ROOT_IDS` check.
13. Classify each artifact (`[NEW]`, `[UPDATED]`, `[UNCHANGED]`) against existing files on disk, then write UTF-8 with LF (`\n`) line endings and a single trailing newline.

---

## `template.xml` Markers

Every marker below must appear **exactly once** in `template.xml` (missing or duplicate fails the build).

| Marker | Replaced With | Empty Behavior |
| :--- | :--- | :--- |
| `<!-- {{SEO_TAGS}} -->` | Conditional `<b:if>` SEO block from `SEO/seo.py` | Always non-empty |
| `/* {{APP_JS}} */` | IIFE containing `global/global.js` + standalone `<page>.js` files | Always wraps `global/global.js` |
| `/* {{GLOBAL_CSS}} */` | Contents of `global/global.css` | Line removed |
| `<!-- {{CUSTOM_PAGES_CSS}} -->` | `<style type='text/css'>` blocks for each non-empty `<page>.css` | Line removed (no blank gap) |
| `/* {{HOME_CSS}} */` | Contents of `pages/home/home.css` | Line removed |
| `<!-- {{SVG_SPRITE}} -->` | Contents of `global/icons.svg` | Fails earlier if no `<symbol>` |
| `<!-- {{HOME_HTML}} -->` | Hydrated contents of `pages/home/home.html` | Line removed |

When a marker sits alone on a line, `inject_marker()` prefixes every non-empty injected line with that marker line's indentation. Inline markers are replaced directly without re-indenting.

> **Note:** Because indentation is added to every line of `pages/home/home.html`, avoid raw multi-line `<pre>` blocks in `home.html` (leading XML spaces become visible inside `<pre>`).

---

## Config Merging & Token Rules

`global/config.json` and `SEO/config.json` are merged into one flat dictionary.

- Both files must be valid UTF-8 JSON objects containing **string keys and string values only** (no booleans, numbers, arrays, nulls, or nested objects).
- Duplicate keys across or within the two files fail the build.
- Cross-key references (`{{OTHER_KEY}}`) inside config values are resolved recursively. Circular references and missing keys fail the build.
- `{{DYNAMIC_NAME}}` is reserved and left unresolved during config merging so `SEO/seo.py` can handle it per route.
- Referencing `{{TAGLINE}}` when `TAGLINE` is empty or whitespace-only fails the build.

### HTML Token Syntax (`hydrate_config_tokens`)

Matches `{{KEY}}` and `{{href:KEY}}` where `KEY` uses `[A-Za-z0-9_]+`.

| Syntax | Output |
| :--- | :--- |
| `{{KEY}}` | HTML-escaped value (`html.escape(val, quote=True)`) |
| `{{href:EMAIL*}}` | `mailto:<val>` (HTML-escaped) |
| `{{href:PHONE*}}` | Strips non-digits; `tel:+<digits>` if original starts with `+`, `tel:<digits>` otherwise, or `#` if no digits |
| `{{href:WHATSAPP*}}` | Strips non-digits; `https://wa.me/<digits>`, or falls back to `CONTACT_PATH` (default `/p/contact.html`) if no digits |
| `{{href:KEY}}` (other) | Raw stripped value (HTML-escaped) |

- Missing or empty/whitespace-only keys fail the build, except `OPTIONAL_CONFIG_KEYS`: `OG_IMAGE_URL`, `OG_IMAGE_ALT`, and `HOMEPAGE_LOGO_URL`. Those may be omitted or `""` (both resolve to `""`).
- `HOMEPAGE_LOGO_URL` validation: if non-empty, `is_valid_http_url()` requires no whitespace, an `http` or `https` scheme, a host containing `.` or equal to `localhost`. Invalid values silently reset to `""` rather than failing the build.
- Leftover `{{...}}` sequences anywhere (including malformed placeholders like `{{foo-bar}}` or `{{bad:KEY}}`) fail the build.
- Because `hydrate_config_tokens()` runs on the full rendered `template.xml` at step 10, literal `{{...}}` text inside CSS, JS, SVG, or HTML must be escaped as `&#123;&#123;...&#125;&#125;` in HTML if you want it displayed instead of hydrated.

---

## `global/config.json` Variables

Only `WEBSITE_NAME`, `COMPANY_NAME`, and `CONTACT_PATH` are referenced by the bundled `template.xml` and `SEO/seo.py`. Any other flat string key becomes available as `{{KEY}}` and `{{href:KEY}}`.

| Variable | Status | Purpose in This Repo |
| :--- | :--- | :--- |
| `WEBSITE_NAME` | Required by `SEO/seo.py` | Site name used in SEO `og:site_name`, `404`/archive/search titles, `HOMEPAGE_TITLE`, `DEFAULT_TITLE`, and drawer copyright |
| `COMPANY_NAME` | Used in `template.xml` | Footer copyright name |
| `CONTACT_PATH` | Used in `template.xml` & `WHATSAPP*` fallback | Path to contact page (e.g. `/p/contact.html`) |
| `HOMEPAGE_LOGO_URL` | Optional (HTTP/HTTPS validated) | Optional header logo URL; empty or invalid falls back to Blogger header image or `<data:title/>` |
| `EMAIL_SUPPORT` | Custom example key | Email address shown on contact page (`mailto:` via `{{href:EMAIL_SUPPORT}}`) |
| `PHONE_CONTACT` | Custom example key | Phone number shown on contact page (`tel:` via `{{href:PHONE_CONTACT}}`) |
| `WHATSAPP_NUMBER` | Custom example key | Optional WhatsApp number (`https://wa.me/...` via `{{href:WHATSAPP_NUMBER}}`) |
| `BUSINESS_ADDRESS` | Custom example key | Mailing address shown on contact page |
| `WORKING_HOURS` | Custom example key | Support hours shown on contact page |

### Template

```json
{
  "CONTACT_PATH": "/p/contact.html",
  "HOMEPAGE_LOGO_URL": "",
  "COMPANY_NAME": "Site Name",
  "WEBSITE_NAME": "Site Name",
  "EMAIL_SUPPORT": "hello@example.com",
  "PHONE_CONTACT": "+1 555 010 0200",
  "WHATSAPP_NUMBER": "+15550100200",
  "BUSINESS_ADDRESS": "123 Example Street, City, Country",
  "WORKING_HOURS": "Mon–Fri: 9:00 AM – 5:00 PM UTC"
}
```

---

## `SEO/config.json` Variables

| Variable | Required | Fallback (if key omitted) | Notes |
| :--- | :--- | :--- | :--- |
| `SEP` | No | `"\|"` | Title separator used in templates and `404`/archive/search titles |
| `TAGLINE` | Only if referenced | `""` | Fails if referenced via `{{TAGLINE}}` while empty |
| `HOMEPAGE_TITLE` | Yes (non-empty) | — | Default `<title>` / `og:title` / `twitter:title` / JSON-LD `name` on `/` |
| `DEFAULT_TITLE` | Yes (non-empty) | — | Default title on non-home pages and fallback `<b:else/>` |
| `DEFAULT_DESCRIPTION` | Yes (non-empty) | — | Default meta description across routes |
| `DEFAULT_ROBOTS` | No | `"index, follow"` | `meta[name='robots']` default |
| `OG_TYPE` | No | `"website"` | `og:type` default |
| `OG_LOCALE` | No | `"en_US"` | `og:locale` default |
| `OG_IMAGE_URL` | No (optional) | `""` | `og:image` and `twitter:image`; omitted when empty |
| `OG_IMAGE_ALT` | No (optional) | `""` | `og:image:alt` and `twitter:image:alt`; omitted when empty |
| `OG_IMAGE_WIDTH` | No | `"1200"` | Set to `""` to omit `og:image:width` (omitting the key uses `"1200"`) |
| `OG_IMAGE_HEIGHT` | No | `"630"` | Set to `""` to omit `og:image:height` (omitting the key uses `"630"`) |
| `TWITTER_CARD` | No | `"summary_large_image"` | `twitter:card` default |

> **Important:** `og:image:width` and `og:image:height` render independently of `OG_IMAGE_URL`. When `OG_IMAGE_URL` is `""`, also set `OG_IMAGE_WIDTH` and `OG_IMAGE_HEIGHT` to `""` (or disable them per page with `0`) so no orphaned dimension tags are emitted.

### Template

```json
{
  "SEP": "|",
  "TAGLINE": "Short Site Tagline",
  "HOMEPAGE_TITLE": "{{WEBSITE_NAME}} {{SEP}} {{TAGLINE}}",
  "DEFAULT_TITLE": "{{DYNAMIC_NAME}} {{SEP}} {{WEBSITE_NAME}}",
  "DEFAULT_DESCRIPTION": "Default meta description.",
  "DEFAULT_ROBOTS": "index, follow, max-image-preview:large",
  "OG_TYPE": "website",
  "OG_LOCALE": "en_US",
  "OG_IMAGE_URL": "",
  "OG_IMAGE_ALT": "",
  "OG_IMAGE_WIDTH": "",
  "OG_IMAGE_HEIGHT": "",
  "TWITTER_CARD": "summary_large_image"
}
```

---

## `pages/<page>/seo.json` Variables

Every key must be a **string** or integer **`0`** (booleans and other integers are rejected). Unknown keys fail validation.

### Override Rules

- Omit a field or set it to `""` (or whitespace) → inherits the global/computed default (if that default is also empty, the tag is omitted).
- Set a field to `0` or `"0"` → disables/omits that tag even if a global default exists.
- For `canonical_url` and `og_url`, values starting with `data:` render as `expr:href` / `expr:content`; all other values render as static `href` / `content`.
- `{{DYNAMIC_NAME}}` resolves to:
  - `WEBSITE_NAME` on homepage (`path == "/"`)
  - `<data:blog.pageName/>` in `<title>` on non-home routes
  - `expr:content` concatenation with `data:blog.pageName` in `<meta>` tags
  - `<data:blog.pageName.jsonEscaped/>` in JSON-LD

### All Supported Keys

| Key | Required | Default (home / non-home) | Output Tag(s) |
| :--- | :--- | :--- | :--- |
| `path` | Yes | — | Must start with `/` and match `/(?:[A-Za-z0-9._~!$&'()*+,;=:@/-]\|%[0-9A-Fa-f]{2})*`. Must be unique across all `seo.json` files. `"/"` selects the homepage branch. |
| `title` | No | `HOMEPAGE_TITLE` / `DEFAULT_TITLE` | `<title>`, `og:title`, `twitter:title`, JSON-LD `name` |
| `description` | No | `DEFAULT_DESCRIPTION` | `meta[name='description']`, `og:description`, `twitter:description`, JSON-LD `description` |
| `robots` | No | `DEFAULT_ROBOTS` | `meta[name='robots']` |
| `canonical_url` | No | `"data:view.url.canonical"` | `<link rel='canonical'>` |
| `og_type` | No | `OG_TYPE` | `og:type` |
| `og_locale` | No | `OG_LOCALE` | `og:locale` |
| `og_site_name` | No | `WEBSITE_NAME` | `og:site_name` |
| `og_url` | No | `"data:view.url.canonical"` | `og:url` |
| `image_url` | No | `OG_IMAGE_URL` | `og:image`, `twitter:image` |
| `og_image_width` | No | `OG_IMAGE_WIDTH` (`"1200"` if unset) | `og:image:width` |
| `og_image_height` | No | `OG_IMAGE_HEIGHT` (`"630"` if unset) | `og:image:height` |
| `image_alt` | No | `OG_IMAGE_ALT` | `og:image:alt`, `twitter:image:alt` |
| `twitter_card` | No | `TWITTER_CARD` | `twitter:card` |
| `schema_enabled` | No | `"1"` | Controls JSON-LD `<script type='application/ld+json'>` (`0`/`"0"` omits block) |
| `schema_context` | No | `"https://schema.org"` | JSON-LD `@context` |
| `schema_type` | No | `"WebSite"` / `"WebPage"` | JSON-LD `@type` |
| `schema_url` | No | `"<data:blog.homepageUrl.canonical.jsonEscaped/>"` / `"<data:view.url.canonical.jsonEscaped/>"` | JSON-LD `url` |

### Generated Conditional Branches

`build_seo_tags()` emits branches in this fixed order:

1. `<b:if cond='data:view.isHomepage'>` — `path == "/"` declaration, or homepage defaults.
2. `<b:elseif cond='data:view.isPage and data:view.url.canonical == path(data:blog.homepageUrl.canonical, &quot;<path>&quot;)'/>` — one branch per non-home `seo.json`, sorted by folder name.
3. `<b:elseif cond='data:view.isError'/>` — `noindex, follow`, title `404 <SEP> <WEBSITE_NAME>` (or `404` if `WEBSITE_NAME` is empty).
4. `<b:elseif cond='data:view.isArchive'/>` — `noindex, follow`, title `<data:view.archive.rangeMessage/> <SEP> <WEBSITE_NAME>`.
5. `<b:elseif cond='data:view.isSearch'/>` — `noindex, follow`, title `<data:view.search.query.escaped/> <SEP> <WEBSITE_NAME>`.
6. `<b:else/>` — global defaults with JSON-LD disabled (`schema_*` fields cleared).

### JSON-LD Escaping

- `</` is replaced with `<\/`.
- `<data:.../>` tags (matching `<data:[A-Za-z0-9_.-]+/>`) and `{{DYNAMIC_NAME}}` are preserved unescaped while surrounding JSON text is HTML-escaped.
- If `schema_enabled` is disabled or all five schema fields (`@context`, `@type`, `name`, `url`, `description`) resolve to `None`, no `<script>` tag is emitted.

### Template

```json
{
  "path": "/p/example.html",
  "title": "{{DYNAMIC_NAME}} {{SEP}} {{WEBSITE_NAME}}",
  "description": "",
  "robots": "index, follow, max-image-preview:large",
  "canonical_url": "data:view.url.canonical",
  "og_type": "website",
  "og_locale": "en_US",
  "og_site_name": "{{WEBSITE_NAME}}",
  "og_url": "data:view.url.canonical",
  "image_url": "",
  "og_image_width": "",
  "og_image_height": "",
  "image_alt": "",
  "twitter_card": "summary_large_image",
  "schema_enabled": "1",
  "schema_context": "https://schema.org",
  "schema_type": "WebPage",
  "schema_url": "<data:view.url.canonical.jsonEscaped/>"
}
```

---

## Validation Rules & Edge Cases

- **CDATA safety:** `]]>` is rejected in `global/global.css`, `pages/home/home.css`, `pages/<page>/<page>.css`, `global/global.js`, and `pages/<page>/<page>.js`.
- **SVG sprite checks:** `global/icons.svg` must be valid XML with at least one `<symbol id="...">`. `<use href="#id"/>` references are validated in `global/global.js`, `<page>.js`, `pages/home/home.html`, and `<page>.html` (IDs matching `[a-zA-Z0-9_-]+`). Note: `template.xml` itself is not scanned by `validate_icon_refs()`.
- **Homepage JS:** `pages/home/` is excluded from standalone page discovery, so `pages/home/home.js` is never bundled. Put homepage scripts in `global/global.js`.
- **Missing `seo.json`:** Produces a warning and skips only the route-specific `<b:elseif>` branch; the build still succeeds.
- **Required root IDs:** `REQUIRED_ROOT_IDS` in `build.py` is `{}` by default. If you add `"contact": "ct-app"`, the build verifies `id="ct-app"` or `id='ct-app'` exists in `pages/contact/contact.html`.
- **Stale files in `output/`:** `build.py` overwrites regenerated artifacts and creates missing ones, but does not delete old files when a page directory is removed. Delete `output/` manually if you remove pages.
- **Blogger XHTML rules:** Valueless boolean attributes (e.g. `hidden`) fail `ET.fromstring()` in `theme.xml`; write `hidden="hidden"`. Avoid literal `<tag>` examples inside `b:includable` HTML text (even as `&lt;tag&gt;`), as Blogger's parser can strip them on save/render.
- **Standalone vs full build `WEBSITE_NAME` check:** `SEO/seo.py` explicitly requires non-empty `WEBSITE_NAME` when run directly; `build.py` fails on missing/empty `WEBSITE_NAME` only if referenced in config or template/HTML.
