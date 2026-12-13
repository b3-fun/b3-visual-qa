"""Deterministic static HTML/DOM, accessibility, SEO, layout, contrast, and regression analyzer."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any

SEVERITY_ORDER = {"Blocker": 0, "Major": 1, "Minor": 2, "Pass": 3}
SEVERITY_PENALTY = {"Blocker": 22, "Major": 9, "Minor": 3, "Pass": 0}

RAW_ERROR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Next.js / React client-side exception",
        re.compile(r"application error:\s*a client-side exception has occurred", re.IGNORECASE),
    ),
    (
        "Unhandled runtime exception",
        re.compile(r"unhandled runtime error|uncaught (typeerror|referenceerror|syntaxerror)", re.IGNORECASE),
    ),
    (
        "Python traceback leaked to page",
        re.compile(r"traceback \(most recent call last\):", re.IGNORECASE),
    ),
    (
        "JavaScript runtime error",
        re.compile(r"\b(typeerror|referenceerror):\s+cannot read propert", re.IGNORECASE),
    ),
    (
        "Gateway or upstream 5xx error banner",
        re.compile(r"\b(502 bad gateway|503 service (temporarily )?unavailable|504 gateway time-?out)\b", re.IGNORECASE),
    ),
    (
        "Database error leaked to page",
        re.compile(r"sqlstate\[[0-9a-z]+\]|pg::syntaxerror|sqlite3\.operationalerror", re.IGNORECASE),
    ),
]

FIXED_WIDTH_RE = re.compile(r"(?:^|;)\s*(min-)?width\s*:\s*(\d+(?:\.\d+)?)\s*px\b", re.IGNORECASE)
MAX_WIDTH_RE = re.compile(r"(?:^|;)\s*max-width\s*:", re.IGNORECASE)
COLOR_PROP_RE = re.compile(r"(?:^|;)\s*color\s*:\s*([^;]+)", re.IGNORECASE)
BG_COLOR_PROP_RE = re.compile(r"(?:^|;)\s*background(?:-color)?\s*:\s*([^;]+)", re.IGNORECASE)
HEX_COLOR_RE = re.compile(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})\b")
RGB_COLOR_RE = re.compile(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", re.IGNORECASE)

NAMED_COLORS: dict[str, tuple[int, int, int]] = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "lightgray": (211, 211, 211),
    "lightgrey": (211, 211, 211),
    "silver": (192, 192, 192),
    "darkgray": (169, 169, 169),
    "yellow": (255, 255, 0),
    "red": (255, 0, 0),
    "blue": (0, 0, 255),
    "navy": (0, 0, 128),
}


def _parse_css_color(value: str) -> tuple[int, int, int] | None:
    cleaned = value.strip().lower()
    if cleaned in NAMED_COLORS:
        return NAMED_COLORS[cleaned]
    hex_match = HEX_COLOR_RE.search(cleaned)
    if hex_match:
        h = hex_match.group(1)
        if len(h) == 3:
            return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16))
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    rgb_match = RGB_COLOR_RE.search(cleaned)
    if rgb_match:
        r, g, b = (int(rgb_match.group(i)) for i in (1, 2, 3))
        if all(0 <= c <= 255 for c in (r, g, b)):
            return (r, g, b)
    return None


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def channel(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(fg: tuple[int, int, int], bg: tuple[int, int, int]) -> float:
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


class _DOMInspector(HTMLParser):
    """Lightweight single-pass HTML DOM collector using Python stdlib."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_lang: str | None = None
        self.title_parts: list[str] = []
        self._in_title = False
        self._skip_text_depth = 0
        self.visible_text_parts: list[str] = []

        self.viewport_content: str | None = None
        self.meta_description: str | None = None
        self.has_head = False
        self.has_html_tag = False
        self.has_meta_tags = False
        self.has_main_landmark = False

        self.ids: set[str] = set()
        self.anchor_names: set[str] = set()

        self.headings: list[dict[str, Any]] = []
        self._active_heading: dict[str, Any] | None = None

        self.images: list[dict[str, Any]] = []
        self.buttons: list[dict[str, Any]] = []
        self._button_stack: list[dict[str, Any]] = []

        self.links: list[dict[str, Any]] = []
        self._link_stack: list[dict[str, Any]] = []

        self.labels_for: set[str] = set()
        self._label_depth = 0
        self.form_controls: list[dict[str, Any]] = []

        self.overflow_suspects: list[str] = []
        self.contrast_suspects: list[str] = []

    def handle_starttag(self, tag: str, attrs_list: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attrs: dict[str, str] = {}
        raw_attr_keys: set[str] = set()
        for k, v in attrs_list:
            kl = k.lower()
            raw_attr_keys.add(kl)
            attrs[kl] = "" if v is None else v

        if attrs.get("id"):
            self.ids.add(attrs["id"].strip())
        if tag == "a" and attrs.get("name"):
            self.anchor_names.add(attrs["name"].strip())

        if tag == "html":
            self.has_html_tag = True
            if "lang" in attrs:
                self.html_lang = attrs["lang"].strip()
        elif tag == "head":
            self.has_head = True
        elif tag == "title":
            self._in_title = True
        elif tag in {"script", "style", "noscript", "template"}:
            self._skip_text_depth += 1
        elif tag == "meta":
            self.has_meta_tags = True
            name = attrs.get("name", "").strip().lower()
            content = attrs.get("content", "").strip()
            if name == "viewport":
                self.viewport_content = content
            elif name == "description" and content:
                self.meta_description = content
        elif tag == "main" or attrs.get("role", "").strip().lower() == "main":
            self.has_main_landmark = True

        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._active_heading = {"level": int(tag[1]), "text": []}
        elif tag == "img":
            alt_present = "alt" in raw_attr_keys
            alt_text = attrs.get("alt", "").strip()
            src = attrs.get("src", "").strip()
            role = attrs.get("role", "").strip().lower()
            aria_hidden = attrs.get("aria-hidden", "").strip().lower() == "true"
            self.images.append(
                {
                    "src": src,
                    "alt_present": alt_present,
                    "alt": alt_text,
                    "decorative": role in {"presentation", "none"} or aria_hidden,
                }
            )
            if alt_text:
                if self._button_stack:
                    self._button_stack[-1]["child_alt"].append(alt_text)
                if self._link_stack:
                    self._link_stack[-1]["child_alt"].append(alt_text)
        elif tag == "button":
            self._button_stack.append(
                {
                    "text": [],
                    "child_alt": [],
                    "aria_label": attrs.get("aria-label", "").strip(),
                    "aria_labelledby": attrs.get("aria-labelledby", "").strip(),
                    "title": attrs.get("title", "").strip(),
                    "aria_hidden": attrs.get("aria-hidden", "").strip().lower() == "true",
                    "type": attrs.get("type", "submit"),
                    "id": attrs.get("id", ""),
                    "class": attrs.get("class", ""),
                }
            )
        elif tag == "a":
            self._link_stack.append(
                {
                    "href": attrs.get("href", "").strip() if "href" in raw_attr_keys else None,
                    "text": [],
                    "child_alt": [],
                    "aria_label": attrs.get("aria-label", "").strip(),
                    "aria_labelledby": attrs.get("aria-labelledby", "").strip(),
                    "title": attrs.get("title", "").strip(),
                    "aria_hidden": attrs.get("aria-hidden", "").strip().lower() == "true",
                }
            )
        elif tag == "label":
            self._label_depth += 1
            if attrs.get("for"):
                self.labels_for.add(attrs["for"].strip())
        elif tag in {"input", "select", "textarea"}:
            input_type = attrs.get("type", "text").strip().lower() if tag == "input" else tag
            if input_type not in {"hidden", "submit", "button", "reset", "image"}:
                self.form_controls.append(
                    {
                        "tag": tag,
                        "type": input_type,
                        "id": attrs.get("id", "").strip(),
                        "name": attrs.get("name", "").strip(),
                        "placeholder": attrs.get("placeholder", "").strip(),
                        "aria_label": attrs.get("aria-label", "").strip(),
                        "aria_labelledby": attrs.get("aria-labelledby", "").strip(),
                        "title": attrs.get("title", "").strip(),
                        "inside_label": self._label_depth > 0,
                    }
                )

        # Layout overflow hints from inline styles or legacy width attributes
        style = attrs.get("style", "")
        if style:
            for match in FIXED_WIDTH_RE.finditer(style):
                px = float(match.group(2))
                is_min = bool(match.group(1))
                has_max = bool(MAX_WIDTH_RE.search(style))
                if (is_min and px >= 480) or (not is_min and px >= 500 and not has_max and tag not in {"img", "svg"}):
                    self.overflow_suspects.append(f"<{tag} style=\"{style[:80]}\">")
                    break

            fg_m = COLOR_PROP_RE.search(style)
            bg_m = BG_COLOR_PROP_RE.search(style)
            if fg_m and bg_m:
                fg_rgb = _parse_css_color(fg_m.group(1))
                bg_rgb = _parse_css_color(bg_m.group(1))
                if fg_rgb and bg_rgb:
                    ratio = contrast_ratio(fg_rgb, bg_rgb)
                    if ratio < 4.5:
                        self.contrast_suspects.append(
                            f"<{tag}> contrast {ratio:.2f}:1 ({fg_m.group(1).strip()} on {bg_m.group(1).strip()})"
                        )

        if tag == "table" and attrs.get("width", "").isdigit():
            if int(attrs["width"]) >= 500:
                self.overflow_suspects.append(f'<table width="{attrs["width"]}">')

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        elif tag in {"script", "style", "noscript", "template"}:
            self._skip_text_depth = max(0, self._skip_text_depth - 1)
        elif tag in {"h1", "h2", "h3", "h4", "h5", "h6"} and self._active_heading:
            text = " ".join("".join(self._active_heading["text"]).split())
            self.headings.append({"level": self._active_heading["level"], "text": text})
            self._active_heading = None
        elif tag == "button" and self._button_stack:
            btn = self._button_stack.pop()
            btn["text_joined"] = " ".join("".join(btn["text"]).split())
            self.buttons.append(btn)
        elif tag == "a" and self._link_stack:
            lnk = self._link_stack.pop()
            lnk["text_joined"] = " ".join("".join(lnk["text"]).split())
            self.links.append(lnk)
        elif tag == "label":
            self._label_depth = max(0, self._label_depth - 1)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._skip_text_depth > 0:
            return
        if data.strip():
            self.visible_text_parts.append(data)
        if self._active_heading is not None:
            self._active_heading["text"].append(data)
        if self._button_stack:
            self._button_stack[-1]["text"].append(data)
        if self._link_stack:
            self._link_stack[-1]["text"].append(data)


def score_to_grade(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def compute_score(findings: list[dict[str, Any]]) -> int:
    score = 100
    for item in findings:
        score -= SEVERITY_PENALTY.get(item.get("severity", "Pass"), 0)
    return max(0, min(100, score))


def count_by_severity(findings: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"Blocker": 0, "Major": 0, "Minor": 0, "Pass": 0}
    for item in findings:
        sev = item.get("severity")
        if sev in counts:
            counts[sev] += 1
    return counts


def sort_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        findings,
        key=lambda f: (
            SEVERITY_ORDER.get(f.get("severity", "Pass"), 99),
            f.get("category", ""),
            f.get("rule_id", ""),
        ),
    )


def analyze_page(
    *,
    url: str,
    html: str,
    markdown: str = "",
    links: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
    http_status: int | None = 200,
    page_state: dict[str, Any] | None = None,
    render_warnings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run deterministic DOM, accessibility, SEO, mobile-layout, and reliability checks."""
    inspector = _DOMInspector()
    try:
        inspector.feed(html or "")
        inspector.close()
    except Exception:
        pass

    meta = metadata or {}
    findings: list[dict[str, Any]] = []

    def add(
        rule_id: str,
        severity: str,
        category: str,
        title: str,
        detail: str,
        fix: str,
        *,
        source: str = "static",
        evidence: str = "",
        wcag: str = "",
    ) -> None:
        findings.append(
            {
                "rule_id": rule_id,
                "severity": severity,
                "category": category,
                "title": title,
                "detail": detail,
                "fix": fix,
                "source": source,
                "evidence": evidence[:280],
                "wcag": wcag,
                "regression_status": "pass" if severity == "Pass" else "baseline",
            }
        )

    # 1. HTTP status & page_state
    status_code = http_status if http_status is not None else 200
    state_name = (page_state or {}).get("state", "ok")
    if status_code >= 500 or status_code in {401, 403, 404} or state_name == "error":
        add(
            "http-status-error",
            "Blocker",
            "Reliability",
            f"Target returned HTTP {status_code} ({state_name})",
            f"The audited URL responded with HTTP {status_code} and page state '{state_name}'.",
            "Verify server routing, authentication headers, and backend health for this route before release.",
            evidence=f"status={status_code}, page_state={state_name}",
        )
    elif status_code >= 400:
        add(
            "http-status-error",
            "Major",
            "Reliability",
            f"Target returned client error HTTP {status_code}",
            f"The server responded with HTTP {status_code} when scraping {url}.",
            "Confirm the route returns HTTP 200 OK for standard browser requests.",
            evidence=f"status={status_code}",
        )
    else:
        add(
            "pass-http-ok",
            "Pass",
            "Reliability",
            f"HTTP {status_code} healthy document response",
            "Target returned a successful HTTP document response without gateway errors.",
            "No action required.",
            evidence=f"HTTP {status_code}",
        )

    has_document_head = inspector.has_head or inspector.has_html_tag or inspector.has_meta_tags
    # Vision/Firecrawl strips <title>/<meta>/<link> out of <head> into `metadata` when returning cleaned `html`.
    # If <head> is completely empty in HTML yet `metadata` carries head fields (title/description/og),
    # do not emit a false-positive missing-viewport blocker for tags stripped by the scraper.
    head_sanitized_by_scraper = (
        not inspector.has_meta_tags
        and not inspector.title_parts
        and bool(meta.get("title") or meta.get("description") or meta.get("og"))
    )

    # 2. Document <title>
    dom_title = " ".join("".join(inspector.title_parts).split())
    page_title = dom_title or str(meta.get("title") or "").strip()
    if (not page_title or len(page_title) < 3) and has_document_head:
        add(
            "missing-title",
            "Major",
            "SEO & Metadata",
            "Missing or empty <title> element",
            "The document has no descriptive <title>, hurting browser tabs, screen reader announcements, and search previews.",
            "Add a concise, unique <title> inside <head> (e.g. <title>Dashboard — Product Name</title>).",
            wcag="2.4.2",
        )
    elif page_title and len(page_title) >= 3:
        add(
            "pass-title",
            "Pass",
            "SEO & Metadata",
            "Descriptive <title> present",
            f'Document defines title "{page_title[:80]}".',
            "No action required.",
            evidence=page_title[:120],
            wcag="2.4.2",
        )

    # 3. <html lang>
    html_lang = inspector.html_lang or str(meta.get("language") or "").strip()
    if not html_lang and has_document_head:
        add(
            "missing-lang",
            "Minor",
            "Accessibility",
            "Missing lang attribute on <html>",
            "Assistive technologies rely on <html lang=\"...\"> to pick pronunciation rules.",
            'Set a valid BCP-47 language attribute on the root element, e.g. <html lang="en">.',
            wcag="3.1.1",
        )

    # 4. Viewport meta tag & zoom lock
    # Only flag missing-viewport when the scraped HTML actually contains a document head/shell
    # (prevents false positives when Vision returns markdown or a body-only HTML fragment without <head>).
    viewport_content = inspector.viewport_content
    if viewport_content is None and meta.get("viewport"):
        viewport_content = str(meta.get("viewport")).strip()

    if viewport_content is None:
        if has_document_head and not head_sanitized_by_scraper:
            add(
                "missing-viewport",
                "Blocker",
                "Mobile & Layout",
                "Missing <meta name=\"viewport\"> tag",
                "Mobile browsers fall back to a 980px virtual viewport, causing tiny text and horizontal overflow.",
                'Add <meta name="viewport" content="width=device-width, initial-scale=1"> inside <head>.',
                wcag="1.4.10",
            )
    else:
        vp_lower = viewport_content.lower().replace(" ", "")
        if "user-scalable=no" in vp_lower or "user-scalable=0" in vp_lower or "maximum-scale=1" in vp_lower:
            add(
                "viewport-zoom-disabled",
                "Major",
                "Accessibility",
                "Viewport meta disables pinch-to-zoom",
                f'Viewport declaration "{viewport_content}" restricts user scaling on mobile devices.',
                'Remove user-scalable=no and maximum-scale=1 so users can zoom at least 200% (width=device-width, initial-scale=1).',
                evidence=viewport_content,
                wcag="1.4.4",
            )
        else:
            add(
                "pass-viewport",
                "Pass",
                "Mobile & Layout",
                "Responsive viewport meta configured",
                "Viewport enables device-width scaling without blocking zoom.",
                "No action required.",
                evidence=viewport_content,
                wcag="1.4.10",
            )

    # 5. Meta description
    meta_desc = inspector.meta_description or str(meta.get("description") or "").strip()
    if not meta_desc and has_document_head:
        add(
            "missing-meta-description",
            "Minor",
            "SEO & Metadata",
            "Missing <meta name=\"description\">",
            "Pages without a meta description generate inconsistent search and link-card snippets.",
            'Add <meta name="description" content="Concise 120-155 character summary of the page."> in <head>.',
        )

    # 6. Heading structure (h1 presence, count, hierarchy jumps)
    h1s = [h for h in inspector.headings if h["level"] == 1]
    markdown_has_h1 = bool(markdown and re.search(r"(?m)^#\s+\S", markdown))
    if not h1s and not (not inspector.headings and markdown_has_h1):
        add(
            "missing-h1",
            "Major",
            "Accessibility",
            "No <h1> heading found",
            "Pages should expose a single primary <h1> heading to establish document hierarchy for keyboard and screen reader users.",
            "Promote the primary page headline to <h1> and ensure subsequent sections use <h2>/<h3> in order.",
            wcag="1.3.1",
        )
    elif len(h1s) > 1:
        add(
            "multiple-h1",
            "Minor",
            "Accessibility",
            f"Multiple <h1> elements detected ({len(h1s)})",
            "More than one top-level <h1> can blur document outline hierarchy.",
            "Keep one primary <h1> for the page title and demote secondary hero or card headers to <h2>.",
            evidence=", ".join(h["text"][:40] for h in h1s[:4]),
            wcag="1.3.1",
        )

    jumps: list[str] = []
    prev_level: int | None = None
    for h in inspector.headings:
        lvl = h["level"]
        if prev_level is not None and lvl > prev_level + 1:
            jumps.append(f"h{prev_level} -> h{lvl} ('{h['text'][:32]}')")
        prev_level = lvl
    if jumps:
        add(
            "heading-hierarchy-jump",
            "Major",
            "Accessibility",
            "Heading levels skipped",
            "Skipping heading levels breaks screen reader outline navigation.",
            "Use sequential heading levels (h1 -> h2 -> h3) and style visual size via CSS classes instead of heading rank.",
            evidence="; ".join(jumps[:4]),
            wcag="1.3.1",
        )
    elif inspector.headings:
        add(
            "pass-headings",
            "Pass",
            "Accessibility",
            "Sequential heading hierarchy",
            f"Checked {len(inspector.headings)} headings with no skipped levels.",
            "No action required.",
            evidence=" -> ".join(f"h{h['level']}" for h in inspector.headings[:8]),
            wcag="1.3.1",
        )

    # 7. Images: missing alt & broken src
    non_decorative_imgs = [img for img in inspector.images if not img["decorative"]]
    missing_alt_imgs = [img for img in non_decorative_imgs if not img["alt_present"]]
    broken_src_imgs = [
        img for img in inspector.images if not img["src"] or img["src"].lower() in {"undefined", "null", "#"}
    ]
    if missing_alt_imgs:
        sev = (
            "Blocker"
            if len(missing_alt_imgs) >= 5
            or (len(non_decorative_imgs) >= 2 and len(missing_alt_imgs) / len(non_decorative_imgs) > 0.5)
            else "Major"
        )
        sample_srcs = ", ".join((img["src"] or "<no src>")[:45] for img in missing_alt_imgs[:4])
        add(
            "img-missing-alt",
            sev,
            "Accessibility",
            "Image missing alt text" if len(missing_alt_imgs) == 1 else f"{len(missing_alt_imgs)} images missing alt text",
            f"{len(missing_alt_imgs)} of {len(non_decorative_imgs)} non-decorative <img> elements omit alt text.",
            'Provide descriptive alt="..." text for informative images, or explicit alt="" for purely decorative graphics.',
            evidence=sample_srcs,
            wcag="1.1.1",
        )
    elif inspector.images:
        add(
            "pass-img-alt",
            "Pass",
            "Accessibility",
            f"All {len(inspector.images)} image(s) include alt attributes",
            "Every image on the page defines an alt attribute or decorative role.",
            "No action required.",
            wcag="1.1.1",
        )

    if broken_src_imgs:
        add(
            "broken-image-src",
            "Major",
            "Media & Assets",
            f"{len(broken_src_imgs)} image(s) have empty or invalid src",
            "Images with empty, '#', 'null', or 'undefined' src render broken icons or trigger redundant requests.",
            "Guard image components against missing URLs and render a clean fallback container instead.",
            evidence=", ".join(repr(img["src"]) for img in broken_src_imgs[:4]),
        )

    # 8. Empty buttons (Blocker) & empty links (Major)
    empty_buttons = [
        b
        for b in inspector.buttons
        if not b["aria_hidden"]
        and not (b["text_joined"] or b["aria_label"] or b["aria_labelledby"] or b["title"] or b["child_alt"])
    ]
    if empty_buttons:
        add(
            "empty-button",
            "Blocker",
            "Accessibility",
            "Button has no accessible name" if len(empty_buttons) == 1 else
            f"{len(empty_buttons)} buttons have no accessible name",
            "Icon-only or empty <button> controls announce as unnamed buttons to assistive technologies.",
            'Add visible text or an aria-label that describes the action.',
            evidence=", ".join(
                f"<button id='{b['id']}' class='{b['class']}'>" if (b["id"] or b["class"]) else "<button></button>"
                for b in empty_buttons[:4]
            ),
            wcag="4.1.2",
        )

    empty_links = [
        lnk
        for lnk in inspector.links
        if lnk["href"] is not None
        and not lnk["aria_hidden"]
        and not (
            lnk["text_joined"] or lnk["aria_label"] or lnk["aria_labelledby"] or lnk["title"] or lnk["child_alt"]
        )
    ]
    if empty_links:
        add(
            "empty-link",
            "Major",
            "Accessibility",
            f"{len(empty_links)} link(s) have no accessible label",
            "Anchor elements without visible text or aria-label force screen readers to read raw URLs.",
            'Add descriptive link text or aria-label="..." describing the destination.',
            evidence=", ".join(f'<a href="{(l["href"] or "")[:45]}">' for l in empty_links[:4]),
            wcag="2.4.4",
        )

    # 9. Broken internal anchor targets (#fragment) & dead href placeholders
    broken_anchors: list[str] = []
    dead_hrefs: list[str] = []
    for lnk in inspector.links:
        href = lnk["href"]
        if href is None:
            continue
        lower_href = href.lower()
        if href.startswith("#") and len(href) > 1:
            target_id = href[1:]
            if target_id.lower() != "top" and target_id not in inspector.ids and target_id not in inspector.anchor_names:
                broken_anchors.append(href)
        elif lower_href == "" or lower_href.startswith("javascript:"):
            dead_hrefs.append(href or '""')

    if broken_anchors:
        unique_broken = list(dict.fromkeys(broken_anchors))
        add(
            "broken-internal-anchor",
            "Major",
            "Navigation",
            "Broken link within the page" if len(unique_broken) == 1 else f"{len(unique_broken)} broken links within the page",
            "In-page fragment links reference element IDs that do not exist in the rendered DOM.",
            "Ensure each #fragment href matches a real element id=\"...\" on the page or remove dead jump links.",
            evidence=", ".join(unique_broken[:5]),
        )

    if dead_hrefs:
        add(
            "dead-href-placeholder",
            "Minor",
            "Navigation",
            f"{len(dead_hrefs)} link(s) use empty or javascript: href",
            "Links with href=\"\" or javascript:void(0) break middle-click, copy-link, and keyboard semantics.",
            "Replace interactive triggers that do not navigate to a URL with a native <button type=\"button\">.",
            evidence=", ".join(dead_hrefs[:4]),
        )

    # 10. Form controls without labels
    unlabeled_controls = []
    for ctrl in inspector.form_controls:
        has_label = (
            ctrl["inside_label"]
            or (ctrl["id"] and ctrl["id"] in inspector.labels_for)
            or bool(ctrl["aria_label"])
            or bool(ctrl["aria_labelledby"])
            or bool(ctrl["title"])
        )
        if not has_label:
            unlabeled_controls.append(ctrl)
    if unlabeled_controls:
        add(
            "form-input-missing-label",
            "Major",
            "Accessibility",
            "Form field missing a label" if len(unlabeled_controls) == 1 else f"{len(unlabeled_controls)} form fields missing labels",
            "Inputs relying only on placeholder text lose context once typed into and fail screen reader labeling.",
            'Pair every input with <label for="field-id"> or an explicit aria-label attribute.',
            evidence=", ".join(
                f"<{c['tag']} type='{c['type']}' placeholder='{c['placeholder']}'>" for c in unlabeled_controls[:4]
            ),
            wcag="1.3.1",
        )

    # 11. Main landmark
    if html and not inspector.has_main_landmark:
        add(
            "missing-main-landmark",
            "Minor",
            "Accessibility",
            "Missing <main> landmark",
            "No <main> element or role=\"main\" container found for keyboard skip-to-content navigation.",
            "Wrap the page's primary content area inside a single <main> element.",
            wcag="1.3.1",
        )

    # 12. Mobile layout overflow suspects
    if inspector.overflow_suspects:
        add(
            "layout-overflow-risk",
            "Major",
            "Mobile & Layout",
            "Fixed widths may cause mobile overflow",
            "Large fixed pixel widths without max-width: 100% cause horizontal scrolling on 390px mobile viewports.",
            "Replace fixed pixel widths with responsive units or add max-width: 100%; box-sizing: border-box.",
            evidence="; ".join(inspector.overflow_suspects[:3]),
            wcag="1.4.10",
        )

    # 13. Inline WCAG 2.1 color contrast check
    if inspector.contrast_suspects:
        add(
            "inline-low-contrast",
            "Minor",
            "Visual & Contrast",
            "Text contrast below 4.5:1",
            "Inline text and background color declarations fall below the WCAG AA 4.5:1 ratio for normal text.",
            "Increase luminance separation between foreground text and background surface to at least 4.5:1.",
            evidence="; ".join(inspector.contrast_suspects[:3]),
            wcag="1.4.3",
        )

    # 14. Raw runtime error strings in visible page text / markdown
    combined_text = "\n".join(inspector.visible_text_parts) + "\n" + (markdown or "")
    error_hits: list[str] = []
    for label, pattern in RAW_ERROR_PATTERNS:
        m = pattern.search(combined_text)
        if m:
            error_hits.append(f"{label}: '{m.group(0)}'")
    if error_hits:
        add(
            "raw-error-string",
            "Blocker",
            "Reliability",
            "Visible runtime exception or error page text detected",
            "The rendered page displays raw error output or an unhandled exception message to end users.",
            "Inspect client/server logs for the crashing route, add error boundaries, and verify the fix with a re-audit.",
            evidence="; ".join(error_hits[:3]),
        )
    else:
        add(
            "pass-no-runtime-errors",
            "Pass",
            "Reliability",
            "No leaked runtime exceptions or stack traces",
            "Rendered document text contains no client-side crash banners or server tracebacks.",
            "No action required.",
        )

    # 15. B3IQ Render screenshot warnings
    for warn in render_warnings or []:
        code = str(warn.get("code") or warn.get("kind") or "render_warning")
        msg = str(warn.get("message") or warn.get("detail") or f"B3IQ Render reported {code}")
        sev = "Blocker" if code in {"blank_main_area"} else "Major"
        add(
            f"render-{code}",
            sev,
            "Visual & Render",
            f"Render visual warning: {code.replace('_', ' ')}",
            msg,
            "Verify above-the-fold assets, fonts, and hydration complete cleanly without leaving blank regions or hung spinners.",
            source="render",
            evidence=code,
        )

    # Summary pass marker when zero Blockers & zero Majors exist
    issue_counts = count_by_severity(findings)
    if issue_counts["Blocker"] == 0 and issue_counts["Major"] == 0:
        add(
            "pass-a11y-basics",
            "Pass",
            "Accessibility",
            "Core accessibility, mobile viewport, and DOM checks passed",
            "Zero Blocker or Major static defects detected across viewport, headings, controls, anchors, and runtime text.",
            "No action required.",
        )

    ordered = sort_findings(findings)
    score = compute_score(ordered)
    grade = score_to_grade(score)
    counts = count_by_severity(ordered)

    metrics = {
        "title": page_title,
        "html_lang": html_lang,
        "viewport": viewport_content,
        "headings_count": len(inspector.headings),
        "images_count": len(inspector.images),
        "images_missing_alt": len(missing_alt_imgs),
        "buttons_count": len(inspector.buttons),
        "empty_buttons": len(empty_buttons),
        "links_count": len(links) if links else len(inspector.links),
        "broken_anchors": len(broken_anchors),
        "form_controls_count": len(inspector.form_controls),
        "unlabeled_controls": len(unlabeled_controls),
        "has_main_landmark": inspector.has_main_landmark,
    }

    return {
        "page_title": page_title,
        "score": score,
        "grade": grade,
        "counts": counts,
        "findings": ordered,
        "detected_rule_ids": [f["rule_id"] for f in ordered],
        "metrics": metrics,
    }


def _finding_key(finding: dict[str, Any]) -> str:
    rule_id = str(finding.get("rule_id") or "").strip().lower()
    if rule_id and not rule_id.startswith("ai-"):
        return rule_id
    cat = str(finding.get("category") or "").strip().lower()
    title = re.sub(r"\s+", " ", str(finding.get("title") or "").strip().lower())
    return f"{cat}::{title}"


def compute_regression_diff(
    *,
    current_score: int,
    current_findings: list[dict[str, Any]],
    previous_audit: dict[str, Any] | None,
) -> dict[str, Any]:
    """Compare current audit findings & score against the most recent completed audit for the same URL."""
    if not previous_audit:
        for f in current_findings:
            f["regression_status"] = "pass" if f.get("severity") == "Pass" else "baseline"
        return {
            "has_previous": False,
            "previous_audit_id": None,
            "previous_completed_at": None,
            "previous_score": None,
            "score_delta": 0,
            "trend": "baseline",
            "new_findings": [],
            "resolved_findings": [],
            "persistent_findings_count": sum(1 for f in current_findings if f.get("severity") != "Pass"),
        }

    prev_findings = previous_audit.get("findings") or []
    prev_score = int(previous_audit.get("score") if previous_audit.get("score") is not None else 0)
    score_delta = current_score - prev_score

    prev_issues = {_finding_key(f): f for f in prev_findings if f.get("severity") != "Pass"}
    curr_issues = {_finding_key(f): f for f in current_findings if f.get("severity") != "Pass"}

    new_findings: list[dict[str, Any]] = []
    persistent_count = 0
    for f in current_findings:
        if f.get("severity") == "Pass":
            f["regression_status"] = "pass"
            continue
        key = _finding_key(f)
        if key in prev_issues:
            f["regression_status"] = "persisted"
            persistent_count += 1
        else:
            f["regression_status"] = "new"
            new_findings.append(
                {
                    "rule_id": f.get("rule_id"),
                    "severity": f.get("severity"),
                    "category": f.get("category"),
                    "title": f.get("title"),
                }
            )

    resolved_findings = [
        {
            "rule_id": pf.get("rule_id"),
            "severity": pf.get("severity"),
            "category": pf.get("category"),
            "title": pf.get("title"),
        }
        for key, pf in prev_issues.items()
        if key not in curr_issues
    ]

    if score_delta > 0 or (score_delta == 0 and len(resolved_findings) > len(new_findings)):
        trend = "improved"
    elif score_delta < 0 or len(new_findings) > len(resolved_findings):
        trend = "regressed"
    else:
        trend = "unchanged"

    return {
        "has_previous": True,
        "previous_audit_id": previous_audit.get("id"),
        "previous_completed_at": previous_audit.get("completed_at") or previous_audit.get("created_at"),
        "previous_score": prev_score,
        "score_delta": score_delta,
        "trend": trend,
        "new_findings": new_findings,
        "resolved_findings": resolved_findings,
        "persistent_findings_count": persistent_count,
    }


_READY_FOR_RELEASE_RE = re.compile(
    r"\b(?:(?:visually\s+)?ready\s+(?:for\s+release|to\s+(?:release|ship|deploy|launch))"
    r"|ship[- ]ready|release[- ]ready|safe\s+to\s+(?:ship|release|deploy))\b",
    re.IGNORECASE,
)
_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:not|isn't|isnt|aren't|cannot|can't|never|before|until|blocked|far\s+from|unready)\b"
    r"(?:\s+[a-z']+){0,3}\s*$",
    re.IGNORECASE,
)


def _claims_ready_for_release(text: str) -> bool:
    for match in _READY_FOR_RELEASE_RE.finditer(text):
        prefix = text[max(0, match.start() - 40) : match.start()]
        if not _NEGATION_PREFIX_RE.search(prefix):
            return True
    return False


def reconcile_release_readiness_summary(
    *,
    summary: str,
    score: int,
    grade: str,
    counts: dict[str, int],
) -> str:
    """Prevent AI summaries from claiming a page is release-ready when blockers exist or score < 80."""
    clean = " ".join((summary or "").split()).strip()
    blockers = int(counts.get("Blocker") or 0)
    if not clean or (blockers == 0 and score >= 80):
        return clean
    if not _claims_ready_for_release(clean):
        return clean

    if blockers > 0:
        issue_word = "issue" if blockers == 1 else "issues"
        verb = "remains" if blockers == 1 else "remain"
        lead = (
            f"Not ready for release yet — {blockers} release-blocking {issue_word} {verb} "
            f"despite clean visual hierarchy."
        )
    else:
        majors = int(counts.get("Major") or 0)
        minors = int(counts.get("Minor") or 0)
        lead = (
            f"Not ready for release yet — Grade {grade} ({score}/100) with "
            f"{majors} major and {minors} minor issue(s) to address first."
        )

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()]
    kept = [s for s in sentences if not _claims_ready_for_release(s)]
    if kept:
        return f"{lead} {' '.join(kept)}"
    return lead


def build_deterministic_summary(
    *,
    url: str,
    score: int,
    grade: str,
    counts: dict[str, int],
    regression_diff: dict[str, Any],
) -> str:
    issues_total = counts["Blocker"] + counts["Major"] + counts["Minor"]
    if issues_total == 0:
        base = f"Visual QA scored {url} at {score}/100 ({grade}) with zero static accessibility, layout, or runtime blockers."
    elif counts["Blocker"] > 0:
        b = counts["Blocker"]
        issue_word = "issue" if b == 1 else "issues"
        verb = "remains" if b == 1 else "remain"
        base = (
            f"Not ready for release yet — {b} release-blocking {issue_word} {verb} on {url} "
            f"(Grade {grade}, {score}/100; {counts['Major']} major, {counts['Minor']} minor)."
        )
    elif score < 80:
        base = (
            f"Not ready for release yet — {url} scored {score}/100 (Grade {grade}) with "
            f"{counts['Major']} major and {counts['Minor']} minor finding(s)."
        )
    else:
        base = (
            f"Visual QA scored {url} at {score}/100 ({grade}) with "
            f"{counts['Blocker']} blocker(s), {counts['Major']} major, and {counts['Minor']} minor finding(s)."
        )
    if regression_diff.get("has_previous"):
        delta = regression_diff["score_delta"]
        sign = "+" if delta > 0 else ""
        base += (
            f" Compared to the previous run ({regression_diff['previous_score']}/100), "
            f"score moved {sign}{delta} pts ({len(regression_diff['new_findings'])} new, "
            f"{len(regression_diff['resolved_findings'])} resolved)."
        )
    return base


def render_issue_markdown(audit: dict[str, Any]) -> str:
    """Render a clean, paste-ready GitHub Issue Markdown bug report."""
    url = audit.get("final_url") or audit.get("url") or ""
    score = audit.get("score")
    grade = audit.get("grade") or "-"
    counts = audit.get("counts") or count_by_severity(audit.get("findings") or [])
    diff = audit.get("regression_diff") or {}
    media = audit.get("media") or {}
    desktop = media.get("desktop_screenshot") or {}
    mobile = media.get("mobile_screenshot") or {}
    video = media.get("video") or {}
    findings = audit.get("findings") or []

    lines: list[str] = []
    lines.append(f"## Visual QA Report: {url}")
    if (audit.get("telemetry") or {}).get("demo_mode"):
        lines.extend(["", "> Sample report. Captures, timings and findings are simulated. The URL was not visited."])
    lines.append("")
    delta_str = "Baseline run"
    if diff.get("has_previous"):
        delta = diff.get("score_delta", 0)
        sign = "+" if delta > 0 else ""
        delta_str = (
            f"{sign}{delta} pts vs `{diff.get('previous_audit_id')}` "
            f"({len(diff.get('new_findings') or [])} new, {len(diff.get('resolved_findings') or [])} resolved)"
        )

    if score is None:
        lines.append("- **Score:** N/A (audit failed)")
        err = audit.get("error")
        if isinstance(err, dict) and err.get("message"):
            lines.append(f"- **Error:** {err['message']}")
    else:
        lines.append(
            f"- **Score:** `{score}/100` (Grade **{grade}**) — {counts['Blocker']} Blocker · {counts['Major']} Major · {counts['Minor']} Minor · {counts['Pass']} Pass"
        )
    lines.append(f"- **Regression Status:** {delta_str}")
    if audit.get("goal"):
        lines.append(f"- **Review focus:** {audit['goal']}")
    if audit.get("http_status"):
        lines.append(f"- **HTTP Status:** `{audit['http_status']}`")
    lines.append("")

    if audit.get("summary"):
        lines.append("### Summary")
        lines.append(audit["summary"])
        lines.append("")

    if audit.get("design_notes"):
        lines.append("### Design Review Notes")
        lines.append(audit["design_notes"])
        lines.append("")

    # Media captures
    media_lines: list[str] = []
    if desktop.get("url"):
        media_lines.append(f"- **Desktop Screenshot (1440×900):** [Open PNG]({desktop['url']})")
    if mobile.get("url"):
        media_lines.append(f"- **Mobile Screenshot (390×844):** [Open PNG]({mobile['url']})")
    if video.get("mp4_url"):
        dur = f" ({video['duration_s']:.1f}s)" if isinstance(video.get("duration_s"), (int, float)) else ""
        media_lines.append(f"- **Desktop recording{dur}:** [Watch MP4]({video['mp4_url']})")
    if video.get("vtt_url"):
        media_lines.append(f"- **Captions (WebVTT):** [Download VTT]({video['vtt_url']})")
    if media_lines:
        lines.append("### Captured Evidence (B3IQ Render)")
        lines.extend(media_lines)
        lines.append("")

    # Findings table (only failing findings first, then concise pass count)
    actionable = [f for f in findings if f.get("severity") != "Pass"]
    lines.append("### Actionable Findings")
    if not actionable:
        lines.append("No actionable defects detected.")
    else:
        lines.append("| Severity | Category | Finding | Recommended Fix |")
        lines.append("|---|---|---|---|")
        for f in actionable:
            sev = f.get("severity", "Minor")
            cat = str(f.get("category", "")).replace("|", "\\|")
            tag = " *(NEW)*" if f.get("regression_status") == "new" else ""
            title = str(f.get("title", "")).replace("|", "\\|")
            detail = str(f.get("detail", "")).replace("|", "\\|")
            fix = str(f.get("fix", "")).replace("|", "\\|")
            lines.append(f"| **{sev}** | {cat} | {title}{tag}: {detail} | {fix} |")
    lines.append("")

    if diff.get("resolved_findings"):
        lines.append("### Resolved Since Previous Audit")
        for rf in diff["resolved_findings"]:
            lines.append(f"- [{rf.get('severity')}] {rf.get('title')} (`{rf.get('rule_id')}`)")
        lines.append("")

    telemetry = audit.get("telemetry") or {}
    lines.append(
        f"<sub>Generated by <code>b3-visual-qa</code> · Audit ID <code>{audit.get('id', 'eval')}</code> · "
        f"Scrape tier <code>{telemetry.get('scrape_tier') or 'static'}</code> · "
        f"Model <code>{telemetry.get('model') or 'deterministic'}</code></sub>"
    )
    return "\n".join(lines).strip() + "\n"
