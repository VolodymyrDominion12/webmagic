import json
import os
import re
import uuid
from typing import Any

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from webmagic.core.config import settings
from webmagic.core.database import get_db
from webmagic.core.redis import page_cache
from webmagic.domain.models import Page
from webmagic.main import create_app
from webmagic.services.ai_draft import (
    AiDraftError,
    AiDraftRequest,
    _build_local_template_payload,
    generate_landing_draft,
    slugify_uk,
)
from webmagic.services.ai_providers import (
    AiProviderError,
    GeminiJsonProvider,
    OpenAiCompatibleProvider,
    extract_json_object,
)
from webmagic.services.pages import resolve_page_blocks
from webmagic.services.seed import seed_database

INTEGRATION_DB_URL = os.getenv("TEST_DATABASE_URL")


def test_slugify_uk_transliteration() -> None:
    assert slugify_uk("Перенесення сайту з Tilda!") == "perenesennya-sajtu-z-tilda"
    assert slugify_uk("  Прискорення OpenCart 3.0  ") == "pryskorennya-opencart-3-0"
    assert slugify_uk("!!!") == "new-landing"


def test_extract_json_object_strips_markdown_fences() -> None:
    raw = '```json\n{"slug": "test-page", "ok": true}\n```'
    assert extract_json_object(raw) == {"slug": "test-page", "ok": True}

    with pytest.raises(AiProviderError):
        extract_json_object("not json")


@pytest.mark.asyncio
async def test_gemini_and_openai_providers_parse_structured_json() -> None:
    sample = {"slug": "ai-chat", "ok": True}

    def gemini_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"content": {"parts": [{"text": f"```json\n{json.dumps(sample)}\n```"}]}}
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(gemini_handler)) as client:
        gem = GeminiJsonProvider(api_key="test-key", model="gemini-2.5-flash", http_client=client)
        assert await gem.generate_json("sys", "usr") == sample

    def openai_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(sample)}}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(openai_handler)) as client:
        oai = OpenAiCompatibleProvider(api_key="test-key", model="gpt-4o-mini", http_client=client)
        assert await oai.generate_json("sys", "usr") == sample


@pytest.mark.asyncio
async def test_gemini_provider_requires_api_key() -> None:
    gem = GeminiJsonProvider(api_key="")
    with pytest.raises(AiProviderError, match="AI_API_KEY"):
        await gem.generate_json("sys", "usr")


def test_local_template_and_seed_landings_validate_strictly() -> None:
    from webmagic.domain.blocks import validate_block_content
    from webmagic.services.ai_draft import GeneratedLandingDraft
    from webmagic.services.seed_landings import get_additional_landings_seed_data

    payload = _build_local_template_payload(
        AiDraftRequest(
            business_pain="Сайт повільно відкривається і втрачає заявки з реклами.",
            target_audience="Власники інтернет-магазинів",
            seo_keywords=["прискорення сайту"],
            price_hint="від 3 000 грн",
            category="dev",
        )
    )
    draft = GeneratedLandingDraft.model_validate(payload)
    assert len(draft.blocks) == 8
    for block in draft.blocks:
        validate_block_content(block.block_type, block.content)

    landings = get_additional_landings_seed_data()
    assert len(landings) == 4
    for spec in landings:
        for b_type, _anchor, content in spec["blocks"]:
            validate_block_content(b_type, content)


@pytest.mark.skipif(
    not INTEGRATION_DB_URL,
    reason="Set TEST_DATABASE_URL to run PostgreSQL Phase 4 integration tests.",
)
@pytest.mark.asyncio
async def test_ai_draft_generation_validation_dedup_and_admin_route() -> None:
    assert INTEGRATION_DB_URL is not None
    test_engine = create_async_engine(INTEGRATION_DB_URL, echo=False)
    session_maker = async_sessionmaker(
        bind=test_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with session_maker() as seed_session:
        await seed_database(seed_session)

    base_slug = f"opencart-speed-{uuid.uuid4().hex[:6]}"
    created_page_ids: list[uuid.UUID] = []

    try:
        # 1. SPEC-006 AC-1 & AC-2: Mocked LLM provider creates draft + auto-attaches about_author_uk
        class FakeGeminiProvider:
            async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
                assert "WebMagic" in system_prompt
                assert "OpenCart" in user_prompt
                return _build_local_template_payload(
                    AiDraftRequest(
                        business_pain="Інтернет-магазин на OpenCart відкривається по 7 секунд.",
                        target_audience="Власники магазинів на OpenCart",
                        seo_keywords=["прискорення OpenCart"],
                        price_hint="від 3 500 грн",
                        category="dev",
                        desired_slug=base_slug,
                    )
                )

        async with session_maker() as db:
            req = AiDraftRequest(
                business_pain="Інтернет-магазин на OpenCart відкривається по 7 секунд.",
                target_audience="Власники магазинів на OpenCart",
                seo_keywords=["прискорення OpenCart"],
                price_hint="від 3 500 грн",
                category="dev",
                desired_slug=base_slug,
            )
            page_1 = await generate_landing_draft(db, req, provider=FakeGeminiProvider())
            created_page_ids.append(page_1.id)

            assert page_1.status == "draft"
            assert page_1.published_at is None
            assert page_1.slug == base_slug

            await db.refresh(page_1, ["blocks"])
            # 8 generated blocks + 1 auto-attached reusable about_author_uk = 9 blocks!
            assert len(page_1.blocks) == 9
            assert any(b.reusable_component_id is not None for b in page_1.blocks)

            # Verify every block resolves cleanly via SPEC-002 BlockRegistry
            for b in page_1.blocks:
                await db.refresh(b, ["reusable_component"])
            resolved = resolve_page_blocks(page_1)
            assert len(resolved) == 9

            # 2. SPEC-006 AC-4: Duplicate slug automatically gets -2 suffix
            page_2 = await generate_landing_draft(db, req, provider=FakeGeminiProvider())
            created_page_ids.append(page_2.id)
            assert page_2.slug == f"{base_slug}-2"
            assert page_2.status == "draft"

            # 3. SPEC-006 AC-3: Malformed LLM output (extra forbidden field) raises AiDraftError
            class BrokenProvider:
                async def generate_json(
                    self, system_prompt: str, user_prompt: str
                ) -> dict[str, Any]:
                    payload = _build_local_template_payload(req)
                    payload["blocks"][0]["content"]["hallucinated_extra_field"] = "bad"
                    return payload

            with pytest.raises(AiDraftError):
                await generate_landing_draft(db, req, provider=BrokenProvider())

        # 4. SPEC-006 AC-5: Admin route requires auth + CSRF and redirects to new draft editor
        app = create_app()

        async def _override_db():
            async with session_maker() as s:
                yield s

        app.dependency_overrides[get_db] = _override_db
        await page_cache.connect()

        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://testserver") as client:
                r_unauth = await client.post("/admin/ai/generate-draft", follow_redirects=False)
                assert r_unauth.status_code == 303

                await client.post(
                    "/admin/login",
                    data={
                        "email": settings.admin_email,
                        "password": settings.admin_password.get_secret_value(),
                    },
                    follow_redirects=False,
                )
                r_form = await client.get("/admin/ai")
                assert r_form.status_code == 200
                csrf_match = re.search(r'name="csrf_token"\s+value="([^"]+)"', r_form.text)
                assert csrf_match is not None
                csrf = csrf_match.group(1)

                slug_3 = f"{base_slug}-ui"
                r_gen = await client.post(
                    "/admin/ai/generate-draft",
                    data={
                        "csrf_token": csrf,
                        "business_pain": "Потрібно інтегрувати Нову Пошту та Monobank на сайт.",
                        "target_audience": "Інтернет-магазини МСБ в Україні",
                        "seo_keywords": "інтеграція Нової Пошти, підключення Monobank",
                        "price_hint": "від 3 000 грн",
                        "category": "ai",
                        "desired_slug": slug_3,
                        "use_local_template": "true",
                    },
                    follow_redirects=False,
                )
                assert r_gen.status_code == 303
                new_id = uuid.UUID(r_gen.headers["location"].rstrip("/").split("/")[-1])
                created_page_ids.append(new_id)

                r_edit = await client.get(f"/admin/pages/{new_id}")
                assert r_edit.status_code == 200
                assert slug_3 in r_edit.text
        finally:
            await page_cache.close()
    finally:
        async with session_maker() as cleanup:
            for pid in created_page_ids:
                obj = (
                    await cleanup.execute(select(Page).where(Page.id == pid))
                ).scalar_one_or_none()
                if obj is not None:
                    await cleanup.delete(obj)
            await cleanup.commit()
        await test_engine.dispose()
