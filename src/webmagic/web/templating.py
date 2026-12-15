import json
from pathlib import Path
from typing import Any

from fastapi.templating import Jinja2Templates

from webmagic.core.config import settings

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
UPLOADS_DIR = STATIC_DIR / "uploads"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def _tojson_pretty(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


templates.env.filters["tojson_pretty"] = _tojson_pretty
templates.env.globals["analytics"] = {
    "provider": settings.analytics_provider if settings.analytics_id else "",
    "id": settings.analytics_id,
}
