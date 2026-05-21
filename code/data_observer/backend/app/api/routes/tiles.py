from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.core.config import get_settings
from app.core.db import get_conn
from app.services.spatial import (
    checked_identifier,
    ensure_postgis,
    ensure_table_exists,
    parse_qualified_table,
)

router = APIRouter()

ALLOWED_VARIABLES = {
    "renta_media_hogar",
    "alqm2_23",
    "alqm2_24",
    "var_alq_23_24",
    "poblacion_total",
    "total_viviendas",
    "viviendas_principales",
    "viviendas_no_principales",
}


@router.get("/tiles/{z}/{x}/{y}.pbf")
def get_vector_tile(
    z: int,
    x: int,
    y: int,
    variable: str = Query(default="renta_media_hogar"),
) -> Response:
    if variable not in ALLOWED_VARIABLES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported variable '{variable}'. Allowed: {sorted(ALLOWED_VARIABLES)}",
        )

    settings = get_settings()
    ensure_var = checked_identifier(variable, "variable")
    geom_col = checked_identifier(settings.census_geom_column, "CENSUS_GEOM_COLUMN")
    id_col = checked_identifier(settings.census_id_column, "CENSUS_ID_COLUMN")
    geom_schema, geom_table = parse_qualified_table(settings.census_geom_table)
    data_schema, data_table = parse_qualified_table(settings.census_data_table)
    tolerance = 0.0
    if z <= 6:
        tolerance = 180.0
    elif z <= 8:
        tolerance = 80.0
    elif z <= 10:
        tolerance = 25.0
    elif z <= 12:
        tolerance = 8.0

    if ensure_var == "var_alq_23_24":
        value_expr = "COALESCE(d.alqm2_24, 0) - COALESCE(d.alqm2_23, 0)"
    else:
        value_expr = f"d.{ensure_var}"

    with get_conn() as conn:
        ensure_postgis(conn)
        ensure_table_exists(conn, settings.census_geom_table)
        ensure_table_exists(conn, settings.census_data_table)

        sql = f"""
            WITH bounds AS (
                SELECT ST_TileEnvelope(%s, %s, %s) AS geom_3857
            ),
            src AS (
                SELECT
                    g.{id_col} AS cusec,
                    {value_expr} AS {ensure_var},
                    ST_AsMVTGeom(
                        ST_Transform(
                            CASE
                                WHEN %s::double precision > 0
                                THEN ST_SimplifyPreserveTopology(g.{geom_col}, %s::double precision)
                                ELSE g.{geom_col}
                            END,
                            3857
                        ),
                        bounds.geom_3857,
                        4096,
                        32,
                        true
                    ) AS geom
                FROM {geom_schema}.{geom_table} g
                JOIN {data_schema}.{data_table} d
                  ON d.{id_col} = g.{id_col}
                CROSS JOIN bounds
                WHERE ST_Intersects(ST_Transform(g.{geom_col}, 3857), bounds.geom_3857)
            )
            SELECT ST_AsMVT(src, 'sections', 4096, 'geom')
            FROM src;
        """
        with conn.cursor() as cur:
            cur.execute(sql, (z, x, y, tolerance, tolerance))
            tile = cur.fetchone()[0]

    if tile is None:
        tile = b""

    return Response(
        content=tile,
        media_type="application/vnd.mapbox-vector-tile",
        headers={
            "Cache-Control": "public, max-age=180",
            "X-Selected-Variable": ensure_var,
        },
    )
