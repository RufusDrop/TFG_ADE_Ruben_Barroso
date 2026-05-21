# TFG ADE - Vivienda turística, alquiler y visualizador geoespacial

Este repositorio recoge la parte técnica del Trabajo de Fin de Grado de Rubén Barroso García para el Grado en Administración de Empresas. El tutor del trabajo es Juan José de Lucio Fernández.

El proyecto combina dos piezas que comparten la misma base territorial a nivel de sección censal:

- un análisis econométrico sobre vivienda turística, estructura residencial y alquiler
- un visualizador geoespacial para explorar esos datos de forma interactiva

La idea central es trabajar con datos oficiales del Estado y con microdatos territoriales de Airbnb para estudiar cómo se distribuye la oferta turística, qué incentivos económicos aparecen frente al alquiler residencial y cómo cambia ese patrón entre distintos mercados españoles.

## Puesta en marcha rápida

Si solo quieres levantar el proyecto sin leer todo el documento, este es el orden recomendado:

1. Crear un entorno virtual de Python en `code/.venv`.
2. Instalar las dependencias de `code/econometrics/requirements.txt`.
3. Instalar las dependencias de `code/data_observer/requirements.txt`.
4. Instalar las dependencias del frontend con `npm install`.
5. Descargar los datos desde las fuentes oficiales y colocarlos en las rutas exactas que espera el proyecto.
6. Configurar PostgreSQL, PostGIS y el archivo `.env`.
7. Ejecutar `code/data_formating/etl_postgres.py`.
8. Ejecutar `code/data_formating/merge_data.py`.
9. Cargar las geometrías y los anuncios del visualizador.
10. Levantar backend y frontend.
11. Ejecutar el análisis econométrico.

El resto del `README` desarrolla cada uno de esos pasos con más detalle.

## 1. Requisitos previos

Para ejecutar el proyecto completo en local hacen falta estos elementos:

- Python 3
- Node.js y `npm`
- PostgreSQL
- PostGIS habilitado en la base de datos
- un archivo `.env` en la raíz del proyecto
- acceso a los conjuntos de datos oficiales descargados en local

La opción más cómoda es trabajar siempre con un único entorno virtual de Python compartido por la parte econométrica y por el backend del visualizador.

## 2. Entorno virtual recomendado

Se recomienda crear el entorno virtual en:

- `code/.venv`

En Windows PowerShell:

```powershell
python -m venv code\.venv
& .\code\.venv\Scripts\python.exe -m pip install --upgrade pip
```

No es obligatorio activar el entorno, aunque suele resultar cómodo:

```powershell
& .\code\.venv\Scripts\Activate.ps1
```

Si prefieres no activarlo, se puede trabajar llamando siempre al ejecutable explícito:

```powershell
& .\code\.venv\Scripts\python.exe --version
```

## 3. Instalación de dependencias

### 3.1. Econometría

Instalación recomendada:

```powershell
& .\code\.venv\Scripts\python.exe -m pip install -r .\code\econometrics\requirements.txt
```

### 3.2. Backend del visualizador

Instalación recomendada:

```powershell
& .\code\.venv\Scripts\python.exe -m pip install -r .\code\data_observer\requirements.txt
```

### 3.3. Frontend del visualizador

Instalación recomendada:

```powershell
Set-Location .\code\data_observer\frontend
npm.cmd install
Set-Location ..\..\..
```

## 4. Descarga de datos y colocación en carpetas

Antes de ejecutar nada, hay que descargar los datos desde sus fuentes oficiales y dejarlos en las carpetas y con los nombres que espera el código.

La estructura mínima de trabajo se apoya en `data/used_data/`.

### 4.1. Airbnb

Fuente oficial:

- Inside Airbnb: `https://insideairbnb.com/get-the-data/`

Archivos esperados:

- `data/used_data/airbnb_data/Barcelona/listings.csv`
- `data/used_data/airbnb_data/Euskadi/listings.csv`
- `data/used_data/airbnb_data/Girona/listings.csv`
- `data/used_data/airbnb_data/Madrid/listings.csv`
- `data/used_data/airbnb_data/Malaga/listings.csv`
- `data/used_data/airbnb_data/Mallorca/listings.csv`
- `data/used_data/airbnb_data/Menorca/listings.csv`
- `data/used_data/airbnb_data/Sevilla/listings.csv`
- `data/used_data/airbnb_data/Valencia/listings.csv`

Cada carpeta debe contener el `listings.csv` correspondiente a la extracción de esa ciudad o región.

### 4.2. SERPAVI

Fuente oficial:

- Información general del sistema: `https://www.mivau.gob.es/vivienda/alquila-bien-es-tu-derecho/serpavi`

El flujo actual del proyecto no lee directamente el Excel bruto. El script `code/data_formating/etl_postgres.py` espera ya un CSV preparado con este nombre exacto:

- `data/used_data/rent_data/2026-03-09_bd_SERPAVI_2011-2024 - Trimmed - Metadatos y Datos por Secciones Censales(Secciones censales).csv`

Si partes del fichero oficial en Excel, debes exportar o adaptar previamente la hoja de secciones censales al formato que consume el ETL y guardarla con ese nombre.

### 4.3. Renta de los hogares

Fuente oficial:

- Atlas de Distribución de Renta de los Hogares del INE: `https://www.ine.es/dynt3/inebase/index.htm?padre=12385&capsel=12384`
- Descarga usada por el proyecto: `https://www.ine.es/jaxiT3/dlgExport.htm?t=30824&L=0&nocab=1`

Archivo esperado:

- `data/used_data/socioeconomics_data/AtlasDistribucionRentaHogares2015_2023.csv`

### 4.4. Población

Fuente oficial:

- Censo Anual de Población del INE: `https://www.ine.es/dynt3/inebase/index.htm?padre=11555&capsel=11100`
- Descarga usada por el proyecto: `https://www.ine.es/jaxiT3/dlgExport.htm?t=65034&L=0`

Archivo esperado:

- `data/used_data/socioeconomics_data/CensoAnualPoblacion2021_2025.csv`

### 4.5. Viviendas

Fuente oficial:

- Censo de Población y Viviendas 2021 del INE: `https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736177108&menu=resultados&idp=1254735572981#_tabs-1254736195867`
- Descarga usada por el proyecto: `https://www.ine.es/censos2021/C2021_Indicadores.csv`

Archivo esperado:

- `data/used_data/socioeconomics_data/C2021_Indicadores.csv`

### 4.6. Cartografía censal

Fuente oficial:

- Cartografía digital de límites censales del INE: `https://www.ine.es/dyngs/DAB/index.htm?cid=1389`

Archivo principal esperado:

- `data/used_data/spatial_mapping_data/SECC_CE_20230101.shp`

Junto a él deben estar también sus archivos auxiliares habituales, como `.dbf`, `.shx` y `.prj`.

## 5. Base de datos y archivo `.env`

El proyecto usa PostgreSQL como base común de trabajo. La conexión se define desde un archivo `.env` situado en la raíz del repositorio.

Configuración mínima:

```env
DB_HOST=localhost
DB_PORT=5432
DB_USER=tu_usuario
DB_PASSWORD=tu_password
DB_NAME=tfg_db
```

Variables adicionales útiles para el visualizador:

```env
CENSUS_GEOM_TABLE=public.secciones_censales
CENSUS_GEOM_COLUMN=geom
CENSUS_ID_COLUMN=cusec
CENSUS_DATA_TABLE=public.merged_data
AIRBNB_TABLE=public.airbnb_listings
MEDIAN_SURFACE_M2=60
```

También conviene habilitar PostGIS en la base de datos:

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
```

## 6. Preparación de los datos en PostgreSQL

Una vez descargados los datos y configurada la conexión, hay que subirlos a la base de datos usando los scripts de `code/data_formating/`.

### 6.1. Cargar tablas de staging

```powershell
& .\code\.venv\Scripts\python.exe .\code\data_formating\etl_postgres.py
```

Este script genera, entre otras, las siguientes tablas intermedias:

- `stg_serpavi`
- `stg_demografia`
- `stg_inmobiliaria`
- `stg_renta`
- `stg_airbnb_listings`

### 6.2. Construir la tabla integrada

```powershell
& .\code\.venv\Scripts\python.exe .\code\data_formating\merge_data.py
```

Este paso reconstruye:

- `merged_data`

`merged_data` es la tabla integrada que usa el análisis econométrico y que también consume parte del backend del visualizador.

## 7. Puesta en marcha del visualizador geoespacial

El visualizador necesita, además de `merged_data`, las geometrías censales y una tabla con los anuncios de Airbnb ya preparados para consulta.

### 7.1. Cargar geometrías censales

```powershell
& .\code\.venv\Scripts\python.exe .\code\data_observer\backend\scripts\load_census_sections.py
```

Este script crea o actualiza:

- `public.secciones_censales`

### 7.2. Cargar anuncios de Airbnb

```powershell
& .\code\.venv\Scripts\python.exe .\code\data_observer\backend\scripts\load_airbnb.py --all-cities
```

Este script crea o actualiza:

- `public.airbnb_listings`

### 7.3. Levantar el backend

```powershell
Set-Location .\code\data_observer\backend
& C:\Users\rwall\Desktop\Uni\tfgade\TFG ADE\code\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Comprobaciones útiles:

- `http://localhost:8000/api/health`
- `http://localhost:8000/docs`

### 7.4. Levantar el frontend

En otra terminal:

```powershell
Set-Location .\code\data_observer\frontend
npm.cmd run dev
```

Dirección habitual:

- `http://localhost:5173`

Si el frontend tiene que apuntar a otra URL del backend, se puede crear:

- `code/data_observer/frontend/.env`

Con este contenido:

```env
VITE_API_BASE_URL=http://localhost:8000
```

### 7.5. Qué permite hacer el visualizador

El visualizador permite:

- representar variables por sección censal
- consultar fichas territoriales por `CUSEC`
- superponer anuncios de Airbnb
- lanzar análisis por radio
- explorar los datos de forma más accesible que en tablas o regresiones

## 8. Ejecución del análisis econométrico

El script principal es:

- `code/econometrics/run_full_econometrics.py`

Ejecución:

```powershell
& .\code\.venv\Scripts\python.exe .\code\econometrics\run_full_econometrics.py
```

El pipeline:

1. Lee `merged_data` desde PostgreSQL.
2. Carga la cartografía censal nacional.
3. Recorre las carpetas regionales de Airbnb.
4. Construye los bloques de presencia, financiero y econométrico.
5. Agrega la información a nivel de sección censal.
6. Calcula indicadores como presión turística demográfica, tasa de absorción, variación del alquiler, `Rent Gap` y profesionalización.
7. Estima modelos regionales y nacionales.
8. Guarda tablas, gráficos y diagnósticos en `code/econometrics/full_analysis/`.

## 9. Salidas que genera el proyecto

### 9.1. Econometría

Los resultados del análisis se guardan en:

- `code/econometrics/full_analysis/`

Entre los archivos generados aparecen, según el territorio:

- ficheros de análisis y regresión listos para revisión
- resúmenes de los modelos
- coeficientes estimados
- tablas de indicadores
- mapas de correlación
- gráficos de distribución y regresión
- diagnósticos adicionales

### 9.2. Visualizador

El visualizador no genera una carpeta final equivalente a `full_analysis`, sino que trabaja sobre las tablas de PostgreSQL y sobre la interfaz del frontend.

## 10. Problemas habituales

### 10.1. El ETL no encuentra los datos

Suele deberse a una de estas tres causas:

- el archivo no está en la carpeta correcta
- el nombre no coincide exactamente con el esperado
- se ha descargado un formato distinto del que consume el script

### 10.2. El backend arranca pero no devuelve geometrías

Conviene revisar:

- que `public.secciones_censales` existe
- que PostGIS está activo
- que el `.env` apunta a la base correcta

### 10.3. El script econométrico no puede leer `merged_data`

Conviene revisar:

- el contenido del `.env`
- la existencia real de `merged_data`
- los permisos del usuario de PostgreSQL

### 10.4. El visualizador va algo lento

Es normal hasta cierto punto. El proyecto trabaja a nivel de sección censal y eso obliga a mover bastante detalle territorial.

## 11. Stack principal

Aunque lo importante para empezar es el flujo de ejecución, estas son las herramientas principales del proyecto:

- Python
- pandas
- GeoPandas
- NumPy
- statsmodels
- scikit-learn
- matplotlib
- seaborn
- SQLAlchemy
- PostgreSQL
- PostGIS
- FastAPI
- React
- Vite
- TypeScript

## 12. Cierre

Este repositorio está pensado como base técnica reproducible del TFG. Si se actualizan los datos, la base de datos o el código, conviene mantener alineados:

- los archivos descargados en `data/used_data/`
- las tablas cargadas en PostgreSQL
- las salidas de `code/econometrics/full_analysis/`
- la configuración del visualizador

La trazabilidad entre datos, procesamiento, análisis y visualización forma parte del valor del proyecto.
