import io
import json
import os
import re
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from webmagic.core.config import settings
from webmagic.core.database import get_db
from webmagic.core.redis import page_cache
from webmagic.domain.models import Lead, Page, Redirect
from webmagic.main import create_app
from webmagic.services.seed import seed_database
from webmagic.web.templating import UPLOADS_DIR

INTEGRATION_DB_URL = os.getenv("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not INTEGRATION_DB_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL + Redis admin integration tests.",
)


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match is not None, "CSRF token not found in HTML"
    return match.group(1)


@pytest.mark.asyncio
async def test_admin_auth_csrf_constructor_clone_preview_cache_and_media() -> None:
    assert INTEGRATION_DB_URL is not None
    test_engine = create_async_engine(INTEGRATION_DB_URL, echo=False)
    session_maker = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with session_maker() as seed_session:
        await seed_database(seed_session)

    app = create_app()

    async def _override_db():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db

    await page_cache.connect()
    await page_cache.invalidate_all_pages()

    created_slug = f"tilda-migration-{uuid.uuid4().hex[:6]}"
    cloned_slug = f"{created_slug}-copy"
    uploaded_filename: str | None = None
    temp_lead_id: uuid.UUID | None = None
    temp_redir_path = f"/old-{uuid.uuid4().hex[:6]}"

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            # SPEC-004 AC-1: unauthenticated browser -> 303 redirect; HTMX -> 401
            r_unauth = await client.get("/admin/", follow_redirects=False)
            assert r_unauth.status_code == 303
            assert r_unauth.headers["location"] == "/admin/login"

            r_htmx_unauth = await client.get(
                "/admin/",
                headers={"HX-Request": "true"},
                follow_redirects=False,
            )
            assert r_htmx_unauth.status_code == 401

            # Wrong password -> 401
            r_bad_login = await client.post(
                "/admin/login",
                data={"email": settings.admin_email, "password": "wrong-password"},
                follow_redirects=False,
            )
            assert r_bad_login.status_code == 401

            # Valid login
            r_login = await client.post(
                "/admin/login",
                data={
                    "email": settings.admin_email,
                    "password": settings.admin_password.get_secret_value(),
                },
                follow_redirects=False,
            )
            assert r_login.status_code == 303
            assert r_login.headers["location"] == "/admin/"

            # Dashboard loads and exposes CSRF token
            r_dash = await client.get("/admin/")
            assert r_dash.status_code == 200
            csrf = _extract_csrf(r_dash.text)

            # CSRF protection check: missing CSRF -> 403
            r_no_csrf = await client.post(
                "/admin/pages",
                data={
                    "slug": created_slug,
                    "internal_title": "No CSRF",
                    "h1": "No CSRF",
                    "seo_title": "No CSRF",
                    "seo_description": "No CSRF",
                },
            )
            assert r_no_csrf.status_code == 403

            # Create draft landing page
            r_create = await client.post(
                "/admin/pages",
                data={
                    "csrf_token": csrf,
                    "slug": created_slug,
                    "internal_title": "Перенесення з Tilda",
                    "h1": "Безболісне перенесення сайту з Tilda без втрати SEO",
                    "seo_title": "Перенесення сайту з Tilda без втрати позицій | WebMagic",
                    "seo_description": (
                        "Перенесемо сайт із Tilda на власний незалежний движок зі збереженням "
                        "усіх URL, 301-редиректів та позицій у Google."
                    ),
                    "status": "draft",
                    "category": "migration",
                },
                follow_redirects=False,
            )
            assert r_create.status_code == 303
            edit_url = r_create.headers["location"]
            page_id = edit_url.rstrip("/").split("/")[-1]

            # Add hero + faq blocks via HTMX
            r_add_hero = await client.post(
                f"/admin/pages/{page_id}/blocks",
                headers={"HX-Request": "true", "X-CSRF-Token": csrf},
                data={"block_type": "hero", "anchor_id": "top"},
            )
            assert r_add_hero.status_code == 200
            assert "hero" in r_add_hero.text

            r_add_faq = await client.post(
                f"/admin/pages/{page_id}/blocks",
                headers={"HX-Request": "true", "X-CSRF-Token": csrf},
                data={"block_type": "faq", "anchor_id": "faq"},
            )
            assert r_add_faq.status_code == 200
            assert "faq" in r_add_faq.text

            # SPEC-003 AC-5: Live preview works on draft and ALWAYS sets noindex
            r_preview = await client.get(f"/admin/preview/{page_id}")
            assert r_preview.status_code == 200
            assert r_preview.headers.get("x-robots-tag") == "noindex, nofollow"
            assert 'content="noindex, nofollow"' in r_preview.text

            # Draft is still 404 publicly
            assert (await client.get(f"/{created_slug}")).status_code == 404

            # Publish the page
            r_pub = await client.post(
                f"/admin/pages/{page_id}",
                data={
                    "csrf_token": csrf,
                    "slug": created_slug,
                    "locale": "uk",
                    "page_type": "landing",
                    "category": "migration",
                    "status": "published",
                    "internal_title": "Перенесення з Tilda",
                    "h1": "Безболісне перенесення сайту з Tilda без втрати SEO",
                    "seo_title": "Перенесення сайту з Tilda без втрати позицій | WebMagic",
                    "seo_description": (
                        "Перенесемо сайт із Tilda на власний незалежний движок зі збереженням "
                        "усіх URL, 301-редиректів та позицій у Google."
                    ),
                    "seo_robots": "index,follow",
                    "sitemap_priority": "0.9",
                },
            )
            assert r_pub.status_code == 200

            # Public page populates Redis cache (MISS -> HIT)
            r_pub_miss = await client.get(f"/{created_slug}")
            assert r_pub_miss.status_code == 200
            assert r_pub_miss.headers.get("X-Cache") == "MISS"

            r_pub_hit = await client.get(f"/{created_slug}")
            assert r_pub_hit.status_code == 200
            assert r_pub_hit.headers.get("X-Cache") == "HIT"

            # Look up created block IDs to test invalid update, valid update, and reorder
            async with session_maker() as s:
                res = await s.execute(select(Page).where(Page.id == uuid.UUID(page_id)))
                db_page = res.scalar_one()
                await s.refresh(db_page, ["blocks"])
                ordered = sorted(db_page.blocks, key=lambda b: b.sort_order)
                hero_block_id = str(ordered[0].id)
                faq_block_id = str(ordered[1].id)

            # Invalid block JSON rejected with 422
            r_bad_block = await client.put(
                f"/admin/pages/{page_id}/blocks/{faq_block_id}",
                headers={"HX-Request": "true", "X-CSRF-Token": csrf},
                data={
                    "content_json": json.dumps({"title": "FAQ", "items": []}),
                    "is_visible": "true",
                },
            )
            assert r_bad_block.status_code == 422

            # SPEC-004 AC-2: Reordering blocks immediately invalidates Redis SSR cache
            r_reorder = await client.post(
                f"/admin/pages/{page_id}/blocks/reorder",
                headers={"HX-Request": "true", "X-CSRF-Token": csrf},
                data={"block_ids": f"{faq_block_id},{hero_block_id}"},
            )
            assert r_reorder.status_code == 200

            r_after_reorder = await client.get(f"/{created_slug}")
            assert r_after_reorder.status_code == 200
            assert r_after_reorder.headers.get("X-Cache") == "MISS"

            # SPEC-004 AC-5: Clone page creates draft copy with independent blocks
            r_clone = await client.post(
                f"/admin/pages/{page_id}/clone",
                data={"csrf_token": csrf},
                follow_redirects=False,
            )
            assert r_clone.status_code == 303
            cloned_id = r_clone.headers["location"].rstrip("/").split("/")[-1]
            assert cloned_id != page_id

            async with session_maker() as s:
                cloned_page = await s.get(Page, uuid.UUID(cloned_id))
                assert cloned_page is not None
                assert cloned_page.status == "draft"
                assert cloned_page.slug == cloned_slug
                await s.refresh(cloned_page, ["blocks"])
                assert len(cloned_page.blocks) == 2

            # Media upload -> converts PNG to WebP
            img_buf = io.BytesIO()
            Image.new("RGB", (320, 180), color=(5, 150, 105)).save(img_buf, format="PNG")
            r_upload = await client.post(
                "/admin/media/upload",
                headers={"X-CSRF-Token": csrf},
                files={"file": ("sample.png", img_buf.getvalue(), "image/png")},
            )
            assert r_upload.status_code == 200
            upload_payload = r_upload.json()
            assert upload_payload["width"] == 320
            assert upload_payload["height"] == 180
            assert upload_payload["filename"].endswith(".webp")
            uploaded_filename = upload_payload["filename"]

            # Redirect creation works
            r_redir_add = await client.post(
                "/admin/redirects",
                data={
                    "csrf_token": csrf,
                    "from_path": temp_redir_path,
                    "to_path": f"/{created_slug}",
                    "status_code": "301",
                },
            )
            assert r_redir_add.status_code == 200
            r_redir_hit = await client.get(temp_redir_path, follow_redirects=False)
            assert r_redir_hit.status_code == 301
            assert r_redir_hit.headers["location"] == f"/{created_slug}"

            # Lead status update works
            async with session_maker() as s:
                lead = Lead(
                    source_slug=created_slug,
                    client_name="Іван",
                    contact="@ivan_test",
                )
                s.add(lead)
                await s.commit()
                temp_lead_id = lead.id

            r_lead_patch = await client.patch(
                f"/admin/leads/{temp_lead_id}",
                headers={"X-CSRF-Token": csrf, "Accept": "application/json"},
                data={"status": "contacted"},
            )
            assert r_lead_patch.status_code == 200
            assert r_lead_patch.json()["status"] == "contacted"

            # Logout invalidates session
            r_logout = await client.post(
                "/admin/logout",
                data={"csrf_token": csrf},
                follow_redirects=False,
            )
            assert r_logout.status_code == 303
            r_after_logout = await client.get("/admin/", follow_redirects=False)
            assert r_after_logout.status_code == 303
            assert r_after_logout.headers["location"] == "/admin/login"
    finally:
        await page_cache.invalidate_all_pages()
        await page_cache.close()
        if uploaded_filename:
            target = UPLOADS_DIR / uploaded_filename
            if target.exists():
                target.unlink()
        async with session_maker() as cleanup:
            for slug in (created_slug, cloned_slug):
                obj = (
                    await cleanup.execute(select(Page).where(Page.slug == slug))
                ).scalar_one_or_none()
                if obj is not None:
                    await cleanup.delete(obj)
            redir_obj = (
                await cleanup.execute(select(Redirect).where(Redirect.from_path == temp_redir_path))
            ).scalar_one_or_none()
            if redir_obj is not None:
                await cleanup.delete(redir_obj)
            if temp_lead_id is not None:
                lead_obj = await cleanup.get(Lead, temp_lead_id)
                if lead_obj is not None:
                    await cleanup.delete(lead_obj)
            await cleanup.commit()
        await test_engine.dispose()
