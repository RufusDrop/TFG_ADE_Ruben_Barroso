from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.core.db import get_conn
from app.services.spatial import (
    checked_identifier,
    ensure_postgis,
    ensure_table_exists,
    parse_qualified_table,
)

router = APIRouter()


class RadiusRequest(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    radius_meters: float = Field(..., gt=0, le=20000)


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


@router.post("/analysis/radius")
def analyze_radius(payload: RadiusRequest) -> dict:
    settings = get_settings()
    geom_col = checked_identifier(settings.census_geom_column, "CENSUS_GEOM_COLUMN")
    id_col = checked_identifier(settings.census_id_column, "CENSUS_ID_COLUMN")
    geom_schema, geom_table = parse_qualified_table(settings.census_geom_table)
    data_schema, data_table = parse_qualified_table(settings.census_data_table)
    airbnb_schema, airbnb_table = parse_qualified_table(settings.airbnb_table)

    with get_conn() as conn:
        ensure_postgis(conn)
        ensure_table_exists(conn, settings.census_geom_table)
        ensure_table_exists(conn, settings.census_data_table)
        ensure_table_exists(conn, settings.airbnb_table)

        data_cols = _table_columns(conn, settings.census_data_table)
        airbnb_cols = _table_columns(conn, settings.airbnb_table)

        required_data = {"poblacion_total", "total_viviendas", "alqm2_23", "alqm2_24", "renta_media_hogar"}
        if not required_data.issubset(data_cols):
            missing = sorted(required_data - data_cols)
            raise HTTPException(
                status_code=500,
                detail=f"Missing required columns in {settings.census_data_table}: {missing}",
            )

        vac_col = "t19_2" if "t19_2" in data_cols else "viviendas_no_principales"
        if vac_col not in data_cols:
            raise HTTPException(
                status_code=500,
                detail=(
                    f"Missing vacancy column in {settings.census_data_table}. "
                    "Need t19_2 or viviendas_no_principales."
                ),
            )

        if "estimated_revenue_l365" not in airbnb_cols:
            raise HTTPException(
                status_code=500,
                detail=f"Missing estimated_revenue_l365 in {settings.airbnb_table}.",
            )

        median_surface = max(settings.median_surface_m2, 1.0)

        sql = f"""
            WITH circle AS (
                SELECT ST_Buffer(
                    ST_Transform(ST_SetSRID(ST_Point(%s, %s), 4326), 25830),
                    %s
                ) AS geom
            ),
            sections AS (
                SELECT
                    g.{id_col} AS cusec,
                    d.poblacion_total,
                    d.total_viviendas,
                    d.{vac_col} AS viviendas_vacias,
                    d.renta_media_hogar,
                    d.alqm2_23,
                    d.alqm2_24,
                    ST_Area(g.{geom_col}) AS section_area,
                    ST_Area(ST_Intersection(g.{geom_col}, c.geom)) AS inter_area
                FROM {geom_schema}.{geom_table} g
                JOIN {data_schema}.{data_table} d
                  ON d.{id_col} = g.{id_col}
                CROSS JOIN circle c
                WHERE ST_Intersects(g.{geom_col}, c.geom)
            ),
            weighted AS (
                SELECT
                    cusec,
                    CASE WHEN section_area > 0 THEN inter_area / section_area ELSE 0 END AS area_ratio,
                    poblacion_total,
                    total_viviendas,
                    viviendas_vacias,
                    renta_media_hogar,
                    alqm2_23,
                    alqm2_24
                FROM sections
            ),
            stats AS (
                SELECT
                    SUM(poblacion_total * area_ratio) AS poblacion_ponderada,
                    SUM(total_viviendas * area_ratio) AS viviendas_totales_ponderadas,
                    SUM(viviendas_vacias * area_ratio) AS viviendas_vacias_ponderadas,
                    SUM(renta_media_hogar * area_ratio) / NULLIF(SUM(area_ratio), 0) AS renta_media_ponderada,
                    SUM((alqm2_24 - alqm2_23) * area_ratio) / NULLIF(SUM(area_ratio), 0) AS variacion_alquiler_ponderada,
                    SUM(alqm2_24 * area_ratio) / NULLIF(SUM(area_ratio), 0) AS alqm2_24_ponderado
                FROM weighted
            ),
            airbnb AS (
                SELECT
                    COUNT(*)::DOUBLE PRECISION AS vut_count,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY estimated_revenue_l365) AS median_revenue_l365
                FROM {airbnb_schema}.{airbnb_table} a
                CROSS JOIN circle c
                WHERE ST_Contains(c.geom, a.geom)
            )
            SELECT
                s.poblacion_ponderada,
                s.viviendas_totales_ponderadas,
                s.viviendas_vacias_ponderadas,
                s.renta_media_ponderada,
                s.variacion_alquiler_ponderada,
                s.alqm2_24_ponderado,
                a.vut_count,
                a.median_revenue_l365
            FROM stats s
            CROSS JOIN airbnb a;
        """

        with conn.cursor() as cur:
            cur.execute(sql, (payload.lng, payload.lat, payload.radius_meters))
            row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="No data found for this radius.")

    (
        pop_w,
        homes_w,
        vacant_w,
        renta_w,
        var_alq_w,
        alqm2_24_w,
        vut_count,
        median_revenue,
    ) = row

    pop_w = float(pop_w or 0)
    homes_w = float(homes_w or 0)
    vacant_w = float(vacant_w or 0)
    renta_w = float(renta_w) if renta_w is not None else None
    var_alq_w = float(var_alq_w) if var_alq_w is not None else None
    alqm2_24_w = float(alqm2_24_w) if alqm2_24_w is not None else None
    vut_count = float(vut_count or 0)
    median_revenue = float(median_revenue) if median_revenue is not None else None

    ptd = (vut_count / pop_w * 1000) if pop_w > 0 else None
    tao = (vut_count / homes_w) if homes_w > 0 else None
    rent_gap_den = (alqm2_24_w * max(settings.median_surface_m2, 1.0) * 12) if alqm2_24_w else None
    rent_gap = (median_revenue / rent_gap_den) if (median_revenue is not None and rent_gap_den and rent_gap_den > 0) else None

    return {
        "input": {
            "lat": payload.lat,
            "lng": payload.lng,
            "radius_meters": payload.radius_meters,
            "median_surface_m2": median_surface,
        },
        "kpis": {
            "ptd": ptd,
            "tao": tao,
            "rent_gap": rent_gap,
            "viviendas_vacias_ponderadas": vacant_w,
            "variacion_alquiler_23_24": var_alq_w,
        },
        "support": {
            "vut_count": vut_count,
            "poblacion_ponderada": pop_w,
            "viviendas_totales_ponderadas": homes_w,
            "renta_media_ponderada": renta_w,
            "alqm2_24_ponderado": alqm2_24_w,
            "mediana_ingresos_airbnb_l365": median_revenue,
        },
    }
