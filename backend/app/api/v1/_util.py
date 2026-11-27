from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from typing import Any

from fastapi import Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFound, ValidationFailed


class PageParams(BaseModel):
    page: int
    page_size: int
    sort: str | None


def page_params(page: int = Query(1, ge=1, le=100000), page_size: int = Query(25, ge=1, le=200),
                sort: str | None = Query(None, max_length=40, pattern=r"^-?[a-z_]+$")) -> PageParams:
    return PageParams(page=page, page_size=page_size, sort=sort)


def apply_sort(stmt: Select, model, sort: str | None, allowed: set[str], default) -> Select:
    if sort:
        desc = sort.startswith("-")
        name = sort.lstrip("-")
        if name not in allowed:
            raise ValidationFailed(f"Cannot sort by '{name}'")
        col = getattr(model, name)
        return stmt.order_by(col.desc().nulls_last() if desc else col.asc().nulls_last(), model.id)
    return stmt.order_by(default, model.id)


def paginate(db: Session, stmt: Select, p: PageParams, transform=None) -> dict:
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.limit(p.page_size).offset((p.page - 1) * p.page_size)).scalars().all()
    items = [transform(r) for r in rows] if transform else rows
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


def get_or_404(db: Session, model, id_: Any, what: str):
    obj = db.get(model, id_)
    if obj is None:
        raise NotFound(what)
    return obj


def like(q: str) -> str:
    """Escape LIKE wildcards in user input."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _csv_safe(v: Any) -> Any:
    # Prevent CSV/formula injection when opened in spreadsheet software.
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return "" if v is None else v


def csv_response(filename: str, header: list[str], rows: Iterable[list[Any]]) -> StreamingResponse:
    def gen():
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(header)
        yield buf.getvalue()
        for r in rows:
            buf.seek(0)
            buf.truncate()
            w.writerow([_csv_safe(v) for v in r])
            yield buf.getvalue()

    return StreamingResponse(gen(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def xlsx_response(filename: str, header: list[str], rows: Iterable[list[Any]]) -> StreamingResponse:
    from openpyxl import Workbook

    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Report")
    ws.append(header)
    for r in rows:
        ws.append([_csv_safe(v) if isinstance(v, str) else (str(v) if v is not None and not isinstance(v, (int, float)) else v) for v in r])
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(out, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})
