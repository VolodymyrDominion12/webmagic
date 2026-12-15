from types import SimpleNamespace

from webmagic.services.telegram import format_lead_telegram_message
from webmagic.web.templating import templates

SEO = SimpleNamespace(
    locale="uk",
    og_locale="uk_UA",
    title="WebMagic",
    description="Desc",
    robots="index,follow",
    canonical_url="https://webmagic.tech/",
    og_image_url="https://webmagic.tech/static/images/og-default.svg",
    hreflang_links=[],
    json_ld_raw="{}",
)


def _lead(**overrides: object) -> SimpleNamespace:
    data: dict[str, object] = {
        "client_name": "Андрій",
        "contact": "@andrii",
        "contact_channel": "telegram",
        "source_slug": "likuvannya-sajtiv-vid-virusiv",
        "selected_package": None,
        "site_url": None,
        "problem_description": None,
        "utm_json": {},
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_telegram_message_shows_entry_cta_separately_from_utm() -> None:
    lead = _lead(utm_json={"utm_source": "google", "entry_cta": "comparison · <b>Оцінка</b>"})
    message = format_lead_telegram_message(lead)  # type: ignore[arg-type]

    assert "<b>Кнопка:</b> comparison · &lt;b&gt;Оцінка&lt;/b&gt;" in message
    assert "utm_source=google" in message
    assert "entry_cta=" not in message


def _render_base(analytics: dict[str, str]) -> str:
    template = templates.env.get_template("404.html")
    return template.render(
        seo=SEO,
        site_name="WebMagic",
        contact_telegram_url="https://t.me/webmagic_tech",
        contact_email="hello@webmagic.tech",
        analytics=analytics,
    )


def test_no_analytics_script_by_default() -> None:
    html = _render_base({"provider": "", "id": ""})
    assert "googletagmanager" not in html
    assert "plausible.io" not in html
    assert 'classList.add("js")' in html


def test_ga4_snippet_rendered_when_configured() -> None:
    html = _render_base({"provider": "ga4", "id": "G-TEST123"})
    assert "https://www.googletagmanager.com/gtag/js?id=G-TEST123" in html
    assert 'gtag("config", "G-TEST123")' in html


def test_plausible_snippet_rendered_when_configured() -> None:
    html = _render_base({"provider": "plausible", "id": "webmagic.tech"})
    assert 'data-domain="webmagic.tech"' in html
    assert "plausible.io/js/script.js" in html


def test_lead_form_has_entry_cta_field() -> None:
    from webmagic.domain.blocks import BLOCK_REGISTRY, validate_block_content

    content = validate_block_content("cta_form", {"title": "Заявка", "submit_text": "Надіслати"})
    html = templates.env.get_template(BLOCK_REGISTRY["cta_form"].template_path).render(
        content=content, anchor_id="cta-form"
    )
    assert 'name="entry_cta"' in html
