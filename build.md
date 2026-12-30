# Build & SEO Reference (`blogger-build`)

Builds `output/theme.xml` and `output/<page>.html` from `template.xml`, `global/`, `SEO/`, and `pages/` (never modifies `template.xml`).

## Commands

```bash
python3 blogger-build/build.py          # Build theme.xml + standalone output/<page>.html
python3 blogger-build/SEO/seo.py --check # Validate SEO configs only
python3 blogger-build/SEO/seo.py         # Print generated <!-- {{SEO_TAGS}} --> block
```

## Structure & Flow

```text
blogger-build/
├── build.py                # Bundles assets, hydrates {{TOKENS}}, validates XML & icons
├── template.xml            # Base Blogger XML with placeholder markers
├── global/
│   ├── config.json         # Global string tokens (merged with SEO/config.json)
│   ├── global.css          # -> /* {{GLOBAL_CSS}} */
│   ├── global.js           # -> /* {{APP_JS}} */ (IIFE)
│   └── icons.svg           # <symbol id="..."> sprite -> <!-- {{SVG_SPRITE}} -->
├── SEO/
│   ├── config.json         # Global SEO defaults & templates
│   └── seo.py              # Generates <!-- {{SEO_TAGS}} --> <b:if> branches
├── pages/
│   ├── home/               # Required: home.html -> <!-- {{HOME_HTML}} -->, home.css -> /* {{HOME_CSS}} */, optional seo.json
│   └── <page>/             # Optional: <page>.html -> output/<page>.html, <page>.css -> <!-- {{CUSTOM_PAGES_CSS}} -->,
│                           # <page>.js -> /* {{APP_JS}} */, seo.json -> <b:elseif> SEO branch
└── output/
    ├── theme.xml           # Final validated XML
    └── <page>.html         # Hydrated standalone page HTML
```

**Notes:**
- `pages/` ignores `home`, `.*`, and `__*`.
- `template.xml` markers: `<!-- {{SEO_TAGS}} -->`, `/* {{APP_JS}} */`, `/* {{GLOBAL_CSS}} */`, `<!-- {{CUSTOM_PAGES_CSS}} -->`, `/* {{HOME_CSS}} */`, `<!-- {{SVG_SPRITE}} -->`, `<!-- {{HOME_HTML}} -->`.
- `{{KEY}}` hydrates HTML-escaped values (missing/empty fails build, except `OG_IMAGE_URL`, `OG_IMAGE_ALT`, `HOMEPAGE_LOGO_URL`).
- `{{href:KEY}}` formats `EMAIL*` (`mailto:`), `PHONE*` (`tel:`), `WHATSAPP*` (`https://wa.me/` or `CONTACT_PATH` fallback), else raw value.
- `{{DYNAMIC_NAME}}` resolves to `WEBSITE_NAME` on home (`/`), or Blogger `<data:blog.pageName/>` on other routes.
- No `]]>` in CSS/JS/HTML; all `<use href="#id"/>` must exist in `global/icons.svg`; no duplicate keys across both `config.json` files.

---

## Copy-Paste Config Templates (All Supported Keys)

### 1. `global/config.json`
Flat `"KEY": "string"` pairs. Required by `seo.py`/`template.xml`: `WEBSITE_NAME`, `COMPANY_NAME`, `CONTACT_PATH`. Any extra string keys become `{{KEY}}` / `{{href:KEY}}` tokens.

```json
{
  "WEBSITE_NAME": "Site Name",
  "COMPANY_NAME": "Company Name",
  "CONTACT_PATH": "/p/contact.html",
  "HOMEPAGE_LOGO_URL": "",

  "EMAIL_SUPPORT": "support@example.com",
  "PHONE_CONTACT": "+1 555 010 0200",
  "WHATSAPP_NUMBER": "+15550100200",
  "BUSINESS_ADDRESS": "123 Street, City, Country",
  "WORKING_HOURS": "Mon-Sat: 9:00 AM - 6:00 PM"
}
```

### 2. `SEO/config.json`
Required (non-empty): `HOMEPAGE_TITLE`, `DEFAULT_TITLE`, `DEFAULT_DESCRIPTION`. (`TAGLINE` is required only if referenced via `{{TAGLINE}}`.)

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
  "OG_IMAGE_ALT": "{{WEBSITE_NAME}}: {{TAGLINE}}",
  "OG_IMAGE_WIDTH": "1200",
  "OG_IMAGE_HEIGHT": "630",
  "TWITTER_CARD": "summary_large_image"
}
```

### 3. `pages/<page>/seo.json`
Only `path` is required (`"/"` for `pages/home/seo.json`, `"/p/<slug>.html"` for standalone pages). For all other fields:
- Omit or `""` -> inherits global default
- `0` or `"0"` -> disables/omits that tag
- `canonical_url` / `og_url` starting with `data:` render `expr:href` / `expr:content`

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
  "og_image_width": "1200",
  "og_image_height": "630",
  "image_alt": "",
  "twitter_card": "summary_large_image",
  "schema_enabled": "1",
  "schema_context": "https://schema.org",
  "schema_type": "WebPage",
  "schema_url": "<data:view.url.canonical.jsonEscaped/>"
}
```
