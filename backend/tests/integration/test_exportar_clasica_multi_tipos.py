"""exportar-clasica: multi-select tipos → one sheet each; MLA Web+PVP dedupe."""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook

from app.api.endpoints import productos_export as export_mod
from app.models.mercadolibre_item_publicado import MercadoLibreItemPublicado
from app.models.producto import ProductoERP, ProductoPricing
from tests.costo_si_lista import costo_si_lista  # noqa: F401

pytestmark = pytest.mark.usefixtures("costo_si_lista")


def _current_user() -> SimpleNamespace:
    return SimpleNamespace(id=1)


def _call_clasica(db, **kwargs):
    kwargs.setdefault("porcentaje_adicional", 0)
    kwargs.setdefault("tipo_cuotas", "clasica")
    kwargs.setdefault("currency_id", 1)
    kwargs.setdefault("offset_dolar", 0)
    kwargs.setdefault("redondear", True)
    kwargs.setdefault("tiendas_oficiales", None)
    with patch("app.services.permisos_service.verificar_permiso", return_value=True):
        return export_mod.exportar_clasica(db=db, current_user=_current_user(), **kwargs)


def _response_bytes(response) -> bytes:
    body = getattr(response, "body", None)
    if body:
        return body
    import asyncio

    async def _collect() -> bytes:
        chunks = []
        async for chunk in response.body_iterator:
            chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode())
        return b"".join(chunks)

    return asyncio.run(_collect())


def _seed_product_with_dual_prli_mla(db) -> None:
    """One product, same MLA on Web clasica (prli 4) and PVP (prli 12) — the historical dup."""
    now = datetime.now(UTC)
    db.add(
        ProductoERP(
            item_id=10,
            codigo="EAN-DUP",
            descripcion="Dup MLA",
            marca="MARCA",
            activo=True,
            stock=1,
            costo=50.0,
            fecha_sync=now,
        )
    )
    db.add(
        ProductoPricing(
            item_id=10,
            precio_lista_ml=1000.0,
            precio_3_cuotas=1100.0,
            precio_pvp=2000.0,
            markup_calculado=10.0,
        )
    )
    db.add(
        MercadoLibreItemPublicado(
            mlp_id=101,
            item_id=10,
            mlp_publicationID="MLA-SAME",
            prli_id=4,
            optval_statusId=2,
        )
    )
    db.add(
        MercadoLibreItemPublicado(
            mlp_id=102,
            item_id=10,
            mlp_publicationID="MLA-SAME",
            prli_id=12,
            optval_statusId=2,
        )
    )
    db.commit()


class TestExportarClasicaMlaDedupe:
    def test_same_mla_on_web_and_pvp_prli_appears_once(self, db) -> None:
        _seed_product_with_dual_prli_mla(db)
        response = _call_clasica(db, tipo_cuotas="clasica", redondear=False)
        wb = load_workbook(BytesIO(_response_bytes(response)))
        ws = wb["Clasica"]
        assert [c.value for c in ws[1]] == ["EAN", "MLA", "Monto"]
        data_rows = list(ws.iter_rows(min_row=2, values_only=True))
        mla_cells = [row[1] for row in data_rows if row[1]]
        assert mla_cells.count("MLA-SAME") == 1
        assert len(mla_cells) == 1


class TestExportarClasicaMultiHojas:
    def test_csv_tipos_creates_one_sheet_each_in_fixed_order(self, db) -> None:
        _seed_product_with_dual_prli_mla(db)
        response = _call_clasica(db, tipo_cuotas="6,clasica,3", redondear=False)
        wb = load_workbook(BytesIO(_response_bytes(response)))
        assert wb.sheetnames == ["Clasica", "3 cuotas", "6 cuotas"]

    def test_rejects_mixed_clasica_and_pvp(self, db) -> None:
        with pytest.raises(HTTPException) as exc:
            _call_clasica(db, tipo_cuotas="clasica,pvp")
        assert exc.value.status_code == 400
