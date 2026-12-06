import json
import uuid
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from decimal import Decimal

from webmagic.domain.blocks import FaqBlock, FaqItem
from webmagic.domain.models import Page
from webmagic.services.seo import (
    ResolvedBlock,
    build_page_url,
    build_seo_context,
    render_robots_txt,
    render_sitemap_xml,
)


def _make_page(
    slug: str = "audit-sajtu",
    locale: str = "uk",
    page_type: str = "landing",
    status: str = "published",
    seo_robots: str = "index,follow",
) -> Page:
    now = datetime(2026, 12, 6, 10, 0, 0, tzinfo=UTC)
    return Page(
        id=uuid.uuid4(),
        slug=slug,
        locale=locale,
        page_type=page_type,
        status=status,
        internal_title="Test Page",
        h1="Технічний та SEO аудит сайту",
        seo_title="Аудит сайту — WebMagic",
        seo_description="Глибокий технічний аудит сайту з ШІ-діагностикою.",
        seo_robots=seo_robots,
        sitemap_priority=Decimal("0.9"),
        updated_at=now,
        created_at=now,
    )


def test_canonical_urls() -> None:
    assert build_page_url("https://webmagic.tech", "uk", "") == "https://webmagic.tech/"
    assert (
        build_page_url("https://webmagic.tech", "uk", "audit-sajtu")
        == "https://webmagic.tech/audit-sajtu"
    )
    assert build_page_url("https://webmagic.tech", "en", "") == "https://webmagic.tech/en/"
    assert (
        build_page_url("https://webmagic.tech", "en", "site-audit")
        == "https://webmagic.tech/en/site-audit"
    )


def test_seo_context_includes_service_breadcrumbs_and_faq_jsonld() -> None:
    page = _make_page()
    faq_block = ResolvedBlock(
        block_type="faq",
        template_path="blocks/faq.html",
        anchor_id="faq",
        content=FaqBlock(
            title="FAQ",
            items=[FaqItem(question="Скільки триває аудит?", answer="До 24 годин.")],
        ),
    )

    seo = build_seo_context(
        page=page, resolved_blocks=[faq_block], base_url="https://webmagic.tech"
    )
    assert seo.canonical_url == "https://webmagic.tech/audit-sajtu"
    assert seo.robots == "index,follow"

    parsed = json.loads(seo.json_ld_raw)
    types = {node["@type"] for node in parsed["@graph"]}
    assert {"ProfessionalService", "BreadcrumbList", "Service", "FAQPage"} <= types

    faq_node = next(n for n in parsed["@graph"] if n["@type"] == "FAQPage")
    assert len(faq_node["mainEntity"]) == 1
    assert faq_node["mainEntity"][0]["name"] == "Скільки триває аудит?"


def test_seo_context_omits_faq_when_no_visible_faq_block() -> None:
    page = _make_page()
    seo = build_seo_context(page=page, resolved_blocks=[], base_url="https://webmagic.tech")
    parsed = json.loads(seo.json_ld_raw)
    types = {node["@type"] for node in parsed["@graph"]}
    assert "FAQPage" not in types


def test_seo_context_preview_forces_noindex() -> None:
    page = _make_page(seo_robots="index,follow")
    seo = build_seo_context(page=page, resolved_blocks=[], is_preview=True)
    assert seo.robots == "noindex, nofollow"


def test_hreflang_alternates_generated_for_multilingual_group() -> None:
    group_id = uuid.uuid4()
    uk_page = _make_page(slug="audit-sajtu", locale="uk")
    en_page = _make_page(slug="site-audit", locale="en")
    uk_page.translation_group_id = group_id
    en_page.translation_group_id = group_id

    seo = build_seo_context(
        page=uk_page,
        resolved_blocks=[],
        alternates=[uk_page, en_page],
        base_url="https://webmagic.tech",
    )
    hreflangs = {link.hreflang: link.href for link in seo.hreflang_links}
    assert hreflangs == {
        "uk": "https://webmagic.tech/audit-sajtu",
        "en": "https://webmagic.tech/en/site-audit",
        "x-default": "https://webmagic.tech/audit-sajtu",
    }


def test_sitemap_xml_excludes_draft_and_noindex() -> None:
    pub_page = _make_page(slug="audit-sajtu", status="published", seo_robots="index,follow")
    draft_page = _make_page(slug="secret-draft", status="draft", seo_robots="index,follow")
    noindex_page = _make_page(slug="hidden-page", status="published", seo_robots="noindex,nofollow")

    xml_str = render_sitemap_xml(
        [pub_page, draft_page, noindex_page], base_url="https://webmagic.tech"
    )
    root = ET.fromstring(xml_str)  # noqa: S314
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in root.findall("sm:url/sm:loc", ns)]

    assert locs == ["https://webmagic.tech/audit-sajtu"]


def test_robots_txt_contract() -> None:
    txt = render_robots_txt("https://webmagic.tech")
    assert "User-agent: *" in txt
    assert "Disallow: /admin/" in txt
    assert "Disallow: /api/" in txt
    assert "Sitemap: https://webmagic.tech/sitemap.xml" in txt
