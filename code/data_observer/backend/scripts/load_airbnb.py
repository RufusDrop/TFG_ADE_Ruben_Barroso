from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import dotenv_values
from pyproj import Transformer

PRICE_RE = re.compile(r"[^0-9,.\-]")


def resolve_paths() -> tuple[Path, Path, Path]:
    script = Path(__file__).resolve()
    project_root = script.parents[4]
    env_path = project_root / ".env"
    csv_default = project_root / "data" / "used_data" / "airbnb_data" / "Madrid" / "listings.csv"
    airbnb_root = project_root / "data" / "used_data" / "airbnb_data"
    return env_path, csv_default, airbnb_root


def parse_args() -> argparse.Namespace:
    env_path, csv_default, airbnb_root = resolve_paths()
    parser = argparse.ArgumentParser(description="Load cleaned Airbnb listings into PostGIS.")
    parser.add_argument("--csv", type=Path, default=csv_default, help="Single listings.csv path (legacy mode).")
    parser.add_argument(
        "--airbnb-root",
        type=Path,
        default=airbnb_root,
        help="Root path to scan recursively for */listings.csv",
    )
    parser.add_argument(
        "--all-cities",
        action="store_true",
        help="Load all city CSVs under --airbnb-root (recommended).",
    )
    parser.add_argument("--env", type=Path, default=env_path)
    parser.add_argument("--schema", type=str, default="public")
    parser.add_argument("--table", type=str, default="airbnb_listings")
    parser.add_argument(
        "--financial-only",
        action="store_true",
        help="Keep only rows with price_eur >= 2 and estimated_revenue_l365 > 0 (legacy behavior).",
    )
    return parser.parse_args()


def to_float_money(value: object) -> float | None:
    if value is None or pd.isna(value):
        return None
    raw = str(value).strip()
    if not raw:
        return None
    cleaned = PRICE_RE.sub("", raw)
    if "," in cleaned and "." in cleaned and cleaned.rfind(",") > cleaned.rfind("."):
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned and "." not in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def to_float(value: object) -> float | None:
    if value is None or pd.isna(value):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def to_int(value: object) -> int | None:
    val = to_float(value)
    if val is None:
        return None
    return int(round(val))


def find_city_csvs(root: Path) -> list[tuple[str, Path]]:
    files = sorted(root.rglob("listings.csv"))
    pairs: list[tuple[str, Path]] = []
    for f in files:
        city = f.parent.name
        pairs.append((city, f))
    return pairs


def read_and_clean_one(csv_path: Path, city: str, financial_only: bool = False) -> pd.DataFrame:
    df = pd.read_csv(csv_path, low_memory=False)
    if "room_type" not in df.columns:
        return pd.DataFrame()

    df = df[df["room_type"] == "Entire home/apt"].copy()
    df["price_eur"] = df["price"].apply(to_float_money)
    df["estimated_revenue_l365_num"] = df["estimated_revenue_l365d"].apply(to_float_money)
    df["has_valid_price"] = df["price_eur"].notna() & (df["price_eur"] >= 2)
    df["has_valid_revenue"] = df["estimated_revenue_l365_num"].notna() & (df["estimated_revenue_l365_num"] > 0)
    df["financial_data_ok"] = df["has_valid_price"] & df["has_valid_revenue"]
    if financial_only:
        df = df[df["financial_data_ok"]]

    df["lat"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["lng"] = pd.to_numeric(df["longitude"], errors="coerce")
    df = df[df["lat"].notna() & df["lng"].notna()]

    transformer = Transformer.from_crs("EPSG:4326", "EPSG:25830", always_xy=True)
    x_25830, y_25830 = transformer.transform(df["lng"].to_numpy(), df["lat"].to_numpy())
    df["x_25830"] = x_25830
    df["y_25830"] = y_25830

    df["host_listings_count_num"] = df["host_listings_count"].apply(to_int)
    df["entire_homes_count_num"] = df["calculated_host_listings_count_entire_homes"].apply(to_int)
    df["last_scraped_date"] = pd.to_datetime(df["last_scraped"], errors="coerce").dt.date
    df["source_city"] = city

    keep_cols = [
        "id",
        "listing_url",
        "name",
        "neighbourhood_cleansed",
        "source_city",
        "room_type",
        "lat",
        "lng",
        "x_25830",
        "y_25830",
        "price_eur",
        "estimated_revenue_l365_num",
        "has_valid_price",
        "has_valid_revenue",
        "financial_data_ok",
        "host_listings_count_num",
        "entire_homes_count_num",
        "last_scraped_date",
    ]
    cleaned = df[keep_cols].copy()
    cleaned.rename(
        columns={
            "id": "listing_id",
            "lat": "latitude",
            "lng": "longitude",
            "estimated_revenue_l365_num": "estimated_revenue_l365",
            "host_listings_count_num": "host_listings_count",
            "entire_homes_count_num": "calculated_host_listings_count_entire_homes",
            "last_scraped_date": "last_scraped",
        },
        inplace=True,
    )
    return cleaned


def read_and_clean_many(args: argparse.Namespace) -> pd.DataFrame:
    if args.all_cities:
        pairs = find_city_csvs(args.airbnb_root)
        if not pairs:
            raise RuntimeError(f"No listings.csv found under: {args.airbnb_root}")
        frames = [read_and_clean_one(path, city, financial_only=args.financial_only) for city, path in pairs]
        merged = pd.concat(frames, ignore_index=True)
        merged.drop_duplicates(subset=["listing_id"], keep="last", inplace=True)
        return merged
    return read_and_clean_one(args.csv, args.csv.parent.name, financial_only=args.financial_only)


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


def ensure_table(conn: psycopg.Connection, schema: str, table: str) -> None:
    fqtn = f"{schema}.{table}"
    with conn.cursor() as cur:
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {fqtn} (
                listing_id BIGINT PRIMARY KEY,
                listing_url TEXT,
                name TEXT,
                neighbourhood_cleansed TEXT,
                source_city TEXT,
                room_type TEXT NOT NULL,
                latitude DOUBLE PRECISION NOT NULL,
                longitude DOUBLE PRECISION NOT NULL,
                x_25830 DOUBLE PRECISION NOT NULL,
                y_25830 DOUBLE PRECISION NOT NULL,
                price_eur DOUBLE PRECISION,
                estimated_revenue_l365 DOUBLE PRECISION,
                has_valid_price BOOLEAN,
                has_valid_revenue BOOLEAN,
                financial_data_ok BOOLEAN,
                host_listings_count INTEGER,
                calculated_host_listings_count_entire_homes INTEGER,
                last_scraped DATE,
                geom GEOMETRY(Point, 25830) NOT NULL
            );
            """
        )
        cur.execute(f"ALTER TABLE {fqtn} ADD COLUMN IF NOT EXISTS source_city TEXT;")
        cur.execute(f"ALTER TABLE {fqtn} ADD COLUMN IF NOT EXISTS has_valid_price BOOLEAN;")
        cur.execute(f"ALTER TABLE {fqtn} ADD COLUMN IF NOT EXISTS has_valid_revenue BOOLEAN;")
        cur.execute(f"ALTER TABLE {fqtn} ADD COLUMN IF NOT EXISTS financial_data_ok BOOLEAN;")
        cur.execute(f"ALTER TABLE {fqtn} ALTER COLUMN price_eur DROP NOT NULL;")
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_geom ON {fqtn} USING GIST (geom);")
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_city ON {fqtn} (source_city);")
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_financial_ok ON {fqtn} (financial_data_ok);")


def upsert_rows(conn: psycopg.Connection, schema: str, table: str, cleaned: pd.DataFrame) -> None:
    fqtn = f"{schema}.{table}"
    rows = []
    for row in cleaned.itertuples(index=False):
        rows.append(
            (
                int(row.listing_id),
                row.listing_url,
                row.name,
                row.neighbourhood_cleansed,
                row.source_city,
                row.room_type,
                float(row.latitude),
                float(row.longitude),
                float(row.x_25830),
                float(row.y_25830),
                to_float(row.price_eur),
                to_float(row.estimated_revenue_l365),
                bool(row.has_valid_price) if not pd.isna(row.has_valid_price) else None,
                bool(row.has_valid_revenue) if not pd.isna(row.has_valid_revenue) else None,
                bool(row.financial_data_ok) if not pd.isna(row.financial_data_ok) else None,
                to_int(row.host_listings_count),
                to_int(row.calculated_host_listings_count_entire_homes),
                row.last_scraped,
            )
        )

    sql = f"""
        INSERT INTO {fqtn} (
            listing_id,
            listing_url,
            name,
            neighbourhood_cleansed,
            source_city,
            room_type,
            latitude,
            longitude,
            x_25830,
            y_25830,
            price_eur,
            estimated_revenue_l365,
            has_valid_price,
            has_valid_revenue,
            financial_data_ok,
            host_listings_count,
            calculated_host_listings_count_entire_homes,
            last_scraped,
            geom
        )
        VALUES (
            %s, %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, %s,
            ST_SetSRID(ST_MakePoint(%s, %s), 25830)
        )
        ON CONFLICT (listing_id) DO UPDATE SET
            listing_url = EXCLUDED.listing_url,
            name = EXCLUDED.name,
            neighbourhood_cleansed = EXCLUDED.neighbourhood_cleansed,
            source_city = EXCLUDED.source_city,
            room_type = EXCLUDED.room_type,
            latitude = EXCLUDED.latitude,
            longitude = EXCLUDED.longitude,
            x_25830 = EXCLUDED.x_25830,
            y_25830 = EXCLUDED.y_25830,
            price_eur = EXCLUDED.price_eur,
            estimated_revenue_l365 = EXCLUDED.estimated_revenue_l365,
            has_valid_price = EXCLUDED.has_valid_price,
            has_valid_revenue = EXCLUDED.has_valid_revenue,
            financial_data_ok = EXCLUDED.financial_data_ok,
            host_listings_count = EXCLUDED.host_listings_count,
            calculated_host_listings_count_entire_homes = EXCLUDED.calculated_host_listings_count_entire_homes,
            last_scraped = EXCLUDED.last_scraped,
            geom = EXCLUDED.geom;
    """

    payload = [
        (
            r[0],
            r[1],
            r[2],
            r[3],
            r[4],
            r[5],
            r[6],
            r[7],
            r[8],
            r[9],
            r[10],
            r[11],
            r[12],
            r[13],
            r[14],
            r[15],
            r[16],
            r[17],
            r[8],
            r[9],
        )
        for r in rows
    ]

    with conn.cursor() as cur:
        cur.executemany(sql, payload)


def main() -> None:
    args = parse_args()
    env = load_env(args.env)
    cleaned = read_and_clean_many(args)
    dsn = build_dsn(env)

    with psycopg.connect(dsn, autocommit=False) as conn:
        ensure_postgis(conn)
        ensure_table(conn, args.schema, args.table)
        upsert_rows(conn, args.schema, args.table, cleaned)
        conn.commit()

    print(f"Loaded rows: {len(cleaned)}")
    print(f"Target table: {args.schema}.{args.table}")


if __name__ == "__main__":
    main()
