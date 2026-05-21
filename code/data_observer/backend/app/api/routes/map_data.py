from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings
from app.core.db import get_conn
from app.services.spatial import (
    checked_identifier,
    ensure_postgis,
    ensure_table_exists,
    parse_qualified_table,
)

router = APIRouter()


def _table_columns(conn, table_qualified: str) -> set[str]:
    schema, table = parse_qualified_table(table_qualified)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = %s
              AND table_name = %s
            """,
            (schema, table),
        )
        rows = cur.fetchall()
    return {r[0] for r in rows}


@router.get("/variables")
def get_variables() -> dict:
    return {
        "variables": [
            {"key": "renta_media_hogar", "label": "Renta media por hogar (2023)", "year": 2023},
            {"key": "alqm2_23", "label": "Precio Alquiler EUR/m2 (2023)", "year": 2023},
            {"key": "alqm2_24", "label": "Precio Alquiler EUR/m2 (2024)", "year": 2024},
            {"key": "var_alq_23_24", "label": "Variacion Alquiler 23-24", "year_span": "2023-2024"},
            {"key": "poblacion_total", "label": "Poblacion Total (2023)", "year": 2023},
        ]
    }


@router.get("/sections/{cusec}")
def get_section_data(cusec: str) -> dict:
    settings = get_settings()
    id_col = checked_identifier(settings.census_id_column, "CENSUS_ID_COLUMN")
    data_schema, data_table = parse_qualified_table(settings.census_data_table)

    with get_conn() as conn:
        ensure_table_exists(conn, settings.census_data_table)
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT row_to_json(t)
                FROM (
                    SELECT *
                    FROM {data_schema}.{data_table}
                    WHERE {id_col} = %s
                    LIMIT 1
                ) t;
                """,
                (cusec,),
            )
            row = cur.fetchone()

    if not row or row[0] is None:
        raise HTTPException(status_code=404, detail=f"Section '{cusec}' not found.")
    return {"section": row[0]}


@router.get("/airbnb")
def get_airbnb_points(
    min_lng: float = Query(..., ge=-180, le=180),
    min_lat: float = Query(..., ge=-90, le=90),
    max_lng: float = Query(..., ge=-180, le=180),
    max_lat: float = Query(..., ge=-90, le=90),
    limit: int = Query(1600, ge=100, le=6000),
) -> dict:
    if min_lng >= max_lng or min_lat >= max_lat:
        raise HTTPException(status_code=400, detail="Invalid bbox extents.")

    settings = get_settings()
    airbnb_schema, airbnb_table = parse_qualified_table(settings.airbnb_table)

    with get_conn() as conn:
        ensure_postgis(conn)
        ensure_table_exists(conn, settings.airbnb_table)
        cols = _table_columns(conn, settings.airbnb_table)
        required_cols = {
            "listing_id",
            "price_eur",
            "estimated_revenue_l365",
            "host_listings_count",
            "longitude",
            "latitude",
            "geom",
        }
        if not required_cols.issubset(cols):
            missing = sorted(required_cols - cols)
            raise HTTPException(
                status_code=500,
                detail=f"Missing required columns in {settings.airbnb_table}: {missing}",
            )

        with conn.cursor() as cur:
            cur.execute(
                f"""
                WITH bbox AS (
                    SELECT ST_Transform(ST_MakeEnvelope(%s, %s, %s, %s, 4326), 25830) AS geom
                )
                SELECT
                    json_build_object(
                        'type', 'Feature',
                        'geometry', json_build_object(
                            'type', 'Point',
                            'coordinates', json_build_array(a.longitude, a.latitude)
                        ),
                        'properties', json_build_object(
                            'listing_id', a.listing_id,
                            'price_eur', a.price_eur,
                            'estimated_revenue_l365', a.estimated_revenue_l365,
                            'host_listings_count', a.host_listings_count
                        )
                    )
                FROM {airbnb_schema}.{airbnb_table} a
                CROSS JOIN bbox b
                WHERE a.geom && b.geom
                  AND ST_Intersects(a.geom, b.geom)
                LIMIT %s;
                """,
                (min_lng, min_lat, max_lng, max_lat, limit),
            )
            features = [r[0] for r in cur.fetchall()]

    return {"type": "FeatureCollection", "features": features}
