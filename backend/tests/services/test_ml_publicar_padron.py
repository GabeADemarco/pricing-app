"""Unit tests for ml_publicar_padron (tb_item mirror, no SOAP)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.models.tb_item import TBItem
from app.services.ml_publicar_padron import list_padron_page


def _add_item(
    db,
    *,
    item_id: int,
    code: str,
    desc: str = "X",
    last: datetime | None = None,
    by_process: datetime | None = None,
    raw: dict | None = None,
    comp_id: int = 1,
) -> None:
    db.add(
        TBItem(
            comp_id=comp_id,
            item_id=item_id,
            item_code=code,
            item_desc=desc,
            item_LastUpdate=last,
            item_lastUpdate_byProcess=by_process,
            raw=raw or {},
        )
    )
    db.commit()


def test_lists_flags_and_stock_from_raw(db):
    _add_item(
        db,
        item_id=10,
        code="A-10",
        last=datetime(2026, 1, 1, 12, 0, 0),
        raw={
            "item_disabled": "0",
            "item_not4Sale": "1",
            "stock": "12.5",
            "item_code": "A-10",
        },
    )
    page = list_padron_page(db, page=1, page_size=10)
    assert page.total == 1
    item = page.items[0]
    assert item.item_id == 10
    assert item.item_code == "A-10"
    assert item.item_disabled is False
    assert item.item_not4sale is True
    assert item.stock == 12.5
    assert item.updated_at == "2026-01-01T12:00:00"


def test_delta_uses_by_process_over_last_update(db):
    _add_item(
        db,
        item_id=1,
        code="OLD",
        last=datetime(2026, 6, 1),
        by_process=datetime(2026, 1, 1),
    )
    _add_item(
        db,
        item_id=2,
        code="NEW",
        last=datetime(2026, 1, 1),
        by_process=datetime(2026, 6, 15),
    )
    since = datetime(2026, 6, 1, tzinfo=timezone.utc)
    page = list_padron_page(db, updated_since=since, page=1, page_size=50)
    assert [i.item_id for i in page.items] == [2]
    assert page.total == 1


def test_pagination_and_comp_id_filter(db):
    for i in range(1, 6):
        _add_item(
            db,
            item_id=i,
            code=f"C-{i}",
            last=datetime(2026, 1, i),
        )
    _add_item(
        db,
        item_id=99,
        code="OTHER-COMP",
        last=datetime(2026, 1, 1),
        comp_id=2,
    )
    page1 = list_padron_page(db, page=1, page_size=2)
    page2 = list_padron_page(db, page=2, page_size=2)
    assert page1.total == 5
    assert page1.has_more is True
    assert [i.item_id for i in page1.items] == [1, 2]
    assert [i.item_id for i in page2.items] == [3, 4]
    assert page2.has_more is True
    page3 = list_padron_page(db, page=3, page_size=2)
    assert [i.item_id for i in page3.items] == [5]
    assert page3.has_more is False


def test_rejects_bad_page_size(db):
    with pytest.raises(ValueError, match="page_size"):
        list_padron_page(db, page=1, page_size=0)
    with pytest.raises(ValueError, match="page_size"):
        list_padron_page(db, page=1, page_size=1001)
