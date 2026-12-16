import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from webmagic.core.redis import page_cache
from webmagic.core.security import verify_password
from webmagic.domain.block_defaults import get_default_block_content
from webmagic.domain.blocks import get_block_definition, validate_block_content
from webmagic.domain.models import (
    AdminUser,
    Lead,
    LeadActivity,
    Page,
    PageBlock,
    Redirect,
    ReusableComponent,
)
from webmagic.domain.schemas import PageCreateSchema
from webmagic.services.pages import resolve_page_blocks

VALID_LEAD_STATUSES = {"new", "contacted", "in_progress", "won", "lost", "spam"}
LEAD_STATUS_LABELS = {
    "new": "Новий",
    "contacted": "На зв'язку",
    "in_progress": "В роботі",
    "won": "Успішно",
    "lost": "Втрачено",
    "spam": "Спам",
}
LEADS_PAGE_SIZE = 25
LEAD_NOTE_MAX_LENGTH = 2000
LEAD_SEARCH_MAX_TERMS = 5


class AdminServiceError(ValueError):
    """Domain-level error shown directly in the admin interface."""


@dataclass(frozen=True)
class SeoCheckItem:
    label: str
    passed: bool
    hint: str


@dataclass(frozen=True)
class DashboardStats:
    total_pages: int
    published_pages: int
    draft_pages: int
    total_leads: int
    new_leads: int
    in_progress_leads: int
    won_leads: int
    reusable_components: int
    active_redirects: int


@dataclass(frozen=True)
class LeadPage:
    items: list[Lead]
    total: int
    page: int
    page_size: int
    pages: int


async def authenticate_admin(
    db: AsyncSession,
    email: str,
    plain_password: str,
) -> AdminUser | None:
    stmt = select(AdminUser).where(
        AdminUser.email == email.strip().lower(),
        AdminUser.is_active.is_(True),
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        return None
    if not verify_password(user.password_hash, plain_password):
        return None
    return user


async def get_dashboard_stats(db: AsyncSession) -> DashboardStats:
    total_pages = int((await db.execute(select(func.count(Page.id)))).scalar_one())
    published_pages = int(
        (
            await db.execute(select(func.count(Page.id)).where(Page.status == "published"))
        ).scalar_one()
    )
    draft_pages = int(
        (await db.execute(select(func.count(Page.id)).where(Page.status == "draft"))).scalar_one()
    )
    lead_counts: dict[str, int] = {
        str(status): int(count)
        for status, count in (
            await db.execute(select(Lead.status, func.count(Lead.id)).group_by(Lead.status))
        ).all()
    }
    components = int((await db.execute(select(func.count(ReusableComponent.id)))).scalar_one())
    redirects = int(
        (
            await db.execute(select(func.count(Redirect.id)).where(Redirect.is_active.is_(True)))
        ).scalar_one()
    )
    return DashboardStats(
        total_pages=total_pages,
        published_pages=published_pages,
        draft_pages=draft_pages,
        total_leads=sum(lead_counts.values()),
        new_leads=lead_counts.get("new", 0),
        in_progress_leads=lead_counts.get("contacted", 0) + lead_counts.get("in_progress", 0),
        won_leads=lead_counts.get("won", 0),
        reusable_components=components,
        active_redirects=redirects,
    )


async def list_all_pages(db: AsyncSession) -> list[Page]:
    stmt = (
        select(Page)
        .options(selectinload(Page.blocks))
        .order_by(Page.updated_at.desc(), Page.slug.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_page_with_blocks(db: AsyncSession, page_id: uuid.UUID) -> Page | None:
    stmt = (
        select(Page)
        .where(Page.id == page_id)
        .options(selectinload(Page.blocks).selectinload(PageBlock.reusable_component))
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_page(db: AsyncSession, data: PageCreateSchema) -> Page:
    existing = (
        await db.execute(select(Page).where(Page.locale == data.locale, Page.slug == data.slug))
    ).scalar_one_or_none()
    if existing is not None:
        raise AdminServiceError(
            f"Сторінка зі slug '{data.slug}' для мови '{data.locale}' уже існує."
        )

    page = Page(
        slug=data.slug,
        locale=data.locale,
        page_type=data.page_type,
        category=data.category,
        status=data.status,
        internal_title=data.internal_title,
        h1=data.h1,
        seo_title=data.seo_title,
        seo_description=data.seo_description,
        seo_robots=data.seo_robots,
        canonical_url=data.canonical_url,
        og_image_url=data.og_image_url,
        schema_service_json=data.schema_service_json,
        sitemap_priority=data.sitemap_priority,
        published_at=datetime.now(UTC) if data.status == "published" else None,
    )
    db.add(page)
    await db.commit()
    await db.refresh(page)
    await page_cache.invalidate_page(page.locale, page.slug)
    return page


async def update_page(db: AsyncSession, page: Page, data: PageCreateSchema) -> Page:
    old_locale = page.locale
    old_slug = page.slug

    if old_locale != data.locale or old_slug != data.slug:
        conflict = (
            await db.execute(
                select(Page).where(
                    Page.locale == data.locale,
                    Page.slug == data.slug,
                    Page.id != page.id,
                )
            )
        ).scalar_one_or_none()
        if conflict is not None:
            raise AdminServiceError(
                f"Сторінка зі slug '{data.slug}' для мови '{data.locale}' уже існує."
            )

    page.slug = data.slug
    page.locale = data.locale
    page.page_type = data.page_type
    page.category = data.category
    page.status = data.status
    page.internal_title = data.internal_title
    page.h1 = data.h1
    page.seo_title = data.seo_title
    page.seo_description = data.seo_description
    page.seo_robots = data.seo_robots
    page.canonical_url = data.canonical_url
    page.og_image_url = data.og_image_url
    page.schema_service_json = data.schema_service_json
    page.sitemap_priority = data.sitemap_priority
    if data.status == "published" and page.published_at is None:
        page.published_at = datetime.now(UTC)

    await db.commit()
    await db.refresh(page)
    await page_cache.invalidate_page(old_locale, old_slug)
    await page_cache.invalidate_page(page.locale, page.slug)
    return page


async def delete_page(db: AsyncSession, page: Page) -> None:
    locale, slug = page.locale, page.slug
    await db.delete(page)
    await db.commit()
    await page_cache.invalidate_page(locale, slug)


async def clone_page(db: AsyncSession, source_page: Page) -> Page:
    base_slug = f"{source_page.slug or 'home'}-copy"
    candidate_slug = base_slug
    suffix = 2
    while (
        await db.execute(
            select(Page.id).where(
                Page.locale == source_page.locale,
                Page.slug == candidate_slug,
            )
        )
    ).scalar_one_or_none() is not None:
        candidate_slug = f"{base_slug}-{suffix}"
        suffix += 1

    cloned = Page(
        slug=candidate_slug,
        locale=source_page.locale,
        page_type="landing" if source_page.page_type == "home" else source_page.page_type,
        category=source_page.category,
        status="draft",
        internal_title=f"{source_page.internal_title} (копія)",
        h1=source_page.h1,
        seo_title=source_page.seo_title,
        seo_description=source_page.seo_description,
        seo_robots=source_page.seo_robots,
        canonical_url=None,
        og_image_url=source_page.og_image_url,
        schema_service_json=dict(source_page.schema_service_json)
        if source_page.schema_service_json
        else None,
        sitemap_priority=Decimal(source_page.sitemap_priority),
        published_at=None,
    )
    db.add(cloned)
    await db.flush()

    ordered = sorted(source_page.blocks, key=lambda b: b.sort_order)
    for idx, block in enumerate(ordered):
        db.add(
            PageBlock(
                page_id=cloned.id,
                block_type=block.block_type,
                reusable_component_id=block.reusable_component_id,
                anchor_id=block.anchor_id,
                sort_order=idx,
                is_visible=block.is_visible,
                content_json=dict(block.content_json),
            )
        )

    await db.commit()
    await db.refresh(cloned)
    return cloned


async def add_block_to_page(
    db: AsyncSession,
    page: Page,
    block_type: str,
    reusable_component_id: uuid.UUID | None = None,
    anchor_id: str | None = None,
) -> PageBlock:
    if reusable_component_id is not None:
        comp = await db.get(ReusableComponent, reusable_component_id)
        if comp is None:
            raise AdminServiceError("Обраний перевикористовуваний компонент не знайдено.")
        resolved_type = comp.block_type
        content: dict[str, Any] = {}
    else:
        get_block_definition(block_type)
        resolved_type = block_type
        content = get_default_block_content(block_type)
        validate_block_content(block_type, content)

    next_order = (max((b.sort_order for b in page.blocks), default=-1) + 1) if page.blocks else 0
    block = PageBlock(
        page_id=page.id,
        block_type=resolved_type,
        reusable_component_id=reusable_component_id,
        anchor_id=anchor_id.strip() if anchor_id and anchor_id.strip() else None,
        sort_order=next_order,
        is_visible=True,
        content_json=content,
    )
    db.add(block)
    await db.commit()
    await db.refresh(block)
    await page_cache.invalidate_page(page.locale, page.slug)
    return block


async def update_block(
    db: AsyncSession,
    page: Page,
    block: PageBlock,
    content_json: dict[str, Any] | None,
    anchor_id: str | None,
    is_visible: bool,
    reusable_component_id: uuid.UUID | None = None,
) -> PageBlock:
    if reusable_component_id is not None:
        comp = await db.get(ReusableComponent, reusable_component_id)
        if comp is None:
            raise AdminServiceError("Перевикористовуваний компонент не знайдено.")
        block.reusable_component_id = comp.id
        block.block_type = comp.block_type
        block.content_json = {}
    else:
        if content_json is None:
            raise AdminServiceError("Потрібно передати валідний JSON контенту блоку.")
        validated = validate_block_content(block.block_type, content_json)
        block.reusable_component_id = None
        block.content_json = validated.model_dump()

    block.anchor_id = anchor_id.strip() if anchor_id and anchor_id.strip() else None
    block.is_visible = is_visible
    await db.commit()
    await db.refresh(block)
    await page_cache.invalidate_page(page.locale, page.slug)
    return block


async def delete_block(db: AsyncSession, page: Page, block: PageBlock) -> None:
    await db.delete(block)
    await db.flush()
    remaining = sorted((b for b in page.blocks if b.id != block.id), key=lambda b: b.sort_order)
    for idx, item in enumerate(remaining):
        item.sort_order = idx
    await db.commit()
    await page_cache.invalidate_page(page.locale, page.slug)


async def reorder_blocks(
    db: AsyncSession,
    page: Page,
    ordered_block_ids: list[uuid.UUID],
) -> None:
    by_id = {b.id: b for b in page.blocks}
    if set(ordered_block_ids) != set(by_id.keys()):
        raise AdminServiceError("Список блоків для перевпорядкування не відповідає сторінці.")

    for idx, block_id in enumerate(ordered_block_ids):
        by_id[block_id].sort_order = idx
    await db.commit()
    await page_cache.invalidate_page(page.locale, page.slug)


async def move_block(
    db: AsyncSession,
    page: Page,
    block_id: uuid.UUID,
    direction: str,
) -> None:
    ordered = sorted(page.blocks, key=lambda b: b.sort_order)
    ids = [b.id for b in ordered]
    if block_id not in ids:
        raise AdminServiceError("Блок не знайдено на сторінці.")
    idx = ids.index(block_id)
    if direction == "up" and idx > 0:
        ids[idx - 1], ids[idx] = ids[idx], ids[idx - 1]
    elif direction == "down" and idx < len(ids) - 1:
        ids[idx + 1], ids[idx] = ids[idx], ids[idx + 1]
    await reorder_blocks(db, page, ids)


def evaluate_seo_checklist(page: Page) -> list[SeoCheckItem]:
    resolved = resolve_page_blocks(page)
    block_types = [b.block_type for b in resolved]

    title_len = len(page.seo_title.strip())
    desc_len = len(page.seo_description.strip())

    return [
        SeoCheckItem(
            label=f"Довжина <title>: {title_len} символів",
            passed=35 <= title_len <= 68,
            hint="Оптимально 40–65 символів для чіткого відображення у видачі Google.",
        ),
        SeoCheckItem(
            label=f"Довжина meta description: {desc_len} символів",
            passed=100 <= desc_len <= 170,
            hint="Оптимально 110–160 символів із ключовою вигодою.",
        ),
        SeoCheckItem(
            label="Наявний блок Hero (єдиний H1)",
            passed="hero" in block_types and bool(page.h1.strip()),
            hint="Блок hero гарантує коректний єдиний <h1> та перший екран.",
        ),
        SeoCheckItem(
            label="Наявний видимий FAQ-блок (Schema.org FAQPage)",
            passed="faq" in block_types,
            hint="Додає розширений сніпет FAQPage у JSON-LD.",
        ),
        SeoCheckItem(
            label="Є конверсійний блок (CTA-форма або URL-чекер)",
            passed=("cta_form" in block_types or "url_checker" in block_types),
            hint="Кожен лендінг має давати зрозумілий наступний крок.",
        ),
        SeoCheckItem(
            label=f"Індексація: {page.seo_robots} / статус {page.status}",
            passed=page.status == "published" and "noindex" not in page.seo_robots.lower(),
            hint="Для потрапляння в sitemap.xml потрібен статус published без noindex.",
        ),
    ]


# --- Reusable Components ---


async def list_reusable_components(db: AsyncSession) -> list[ReusableComponent]:
    stmt = select(ReusableComponent).order_by(ReusableComponent.key.asc())
    return list((await db.execute(stmt)).scalars().all())


async def upsert_reusable_component(
    db: AsyncSession,
    key: str,
    title: str,
    block_type: str,
    content_json: dict[str, Any],
    component_id: uuid.UUID | None = None,
) -> ReusableComponent:
    clean_key = key.strip().lower()
    if not clean_key:
        raise AdminServiceError("Ключ компонента не може бути порожнім.")
    validated = validate_block_content(block_type, content_json)

    if component_id is not None:
        comp = await db.get(ReusableComponent, component_id)
        if comp is None:
            raise AdminServiceError("Компонент не знайдено.")
        comp.key = clean_key
        comp.title = title.strip()
        comp.block_type = block_type
        comp.content_json = validated.model_dump()
    else:
        existing = (
            await db.execute(select(ReusableComponent).where(ReusableComponent.key == clean_key))
        ).scalar_one_or_none()
        if existing is not None:
            raise AdminServiceError(f"Компонент із ключем '{clean_key}' уже існує.")
        comp = ReusableComponent(
            key=clean_key,
            title=title.strip(),
            block_type=block_type,
            content_json=validated.model_dump(),
        )
        db.add(comp)

    await db.commit()
    await db.refresh(comp)

    # Invalidate cache for every page referencing this reusable component (SPEC-001 invariant)
    ref_pages_stmt = (
        select(Page.locale, Page.slug)
        .join(PageBlock, PageBlock.page_id == Page.id)
        .where(PageBlock.reusable_component_id == comp.id)
        .distinct()
    )
    for locale, slug in (await db.execute(ref_pages_stmt)).all():
        await page_cache.invalidate_page(locale, slug)

    return comp


# --- Redirects ---


async def list_redirects(db: AsyncSession) -> list[Redirect]:
    stmt = select(Redirect).order_by(Redirect.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())


async def create_redirect(
    db: AsyncSession,
    from_path: str,
    to_path: str,
    status_code: int = 301,
) -> Redirect:
    clean_from = "/" + from_path.strip().lstrip("/")
    clean_to = to_path.strip()
    if not clean_to.startswith("/") and not clean_to.startswith("http"):
        clean_to = "/" + clean_to
    if status_code not in (301, 308):
        raise AdminServiceError("Дозволені лише статус-коди 301 або 308.")
    if clean_from == clean_to:
        raise AdminServiceError("Шлях джерела і призначення не можуть збігатися.")

    exists = (
        await db.execute(select(Redirect).where(Redirect.from_path == clean_from))
    ).scalar_one_or_none()
    if exists is not None:
        raise AdminServiceError(f"Редирект для '{clean_from}' уже існує.")

    redir = Redirect(
        from_path=clean_from,
        to_path=clean_to,
        status_code=status_code,
        is_active=True,
    )
    db.add(redir)
    await db.commit()
    await db.refresh(redir)
    return redir


async def delete_redirect(db: AsyncSession, redirect_id: uuid.UUID) -> None:
    redir = await db.get(Redirect, redirect_id)
    if redir is not None:
        await db.delete(redir)
        await db.commit()


# --- Leads ---


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _lead_conditions(status_filter: str | None, search: str | None) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if status_filter and status_filter in VALID_LEAD_STATUSES:
        conditions.append(Lead.status == status_filter)

    terms = (search or "").strip().split()[:LEAD_SEARCH_MAX_TERMS]
    for term in terms:
        pattern = f"%{_escape_like(term)}%"
        conditions.append(
            or_(
                Lead.client_name.ilike(pattern, escape="\\"),
                Lead.contact.ilike(pattern, escape="\\"),
                Lead.site_url.ilike(pattern, escape="\\"),
                Lead.source_slug.ilike(pattern, escape="\\"),
                Lead.problem_description.ilike(pattern, escape="\\"),
                Lead.selected_package.ilike(pattern, escape="\\"),
            )
        )
    return conditions


async def list_leads(
    db: AsyncSession,
    status_filter: str | None = None,
    search: str | None = None,
) -> list[Lead]:
    stmt = (
        select(Lead)
        .options(selectinload(Lead.audit_run))
        .order_by(Lead.created_at.desc(), Lead.id.desc())
    )
    conditions = _lead_conditions(status_filter, search)
    if conditions:
        stmt = stmt.where(*conditions)
    return list((await db.execute(stmt)).scalars().all())


async def list_leads_page(
    db: AsyncSession,
    status_filter: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = LEADS_PAGE_SIZE,
) -> LeadPage:
    conditions = _lead_conditions(status_filter, search)

    count_stmt = select(func.count(Lead.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)
    total = int((await db.execute(count_stmt)).scalar_one())

    pages = max(1, (total + page_size - 1) // page_size)
    stmt = (
        select(Lead)
        .options(selectinload(Lead.audit_run))
        .order_by(Lead.created_at.desc(), Lead.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    if conditions:
        stmt = stmt.where(*conditions)
    items = list((await db.execute(stmt)).scalars().all())
    return LeadPage(items=items, total=total, page=page, page_size=page_size, pages=pages)


async def get_lead_with_details(db: AsyncSession, lead_id: uuid.UUID) -> Lead | None:
    stmt = (
        select(Lead)
        .where(Lead.id == lead_id)
        .options(selectinload(Lead.activities), selectinload(Lead.audit_run))
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def add_lead_note(
    db: AsyncSession,
    lead_id: uuid.UUID,
    body: str,
    author_email: str | None,
) -> LeadActivity:
    text = body.strip()
    if not text:
        raise AdminServiceError("Нотатка не може бути порожньою.")
    if len(text) > LEAD_NOTE_MAX_LENGTH:
        raise AdminServiceError(f"Нотатка задовга: максимум {LEAD_NOTE_MAX_LENGTH} символів.")
    lead = await db.get(Lead, lead_id)
    if lead is None:
        raise AdminServiceError("Лід не знайдено.")

    activity = LeadActivity(
        lead_id=lead.id,
        kind="note",
        body=text,
        author_email=author_email,
    )
    db.add(activity)
    await db.commit()
    await db.refresh(activity)
    return activity


async def update_lead_status(
    db: AsyncSession,
    lead_id: uuid.UUID,
    new_status: str,
    author_email: str | None = None,
) -> Lead:
    if new_status not in VALID_LEAD_STATUSES:
        raise AdminServiceError(f"Невідомий статус ліда: {new_status!r}")
    lead = await db.get(Lead, lead_id)
    if lead is None:
        raise AdminServiceError("Лід не знайдено.")
    old_status = lead.status
    if old_status != new_status:
        lead.status = new_status
        db.add(
            LeadActivity(
                lead_id=lead.id,
                kind="status_change",
                old_status=old_status,
                new_status=new_status,
                author_email=author_email,
            )
        )
    await db.commit()
    await db.refresh(lead)
    return lead
