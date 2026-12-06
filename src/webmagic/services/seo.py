import json
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from webmagic.core.config import settings
from webmagic.domain.blocks import FaqBlock, StrictBlockModel
from webmagic.domain.models import Page


@dataclass(frozen=True)
class ResolvedBlock:
    block_type: str
    template_path: str
    anchor_id: str | None
    content: StrictBlockModel


@dataclass(frozen=True)
class HreflangLink:
    hreflang: str
    href: str


@dataclass(frozen=True)
class SEOContext:
    locale: str
    og_locale: str
    title: str
    description: str
    robots: str
    canonical_url: str
    og_image_url: str
    hreflang_links: list[HreflangLink]
    json_ld_raw: str


def build_page_url(base_url: str, locale: str, slug: str) -> str:
    clean_base = base_url.rstrip("/")
    clean_slug = slug.strip("/")
    if locale == settings.default_locale:
        if not clean_slug:
            return f"{clean_base}/"
        return f"{clean_base}/{clean_slug}"
    if not clean_slug:
        return f"{clean_base}/{locale}/"
    return f"{clean_base}/{locale}/{clean_slug}"


def _build_json_ld_graph(
    page: Page,
    resolved_blocks: list[ResolvedBlock],
    canonical_url: str,
    base_url: str,
) -> dict[str, Any]:
    clean_base = base_url.rstrip("/")
    org_id = f"{clean_base}/#organization"

    graph: list[dict[str, Any]] = [
        {
            "@type": "ProfessionalService",
            "@id": org_id,
            "name": settings.app_name,
            "url": f"{clean_base}/",
            "email": settings.contact_email,
            "areaServed": ["Ukraine", "Worldwide"],
            "description": (
                "Інженерні веб-рішення та ШІ-автоматизація для малого й середнього бізнесу: "
                "лікування сайтів від вірусів, аудит, доробка, перенесення та розробка."
            ),
        }
    ]

    if page.slug:
        home_url = build_page_url(clean_base, page.locale, "")
        home_name = "Головна" if page.locale == "uk" else "Home"
        graph.append(
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": home_name,
                        "item": home_url,
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": page.h1,
                        "item": canonical_url,
                    },
                ],
            }
        )

    if page.page_type == "landing":
        service_node: dict[str, Any] = {
            "@type": "Service",
            "name": page.h1,
            "description": page.seo_description,
            "url": canonical_url,
            "provider": {"@id": org_id},
            "areaServed": ["Ukraine", "Worldwide"],
        }
        if page.schema_service_json:
            for key, value in page.schema_service_json.items():
                if key not in {"@type", "@context"}:
                    service_node[key] = value
        graph.append(service_node)

    faq_entities: list[dict[str, Any]] = []
    for block in resolved_blocks:
        if block.block_type == "faq" and isinstance(block.content, FaqBlock):
            for item in block.content.items:
                faq_entities.append(
                    {
                        "@type": "Question",
                        "name": item.question,
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": item.answer,
                        },
                    }
                )

    if faq_entities:
        graph.append(
            {
                "@type": "FAQPage",
                "mainEntity": faq_entities,
            }
        )

    return {
        "@context": "https://schema.org",
        "@graph": graph,
    }


def build_seo_context(
    page: Page,
    resolved_blocks: list[ResolvedBlock],
    alternates: list[Page] | None = None,
    base_url: str | None = None,
    is_preview: bool = False,
) -> SEOContext:
    clean_base = (base_url or settings.canonical_base_url).rstrip("/")
    canonical_url = page.canonical_url or build_page_url(clean_base, page.locale, page.slug)
    og_image_url = (
        page.og_image_url
        if page.og_image_url and page.og_image_url.startswith("http")
        else f"{clean_base}{page.og_image_url or '/static/images/og-default.svg'}"
    )
    robots = "noindex, nofollow" if is_preview else page.seo_robots
    og_locale = "uk_UA" if page.locale == "uk" else "en_US"

    hreflang_links: list[HreflangLink] = []
    if alternates and len(alternates) > 1:
        default_href: str | None = None
        for alt in alternates:
            alt_url = build_page_url(clean_base, alt.locale, alt.slug)
            hreflang_links.append(HreflangLink(hreflang=alt.locale, href=alt_url))
            if alt.locale == settings.default_locale:
                default_href = alt_url
        hreflang_links.append(
            HreflangLink(
                hreflang="x-default",
                href=default_href or hreflang_links[0].href,
            )
        )

    graph = _build_json_ld_graph(
        page=page,
        resolved_blocks=resolved_blocks,
        canonical_url=canonical_url,
        base_url=clean_base,
    )
    # Escape closing script tags defensively when embedding JSON inside <script>
    json_ld_raw = json.dumps(graph, ensure_ascii=False).replace("</", "<\\/")

    return SEOContext(
        locale=page.locale,
        og_locale=og_locale,
        title=page.seo_title,
        description=page.seo_description,
        robots=robots,
        canonical_url=canonical_url,
        og_image_url=og_image_url,
        hreflang_links=hreflang_links,
        json_ld_raw=json_ld_raw,
    )


def render_sitemap_xml(pages: list[Page], base_url: str | None = None) -> str:
    clean_base = (base_url or settings.canonical_base_url).rstrip("/")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for page in pages:
        if page.status != "published":
            continue
        if "noindex" in page.seo_robots.lower():
            continue
        loc = xml_escape(page.canonical_url or build_page_url(clean_base, page.locale, page.slug))
        lastmod = page.updated_at.strftime("%Y-%m-%dT%H:%M:%SZ")
        priority = f"{float(page.sitemap_priority):.1f}"
        lines.extend(
            [
                "  <url>",
                f"    <loc>{loc}</loc>",
                f"    <lastmod>{lastmod}</lastmod>",
                f"    <priority>{priority}</priority>",
                "  </url>",
            ]
        )
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def render_robots_txt(base_url: str | None = None) -> str:
    clean_base = (base_url or settings.canonical_base_url).rstrip("/")
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin/\n"
        "Disallow: /api/\n"
        "\n"
        f"Sitemap: {clean_base}/sitemap.xml\n"
    )
