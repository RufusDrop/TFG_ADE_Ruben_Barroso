# Backend del visualizador

Este backend está desarrollado con FastAPI y trabaja sobre PostgreSQL con PostGIS.

Su función es servir:

- teselas vectoriales por sección censal
- variables agregadas para el mapa
- fichas territoriales por `CUSEC`
- anuncios de Airbnb en el área visible
- análisis espaciales por radio

## Requisitos

- entorno virtual de Python en `code/.venv`
- archivo `.env` en la raíz del proyecto con la conexión a PostgreSQL
- PostGIS habilitado en la base de datos
- tablas cargadas previamente

Tablas principales esperadas:

- `public.merged_data`
- `public.secciones_censales`
- `public.airbnb_listings`

## Instalación de dependencias

Desde la raíz del proyecto:

```powershell
& .\code\.venv\Scripts\python.exe -m pip install -r .\code\data_observer\requirements.txt
```

## Variables de entorno opcionales

Si no se definen, el backend usa los valores por defecto del proyecto:

- `CENSUS_GEOM_TABLE=public.secciones_censales`
- `CENSUS_GEOM_COLUMN=geom`
- `CENSUS_ID_COLUMN=cusec`
- `CENSUS_DATA_TABLE=public.merged_data`
- `AIRBNB_TABLE=public.airbnb_listings`
- `MEDIAN_SURFACE_M2=60`

## Carga previa de datos espaciales

Antes de arrancar la API conviene asegurarse de que las tablas espaciales ya existen.

### Cargar geometrías censales

```powershell
Set-Location .\code\data_observer\backend
& C:\Users\rwall\Desktop\Uni\tfgade\TFG ADE\code\.venv\Scripts\python.exe .\scripts\load_census_sections.py
```

Este script crea o actualiza la tabla:

- `public.secciones_censales`

### Cargar anuncios de Airbnb

```powershell
Set-Location .\code\data_observer\backend
& C:\Users\rwall\Desktop\Uni\tfgade\TFG ADE\code\.venv\Scripts\python.exe .\scripts\load_airbnb.py --all-cities
```

Este script crea o actualiza la tabla:

- `public.airbnb_listings`

## Arranque de la API

```powershell
Set-Location .\code\data_observer\backend
& C:\Users\rwall\Desktop\Uni\tfgade\TFG ADE\code\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Comprobaciones útiles

- `http://localhost:8000/api/health`
- `http://localhost:8000/docs`

## Endpoints principales

- `GET /api/health`
- `GET /api/variables`
- `GET /api/tiles/{z}/{x}/{y}.pbf?variable=...`
- `POST /api/analysis/radius`
- `GET /api/sections/{cusec}`
- `GET /api/airbnb?min_lng=...&min_lat=...&max_lng=...&max_lat=...`

## Nota importante

Las partes espaciales del backend y la carga de Airbnb necesitan PostGIS activo en la base de datos. Si todavía no está habilitado:

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
```
