from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import psycopg
from dotenv import dotenv_values
from psycopg.types.json import Jsonb
from shapely.geometry import MultiPolygon, Polygon


def resolve_paths() -> tuple[Path, Path]:
    script = Path(__file__).resolve()
    project_root = script.parents[4]
    env_path = project_root / ".env"
    shp_path = project_root / "data" / "used_data" / "spatial_mapping_data" / "SECC_CE_20230101.shp"
    return env_path, shp_path


def parse_args() -> argparse.Namespace:
    env_path, shp_path = resolve_paths()
    parser = argparse.ArgumentParser(description="Load census sections shapefile into PostGIS.")
    parser.add_argument("--env", type=Path, default=env_path)
    parser.add_argument("--shp", type=Path, default=shp_path)
    parser.add_argument("--schema", type=str, default="public")
    parser.add_argument("--table", type=str, default="secciones_censales")
    return parser.parse_args()


def load_env(env_path: Path) -> dict[str, str]:
    env = dotenv_values(env_path)
    required = ["DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"]
    missing = [key for key in required if not env.get(key)]
    if missing:
        raise RuntimeError(f"Missing DB keys in {env_path}: {', '.join(missing)}")
    return {k: str(v) for k, v in env.items() if v is not None}


def build_dsn(env: dict[str, str]) -> str:
    return (
        f"host={env['DB_HOST']} port={env['DB_PORT']} dbname={env['DB_NAME']} "
        f"user={env['DB_USER']} password={env['DB_PASSWORD']}"
    )


def ensure_postgis(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'postgis');")
        enabled = cur.fetchone()[0]
    if not enabled:
        raise RuntimeError("PostGIS is not enabled. Run CREATE EXTENSION postgis first.")


def read_shapefile(path: Path) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(path)
    gdf.columns = [c.lower() for c in gdf.columns]
    if "cusec" not in gdf.columns:
        raise RuntimeError("Shapefile does not contain CUSEC field.")
    if gdf.crs is None:
        gdf.set_crs(epsg=25830, inplace=True)
    if gdf.crs.to_epsg() != 25830:
        gdf = gdf.to_crs(epsg=25830)
    gdf["cusec"] = gdf["cusec"].astype(str)
    return gdf


def load_table(conn: psycopg.Connection, schema: str, table: str, gdf: gpd.GeoDataFrame) -> None:
    fqtn = f"{schema}.{table}"
    with conn.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS {fqtn};")
        cur.execute(
            f"""
            CREATE TABLE {fqtn} (
                cusec TEXT PRIMARY KEY,
                cumun TEXT,
                csec TEXT,
                cdis TEXT,
                cmun TEXT,
                cpro TEXT,
                cca TEXT,
                cudis TEXT,
                clau2 TEXT,
                npro TEXT,
                nca TEXT,
                cnut0 TEXT,
                cnut1 TEXT,
                cnut2 TEXT,
                cnut3 TEXT,
                nmun TEXT,
                props JSONB,
                geom GEOMETRY(MULTIPOLYGON, 25830)
            );
            """
        )

    rows = []
    for rec in gdf.itertuples(index=False):
        geom = rec.geometry
        if geom is None or geom.is_empty:
            continue
        if isinstance(geom, Polygon):
            geom = MultiPolygon([geom])
        geom_param = geom.wkt

        attrs = {
            "npro": rec.npro,
            "nca": rec.nca,
            "nmun": rec.nmun,
            "cpro": rec.cpro,
            "cmun": rec.cmun,
            "csec": rec.csec,
        }
        rows.append(
            (
                rec.cusec,
                rec.cumun,
                rec.csec,
                rec.cdis,
                rec.cmun,
                rec.cpro,
                rec.cca,
                rec.cudis,
                rec.clau2,
                rec.npro,
                rec.nca,
                rec.cnut0,
                rec.cnut1,
                rec.cnut2,
                rec.cnut3,
                rec.nmun,
                Jsonb(attrs),
                geom_param,
            )
        )

    with conn.cursor() as cur:
        cur.executemany(
            f"""
            INSERT INTO {fqtn} (
                cusec, cumun, csec, cdis, cmun, cpro, cca, cudis, clau2, npro, nca, cnut0, cnut1, cnut2, cnut3, nmun, props, geom
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                ST_Multi(ST_GeomFromText(%s, 25830))
            );
            """,
            rows,
        )
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_geom ON {fqtn} USING GIST (geom);")
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_cusec ON {fqtn} (cusec);")


def main() -> None:
    args = parse_args()
    env = load_env(args.env)
    gdf = read_shapefile(args.shp)
    dsn = build_dsn(env)
    with psycopg.connect(dsn, autocommit=False) as conn:
        ensure_postgis(conn)
        load_table(conn, args.schema, args.table, gdf)
        conn.commit()
    print(f"Loaded sections: {len(gdf)}")
    print(f"Target table: {args.schema}.{args.table}")


if __name__ == "__main__":
    main()
