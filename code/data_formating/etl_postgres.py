import os
import pandas as pd
from sqlalchemy import create_engine
from pathlib import Path
from dotenv import load_dotenv

# Cargar variables de entorno desde el archivo .env
load_dotenv()

# Recuperar credenciales (con valores por defecto por si falla el .env)
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")
DB_NAME = os.getenv("DB_NAME", "tfg_db")

# Construir la URL de conexión de forma dinámica
DATABASE_URI = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(DATABASE_URI)

# Configurar rutas de archivos basadas en la nueva estructura
# BASE_DIR apunta a la raíz del proyecto asumiendo que el script está en code/data_formating/
BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data" / "used_data"

# Rutas específicas actualizadas
path_serpavi = DATA_DIR / "rent_data" / "2026-03-09_bd_SERPAVI_2011-2024 - Trimmed - Metadatos y Datos por Secciones Censales(Secciones censales).csv"
path_renta = DATA_DIR / "socioeconomics_data" / "AtlasDistribucionRentaHogares2015_2023.csv"
path_demo = DATA_DIR / "socioeconomics_data" / "CensoAnualPoblacion2021_2025.csv"
path_inmo = DATA_DIR / "socioeconomics_data" / "C2021_Indicadores.csv"
path_airbnb_root = DATA_DIR / "airbnb_data"

print(f"Iniciando proceso ETL hacia PostgreSQL en {DB_HOST} (BD: {DB_NAME})...")

#  SERPAVI (Precios de Alquiler)

print("Procesando SERPAVI...")
# Leemos forzando CUSEC a string, separador ';' y coma para decimales
df_serpavi = pd.read_csv(
    path_serpavi, 
    sep=';', 
    decimal=',', 
    dtype={'CUSEC': str},
    low_memory=False
)
# Forzamos los 10 dígitos (añade ceros a la izquierda si faltan)
df_serpavi['CUSEC'] = df_serpavi['CUSEC'].str.zfill(10)

# Filtramos las columnas explícitamente para 2023 y 2024
cols_serpavi = [
    'CUSEC', 
    'ALQM2_LV_M_VC_23', 
    'ALQM2_LV_M_VC_24', 
    'SLVM2_M_VC_23', 
    'SLVM2_M_VC_24'
]
df_serpavi_clean = df_serpavi[cols_serpavi]

# Volcamos a PostgreSQL (tabla stg_serpavi)
df_serpavi_clean.to_sql('stg_serpavi', engine, if_exists='replace', index=False)
print(" -> stg_serpavi cargada correctamente.")

#  DEMOGRAFÍA (Población 2023)
print("Procesando Demografía...")
df_demo = pd.read_csv(path_demo, sep=';', dtype=str)

# Filtramos: Año 2023, Total de edades, Ambos sexos
df_demo = df_demo[
    (df_demo['Periodo'] == '2023') & 
    (df_demo['Edad'] == 'Todas las edades') & 
    (df_demo['Sexo'] == 'Total')
]

# Extraemos los primeros 10 caracteres del campo 'Secciones' y aseguramos formato
df_demo['CUSEC'] = df_demo['Secciones'].str[:10].str.zfill(10)

# Limpiamos los puntos de miles en 'Total', forzamos a float y manejamos errores
df_demo['Total'] = df_demo['Total'].str.replace('.', '', regex=False).str.strip()
df_demo['Total'] = pd.to_numeric(df_demo['Total'], errors='coerce')

df_demo_clean = df_demo[['CUSEC', 'Total']].rename(columns={'Total': 'poblacion_total'}).dropna()
df_demo_clean.to_sql('stg_demografia', engine, if_exists='replace', index=False)
print(" -> stg_demografia cargada correctamente.")

#  OFERTA INMOBILIARIA (Censo 2021)
print("Procesando Oferta Inmobiliaria...")
df_inmo = pd.read_csv(
    path_inmo, 
    sep=',', 
    dtype={'cpro': str, 'cmun': str, 'dist': str, 'secc': str}
)

# Ensamblamos el CUSEC asegurando los ceros a la izquierda para cada componente
df_inmo['CUSEC'] = (
    df_inmo['cpro'].str.zfill(2) + 
    df_inmo['cmun'].str.zfill(3) + 
    df_inmo['dist'].str.zfill(2) + 
    df_inmo['secc'].str.zfill(3)
)

cols_inmo = {
    'CUSEC': 'CUSEC',
    't18_1': 'total_viviendas',
    't19_1': 'viviendas_principales',
    't19_2': 'viviendas_no_principales'
}
df_inmo_clean = df_inmo[list(cols_inmo.keys())].rename(columns=cols_inmo)

df_inmo_clean.to_sql('stg_inmobiliaria', engine, if_exists='replace', index=False)
print(" -> stg_inmobiliaria cargada correctamente.")

#  RENTA SOCIOECONÓMICA (2023)
print("Procesando Renta...")
df_renta = pd.read_csv(path_renta, sep=';', dtype=str)

# Filtramos por el año 2023 y el indicador "Renta neta media por hogar"
df_renta = df_renta[
    (df_renta['Periodo'] == '2023') & 
    (df_renta['Indicadores de renta media'] == 'Renta neta media por hogar') 
]

# Extraemos el CUSEC de la columna "Secciones"
if 'Secciones' in df_renta.columns:
    df_renta['CUSEC'] = df_renta['Secciones'].str[:10].str.zfill(10)
elif 'Municipios' in df_renta.columns:
    print("ADVERTENCIA: El CSV parece estar a nivel municipal. El JOIN con CUSEC podría fallar.")
    df_renta['CUSEC'] = df_renta['Municipios'].str[:5]

# Limpiamos los puntos de miles, forzamos numérico y los errores/vacíos se vuelven NaN
df_renta['Total'] = df_renta['Total'].str.replace('.', '', regex=False).str.strip()
df_renta['Total'] = pd.to_numeric(df_renta['Total'], errors='coerce')

# Limpiamos filas sin datos de renta (NaN generados por el paso anterior)
df_renta_clean = df_renta[['CUSEC', 'Total']].rename(columns={'Total': 'renta_media_hogar'}).dropna()

df_renta_clean.to_sql('stg_renta', engine, if_exists='replace', index=False)
print(" -> stg_renta cargada correctamente.")

print("\n¡Proceso ETL completado con éxito! Las tablas están listas en PostgreSQL para ser unificadas mediante SQL.")

#  AIRBNB (Nacional por carpetas)
print("Procesando Airbnb (todas las ciudades disponibles)...")

airbnb_files = sorted(path_airbnb_root.glob("*/listings.csv"))
airbnb_frames = []

for csv_path in airbnb_files:
    city = csv_path.parent.name
    try:
        df_airbnb = pd.read_csv(csv_path, low_memory=False)
    except Exception as exc:
        print(f" -> Aviso: no se pudo leer {csv_path}: {exc}")
        continue

    if "room_type" not in df_airbnb.columns:
        print(f" -> Aviso: {csv_path} no contiene room_type, se omite.")
        continue

    df_airbnb = df_airbnb[df_airbnb["room_type"] == "Entire home/apt"].copy()
    if df_airbnb.empty:
        continue

    # Universo de conteo/presencia: solo exige coordenadas validas.
    df_airbnb["latitude"] = pd.to_numeric(df_airbnb["latitude"], errors="coerce")
    df_airbnb["longitude"] = pd.to_numeric(df_airbnb["longitude"], errors="coerce")
    df_airbnb = df_airbnb[df_airbnb["latitude"].notna() & df_airbnb["longitude"].notna()].copy()
    if df_airbnb.empty:
        continue

    # Variables financieras y flags de validez para analisis econometrico.
    df_airbnb["price_eur"] = pd.to_numeric(
        df_airbnb["price"].astype(str).replace(r"[\$,]", "", regex=True),
        errors="coerce",
    )
    df_airbnb["estimated_revenue_l365"] = pd.to_numeric(
        df_airbnb["estimated_revenue_l365d"], errors="coerce"
    )
    df_airbnb["has_valid_price"] = df_airbnb["price_eur"].notna() & (df_airbnb["price_eur"] >= 2)
    df_airbnb["has_valid_revenue"] = (
        df_airbnb["estimated_revenue_l365"].notna() & (df_airbnb["estimated_revenue_l365"] > 0)
    )
    df_airbnb["financial_data_ok"] = df_airbnb["has_valid_price"] & df_airbnb["has_valid_revenue"]
    df_airbnb["source_city"] = city

    keep_cols = [
        "id",
        "source_city",
        "room_type",
        "latitude",
        "longitude",
        "price_eur",
        "estimated_revenue_l365",
        "has_valid_price",
        "has_valid_revenue",
        "financial_data_ok",
        "host_listings_count",
        "calculated_host_listings_count_entire_homes",
    ]
    available_cols = [c for c in keep_cols if c in df_airbnb.columns]
    df_airbnb = df_airbnb[available_cols].copy()
    df_airbnb.rename(columns={"id": "listing_id"}, inplace=True)
    airbnb_frames.append(df_airbnb)

if airbnb_frames:
    df_airbnb_all = pd.concat(airbnb_frames, ignore_index=True)
    if "listing_id" in df_airbnb_all.columns:
        df_airbnb_all = df_airbnb_all.drop_duplicates(subset=["listing_id"], keep="last")
    df_airbnb_all.to_sql("stg_airbnb_listings", engine, if_exists="replace", index=False)
    print(f" -> stg_airbnb_listings cargada correctamente ({len(df_airbnb_all)} filas).")
else:
    print(" -> Aviso: no se genero stg_airbnb_listings (sin archivos validos).")
