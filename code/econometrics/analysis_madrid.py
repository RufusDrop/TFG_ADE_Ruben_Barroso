import os
import numpy as np
import pandas as pd
import geopandas as gpd
import statsmodels.api as sm
import statsmodels.formula.api as smf
import seaborn as sns
import matplotlib.pyplot as plt
from sklearn.preprocessing import StandardScaler
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from pathlib import Path

# ==========================================
# 1. CONFIGURACIÓN Y CARGA
# ==========================================
load_dotenv()
engine = create_engine(f"postgresql://{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
path_shp = BASE_DIR / "data" / "used_data" / "spatial_mapping_data" / "SECC_CE_20230101.shp"
path_airbnb = BASE_DIR / "data" / "used_data" / "airbnb_data" / "Madrid" / "listings.csv"

with engine.connect() as conn:
    df_master = pd.read_sql(text("SELECT * FROM merged_data WHERE cusec LIKE '28%%'"), conn)

gdf_madrid_shp = gpd.read_file(path_shp)
gdf_madrid_shp['CUSEC'] = gdf_madrid_shp['CUSEC'].astype(str).str.zfill(10)
gdf_madrid_shp = gdf_madrid_shp[gdf_madrid_shp['CUSEC'].str.startswith('28')].to_crs(epsg=25830)

df_airbnb = pd.read_csv(path_airbnb, low_memory=False)
df_airbnb = df_airbnb[df_airbnb['room_type'] == 'Entire home/apt'].copy()
df_airbnb['price'] = pd.to_numeric(df_airbnb['price'].astype(str).replace(r'[\$,]', '', regex=True), errors='coerce')
df_airbnb['estimated_revenue_l365d'] = pd.to_numeric(df_airbnb['estimated_revenue_l365d'], errors='coerce')
df_airbnb = df_airbnb[(df_airbnb['price'] >= 2) & (df_airbnb['estimated_revenue_l365d'] > 0)].dropna(subset=['price'])

gdf_airbnb = gpd.GeoDataFrame(df_airbnb, geometry=gpd.points_from_xy(df_airbnb.longitude, df_airbnb.latitude), crs="EPSG:4326").to_crs(epsg=25830)

# ==========================================
# 2. AGREGACIÓN Y KPIs
# ==========================================
join_espacial = gpd.sjoin(gdf_airbnb, gdf_madrid_shp[['CUSEC', 'geometry']], how="inner", predicate="intersects")
airbnb_agregado = join_espacial.groupby('CUSEC').agg(vut_count=('id', 'count'), avg_revenue_l365=('estimated_revenue_l365d', 'median')).reset_index()

df_analisis = df_master.merge(airbnb_agregado, left_on='cusec', right_on='CUSEC', how='left')
df_analisis['vut_count'] = df_analisis['vut_count'].fillna(0)
df_analisis['avg_revenue_l365'] = df_analisis['avg_revenue_l365'].fillna(0)

# Ingeniería de variables
df_analisis['PTD'] = (df_analisis['vut_count'] / df_analisis['poblacion_total']) * 1000
df_analisis['TAO'] = df_analisis['vut_count'] / df_analisis['total_viviendas']
df_analisis['Var_Precio_Alquiler'] = (df_analisis['alqm2_24'] - df_analisis['alqm2_23']) / df_analisis['alqm2_23']

# Transformación Logarítmica (Evita problemas de escala)
df_analisis['log_renta'] = np.log(df_analisis['renta_media_hogar'].replace(0, np.nan))

# Limpieza de nulos e infinitos para la regresión
df_reg = df_analisis.dropna(subset=['Var_Precio_Alquiler', 'PTD', 'log_renta', 'viviendas_principales', 'viviendas_no_principales']).copy()
df_reg = df_reg.replace([np.inf, -np.inf], np.nan).dropna()

# ==========================================
# 3. ESTANDARIZACIÓN (Z-SCORES)
# ==========================================
scaler = StandardScaler()
cols_to_scale = ['PTD', 'log_renta', 'viviendas_principales', 'viviendas_no_principales']
df_reg[[c + '_std' for c in cols_to_scale]] = scaler.fit_transform(df_reg[cols_to_scale])

# ==========================================
# 4. MODELOS ECONOMÉTRICOS ROBUSTOS
# ==========================================
print("\n" + "="*60)
print("ANÁLISIS ECONOMÉTRICO ROBUSTO (MADRID)")
print("="*60)

# Modelo A: Determinantes de la oferta (Canibalización vs Activación)
# Usamos variables estandarizadas para comparar pesos
print("\n--- MODELO A: ¿Qué impulsa la creación de VUTs? (Betas Estandarizadas) ---")
mod_a = smf.ols('vut_count ~ viviendas_principales_std + viviendas_no_principales_std + log_renta_std', data=df_reg).fit(cov_type='HC3')
print(mod_a.summary().tables[1])

# Modelo B: Externalidad en el precio
print("\n--- MODELO B: Impacto en el Alquiler (Efectos Robustos HC3) ---")
mod_b = smf.ols('Var_Precio_Alquiler ~ PTD_std + log_renta_std', data=df_reg).fit(cov_type='HC3')
print(mod_b.summary())

# Guardar resultados
df_reg.to_csv(BASE_DIR / "code" / "econometrics" / "madrid_final_robust_data.csv", sep=';', decimal=',')
print(f"\nResultados guardados. Observaciones analizadas: {len(df_reg)}")