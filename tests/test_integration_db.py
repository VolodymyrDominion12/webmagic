import json
import os
import uuid
from decimal import Decimal

import pytest
from bs4 import BeautifulSoup
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from webmagic.core.database import get_db
from webmagic.core.redis import page_cache
from webmagic.domain.models import Lead, Page, PageBlock
from webmagic.main import create_app
from webmagic.services.seed import seed_database

INTEGRATION_DB_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not INTEGRATION_DB_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL + Redis integration tests.",
)


@pytest.fixture
async def db_session() -> AsyncSession:
    assert INTEGRATION_DB_URL is not None
    test_engine = create_async_engine(INTEGRATION_DB_URL, echo=False)
    session_maker = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_maker() as session:
        yield session
    await test_engine.dispose()


@pytest.mark.asyncio
async def test_db_constraints_and_cascades_spec_001(db_session: AsyncSession) -> None:
    # AC-2: DB CHECK rejects invalid slug
    bad_page = Page(
        slug="Invalid Slug!",
        locale="uk",
        internal_title="Bad",
        h1="Bad",
        seo_title="Bad",
        seo_description="Bad",
    )
    db_session.add(bad_page)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    # AC-4: Same slug allowed in different locales, forbidden in same locale
    slug_unique_test = f"multi-{uuid.uuid4().hex[:8]}"
    p_uk = Page(
        slug=slug_unique_test,
        locale="uk",
        internal_title="UK",
        h1="UK",
        seo_title="UK",
        seo_description="UK",
    )
    p_en = Page(
        slug=slug_unique_test,
        locale="en",
        internal_title="EN",
        h1="EN",
        seo_title="EN",
        seo_description="EN",
    )
    db_session.add_all([p_uk, p_en])
    await db_session.flush()

    p_uk_dup = Page(
        slug=slug_unique_test,
        locale="uk",
        internal_title="UK Dup",
        h1="UK Dup",
        seo_title="UK Dup",
        seo_description="UK Dup",
    )
    db_session.add(p_uk_dup)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()

    # AC-3: Deleting Page cascades PageBlocks but preserves Leads (SET NULL)
    temp_slug = f"cascade-{uuid.uuid4().hex[:8]}"
    page = Page(
        slug=temp_slug,
        locale="uk",
        internal_title="Temp",
        h1="Temp",
        seo_title="Temp",
        seo_description="Temp",
    )
    db_session.add(page)
    await db_session.flush()

    block = PageBlock(
        page_id=page.id,
        block_type="faq",
        sort_order=0,
        content_json={"title": "FAQ", "items": [{"question": "Q?", "answer": "Answer text."}]},
    )
    lead = Lead(
        source_page_id=page.id,
        source_slug=temp_slug,
        client_name="Олена",
        contact="@olena",
    )
    db_session.add_all([block, lead])
    await db_session.commit()

    lead_id = lead.id
    block_id = block.id

    await db_session.delete(page)
    await db_session.commit()
    db_session.expire_all()

    deleted_block = await db_session.get(PageBlock, block_id)
    preserved_lead = await db_session.get(Lead, lead_id)
    assert deleted_block is None
    assert preserved_lead is not None
    assert preserved_lead.source_page_id is None
    assert preserved_lead.source_slug == temp_slug

    # Cleanup
    await db_session.delete(preserved_lead)
    await db_session.commit()


@pytest.mark.asyncio
async def test_ssr_pages_seo_redirects_sitemap_and_api(db_session: AsyncSession) -> None:
    assert INTEGRATION_DB_URL is not None
    await seed_database(db_session)

    # Create a draft page to assert it stays hidden (SPEC-003 AC-3)
    draft_slug = f"draft-{uuid.uuid4().hex[:8]}"
    draft_page = Page(
        slug=draft_slug,
        locale="uk",
        page_type="landing",
        status="draft",
        internal_title="Draft",
        h1="Draft",
        seo_title="Draft",
        seo_description="Draft desc",
        sitemap_priority=Decimal("0.5"),
    )
    db_session.add(draft_page)
    await db_session.commit()

    test_engine = create_async_engine(INTEGRATION_DB_URL, echo=False)
    session_maker = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )

    app = create_app()

    async def _override_db():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db

    await page_cache.connect()
    await page_cache.invalidate_all_pages()

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Home page
            r_home = await client.get("/")
            assert r_home.status_code == 200
            assert r_home.headers.get("X-Cache") == "MISS"
            soup_home = BeautifulSoup(r_home.text, "html.parser")
            assert len(soup_home.find_all("h1")) == 1
            assert "/likuvannya-sajtiv-vid-virusiv" in r_home.text

            # 2. Second request hits Redis cache
            r_home_cached = await client.get("/")
            assert r_home_cached.status_code == 200
            assert r_home_cached.headers.get("X-Cache") == "HIT"

            # 3. Flagship landing page SEO & JSON-LD
            r_virus = await client.get("/likuvannya-sajtiv-vid-virusiv")
            assert r_virus.status_code == 200
            soup = BeautifulSoup(r_virus.text, "html.parser")
            assert len(soup.find_all("h1")) == 1
            assert soup.find("title") is not None
            assert soup.find("meta", attrs={"name": "description"}) is not None
            canonical = soup.find("link", attrs={"rel": "canonical"})
            assert canonical is not None
            assert canonical["href"] == "https://webmagic.tech/likuvannya-sajtiv-vid-virusiv"

            ld_script = soup.find("script", attrs={"type": "application/ld+json"})
            assert ld_script is not None and ld_script.string
            ld_data = json.loads(ld_script.string)
            ld_types = {n["@type"] for n in ld_data["@graph"]}
            assert {"ProfessionalService", "BreadcrumbList", "Service", "FAQPage"} <= ld_types

            # 4. Trailing slash 301 redirect
            r_slash = await client.get("/likuvannya-sajtiv-vid-virusiv/", follow_redirects=False)
            assert r_slash.status_code == 301
            assert r_slash.headers["location"] == "/likuvannya-sajtiv-vid-virusiv"

            # 5. DB Redirect (SPEC-003 AC-4)
            r_redir = await client.get("/virus-fix", follow_redirects=False)
            assert r_redir.status_code == 301
            assert r_redir.headers["location"] == "/likuvannya-sajtiv-vid-virusiv"

            # 6. Draft page returns 404 and excluded from sitemap (SPEC-003 AC-3)
            r_draft = await client.get(f"/{draft_slug}")
            assert r_draft.status_code == 404

            r_sitemap = await client.get("/sitemap.xml")
            assert r_sitemap.status_code == 200
            assert "https://webmagic.tech/likuvannya-sajtiv-vid-virusiv" in r_sitemap.text
            assert draft_slug not in r_sitemap.text

            # 7. robots.txt
            r_robots = await client.get("/robots.txt")
            assert r_robots.status_code == 200
            assert "Sitemap: https://webmagic.tech/sitemap.xml" in r_robots.text

            # 8. Read-only JSON API (/api/v1/pages/{slug})
            r_api = await client.get("/api/v1/pages/likuvannya-sajtiv-vid-virusiv")
            assert r_api.status_code == 200
            payload = r_api.json()
            assert payload["slug"] == "likuvannya-sajtiv-vid-virusiv"
            assert len(payload["blocks"]) == 10
            assert any(b["block_type"] == "about_author" for b in payload["blocks"])

            # 9. Phase 5: All 5 core landings return 200 with valid SEO + JSON-LD + sitemap
            core_slugs = [
                "likuvannya-sajtiv-vid-virusiv",
                "audit-sajtu",
                "dorobka-sajtu",
                "perenesennya-sajtu",
                "stvorennya-sajtiv",
            ]
            for slug in core_slugs:
                resp = await client.get(f"/{slug}")
                assert resp.status_code == 200, f"Failed on /{slug}"
                s = BeautifulSoup(resp.text, "html.parser")
                assert len(s.find_all("h1")) == 1
                assert s.find("link", attrs={"rel": "canonical"}) is not None
                ld = s.find("script", attrs={"type": "application/ld+json"})
                assert ld is not None and ld.string
                types = {n["@type"] for n in json.loads(ld.string)["@graph"]}
                assert {"ProfessionalService", "BreadcrumbList", "Service", "FAQPage"} <= types
                assert f"https://webmagic.tech/{slug}" in r_sitemap.text
    finally:
        await page_cache.invalidate_all_pages()
        await page_cache.close()
        # Cleanup temporary draft page
        async with session_maker() as cleanup_session:
            res = await cleanup_session.execute(select(Page).where(Page.slug == draft_slug))
            obj = res.scalar_one_or_none()
            if obj is not None:
                await cleanup_session.delete(obj)
                await cleanup_session.commit()
        await test_engine.dispose()
