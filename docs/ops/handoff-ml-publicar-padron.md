# Handoff — ML-Publicar padrón (`tb_item` mirror)

**Endpoint:** `GET /api/integraciones/ml-publicar/padron`  
**Permission:** `integrations.ml_publicar_abm_refresh` (same Coolify service user as ABM refresh)  
**Source:** Pricing `tb_item` only — **does not** call SOAP `Item_funGetXMLData`.

## Auth

Same JWT flow as [`handoff-ml-publicar-abm-refresh.md`](./handoff-ml-publicar-abm-refresh.md):

1. Login with the Publicar service user → `access_token`
2. `Authorization: Bearer <access_token>`
3. Grant `integrations.ml_publicar_abm_refresh` if not already granted for ABM refresh

## Query params

| Param | Default | Notes |
|-------|---------|--------|
| `updated_since` | (omit = full page scan) | ISO datetime; rows with watermark **strictly after** this value |
| `page` | `1` | 1-based |
| `page_size` | `500` | Max `1000` |

**Watermark:** `coalesce(item_lastUpdate_byProcess, item_LastUpdate)` exposed as `updated_at`.  
Company filter: `comp_id = 1` only.

## Response

```json
{
  "items": [
    {
      "item_id": 4739,
      "item_code": "010343954151",
      "item_desc": "…",
      "item_disabled": false,
      "item_not4sale": false,
      "stock": null,
      "item_LastUpdate": "2026-01-02T10:00:00",
      "item_lastUpdate_byProcess": "2026-01-02T10:00:00",
      "updated_at": "2026-01-02T10:00:00",
      "raw": { }
    }
  ],
  "page": 1,
  "page_size": 500,
  "total": 1,
  "has_more": false
}
```

### Flags / stock

| Field | Source |
|-------|--------|
| `item_disabled` | `raw.item_disabled` (GBP bool parse; default false) |
| `item_not4sale` | `raw.item_not4Sale` or `raw.item_not4sale` |
| `stock` | `raw.stock` only — **no** `tb_item_storage` join |

`scriptItem` rows in the mirror often omit `stock`. Publicar should treat `stock: null` as “unknown here”; live stock remains ABM refresh / `wsItem_funGetXMLDataById` (not this endpoint).

## Suggested Publicar client loop

1. Persist last max `updated_at` from a successful page set (or omit for cold full sync).
2. `GET .../padron?updated_since=<iso>&page=1&page_size=500`
3. Upsert into `gbp_padron_items` from each item (`item_id`, codes, flags, `raw`, optional stock).
4. While `has_more`, increment `page`.
5. Advance watermark to the max `updated_at` seen (exclusive next `updated_since`).

## Errors / limits

| HTTP | Notes |
|------|--------|
| 401 | re-login |
| 403 | grant permiso |
| 422 | bad `page` / `page_size` |
| 200 | empty `items` + `total: 0` is a valid idle delta |

Rate limit: `60/minute` per client IP.

## Ops

- Depends on Pricing ERP sync keeping `tb_item` fresh (full/incremental scriptItem). Staleness ≈ Pricing sync lag, not a 3h SOAP dump.
- After deploy: no new Alembic revision for this endpoint (reuses existing permiso seed).
