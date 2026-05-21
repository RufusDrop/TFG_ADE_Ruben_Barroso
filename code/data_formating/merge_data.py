import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# 1. Cargar credenciales
load_dotenv()
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "postgres")
DB_NAME = os.getenv("DB_NAME", "tfg_db")

DATABASE_URI = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(DATABASE_URI)

print("Reconstruyendo merged_data de forma inclusiva (cantidad total de secciones censales identificadas por CUSEC)...")

sql_query = """
-- 1. Borrar la tabla antigua
DROP TABLE IF EXISTS merged_data;

-- 2. Crear la tabla maestra partiendo de la UNION de la cantidad total de secciones censales identificadas por CUSEC
CREATE TABLE merged_data AS
WITH total_secciones_censales_cusec AS (
    SELECT "CUSEC" FROM stg_inmobiliaria
    UNION
    SELECT "CUSEC" FROM stg_demografia
    UNION
    SELECT "CUSEC" FROM stg_serpavi
    UNION
    SELECT "CUSEC" FROM stg_renta
)
SELECT 
    u."CUSEC" AS cusec,
    i.total_viviendas,
    i.viviendas_principales,
    i.viviendas_no_principales,
    d.poblacion_total,
    s."ALQM2_LV_M_VC_23" AS alqm2_23,
    s."ALQM2_LV_M_VC_24" AS alqm2_24,
    s."SLVM2_M_VC_23" AS slvm2_23,
    s."SLVM2_M_VC_24" AS slvm2_24,
    r.renta_media_hogar
FROM total_secciones_censales_cusec u
LEFT JOIN stg_inmobiliaria i ON u."CUSEC" = i."CUSEC"
LEFT JOIN stg_demografia d ON u."CUSEC" = d."CUSEC"
LEFT JOIN stg_serpavi s ON u."CUSEC" = s."CUSEC"
LEFT JOIN stg_renta r ON u."CUSEC" = r."CUSEC"
WHERE u."CUSEC" IS NOT NULL;

-- 3. Añadir Clave Primaria
ALTER TABLE merged_data ADD PRIMARY KEY (cusec);
"""

try:
    with engine.begin() as conn:
        conn.execute(text(sql_query))
    print("¡Tabla merged_data reconstruida con éxito! Ahora incluye las secciones de 2023.")
except Exception as e:
    print(f"Error: {e}")
