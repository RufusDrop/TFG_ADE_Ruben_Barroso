import os
from pathlib import Path
from typing import Dict, List, Tuple

import geopandas as gpd
import matplotlib
# El script se ejecuta por lotes, asi que matplotlib debe usar un backend no interactivo.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import statsmodels.api as sm
import statsmodels.formula.api as smf
from dotenv import load_dotenv
from sklearn.preprocessing import StandardScaler
from sqlalchemy import create_engine, text
from statsmodels.stats.diagnostic import het_breuschpagan, het_white
from statsmodels.stats.outliers_influence import OLSInfluence, variance_inflation_factor
from statsmodels.stats.stattools import jarque_bera


sns.set_theme(style="whitegrid")


def get_base_dir() -> Path:
    """Obtiene la raiz del proyecto a partir de la ubicacion de este script."""
    return Path(__file__).resolve().parents[2]


BASE_DIR = get_base_dir()
AIRBNB_ROOT = BASE_DIR / "data" / "used_data" / "airbnb_data"
SHP_PATH = BASE_DIR / "data" / "used_data" / "spatial_mapping_data" / "SECC_CE_20230101.shp"
OUTPUT_DIR = BASE_DIR / "code" / "econometrics" / "full_analysis"
REGIONAL_DIR = OUTPUT_DIR / "regional"
NATIONAL_DIR = OUTPUT_DIR / "national"
ADVANCED_DIR = OUTPUT_DIR / "advanced_diagnostics"


def ensure_output_dirs() -> None:
    """Crea la estructura de salida para que el resto del pipeline pueda escribir sin fallos."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REGIONAL_DIR.mkdir(parents=True, exist_ok=True)
    NATIONAL_DIR.mkdir(parents=True, exist_ok=True)
    ADVANCED_DIR.mkdir(parents=True, exist_ok=True)


def get_engine():
    """Construye la conexion a PostgreSQL usando las credenciales del .env local."""
    load_dotenv(dotenv_path=BASE_DIR / ".env")
    return create_engine(
        "postgresql://{user}:{pwd}@{host}:{port}/{db}".format(
            user=os.getenv("DB_USER"),
            pwd=os.getenv("DB_PASSWORD"),
            host=os.getenv("DB_HOST"),
            port=os.getenv("DB_PORT"),
            db=os.getenv("DB_NAME"),
        )
    )


def load_master_data(engine) -> pd.DataFrame:
    """
    Carga la base territorial oficial sobre la que se apoya todo el analisis.

    En esta tabla quedan alineados, a nivel de CUSEC, los agregados de Airbnb,
    la estructura residencial, la renta y los indicadores de alquiler.
    """
    with engine.connect() as conn:
        df_master = pd.read_sql(text("SELECT * FROM merged_data"), conn)
    # CUSEC funciona como identificador, no como numero, asi que hay que conservar los ceros iniciales.
    df_master["cusec"] = df_master["cusec"].astype(str).str.zfill(10)
    num_cols = [
        "total_viviendas",
        "viviendas_principales",
        "viviendas_no_principales",
        "poblacion_total",
        "alqm2_23",
        "alqm2_24",
        "slvm2_23",
        "slvm2_24",
        "renta_media_hogar",
    ]
    for c in num_cols:
        df_master[c] = pd.to_numeric(df_master[c], errors="coerce")
    return df_master


def load_census_shapefile() -> gpd.GeoDataFrame:
    """Carga la cartografia censal nacional y la pasa al CRS de trabajo."""
    gdf = gpd.read_file(SHP_PATH)
    gdf["CUSEC"] = gdf["CUSEC"].astype(str).str.zfill(10)
    return gdf.to_crs(epsg=25830)


def list_regions() -> List[str]:
    """Detecta todas las carpetas regionales de Airbnb disponibles para el procesamiento."""
    regions = [p.name for p in AIRBNB_ROOT.iterdir() if p.is_dir()]
    return sorted(regions)


def build_host_listing_exposure(df: pd.DataFrame) -> pd.Series:
    """
    Reconstruye una unica medida de exposicion del anfitrion usando el campo disponible.

    Las extracciones de Inside Airbnb no siempre traen el mismo nombre de columna,
    por eso se prueban varias alternativas compatibles antes de darla por perdida.
    """
    host_exposure = pd.Series(np.nan, index=df.index, dtype=float)
    for col in [
        "calculated_host_listings_count",
        "host_listings_count",
        "host_total_listings_count",
    ]:
        if col in df.columns:
            host_exposure = host_exposure.fillna(pd.to_numeric(df[col], errors="coerce"))
    return host_exposure.clip(lower=1)


def prepare_airbnb_samples(csv_path: Path) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, int]]:
    """
    Prepara dos muestras de Airbnb a partir del mismo fichero bruto.

    1. Muestra de presencia: sirve para medir implantacion territorial.
    2. Muestra financiera: submuestra mas estricta, usada solo cuando los campos monetarios son validos.
    """
    df = pd.read_csv(csv_path, low_memory=False)
    raw_rows = len(df)

    # Se mantiene el filtro validado en Madrid: solo viviendas completas.
    df = df[df["room_type"] == "Entire home/apt"].copy()
    after_room_filter = len(df)

    # En algunas extracciones los importes llegan como texto, asi que primero se limpian y se convierten.
    df["price"] = pd.to_numeric(
        df["price"].astype(str).replace(r"[\$,]", "", regex=True), errors="coerce"
    )
    df["estimated_revenue_l365d"] = pd.to_numeric(df["estimated_revenue_l365d"], errors="coerce")
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    df["host_listing_exposure"] = build_host_listing_exposure(df)

    # Para la muestra de presencia basta con tener geometria valida e identificador del anuncio.
    # Esto permite conservar Barcelona y Girona en el analisis no financiero.
    df_presence = df[
        df["latitude"].notna()
        & df["longitude"].notna()
        & df["id"].notna()
    ].copy()
    df_presence["host_listing_exposure"] = df_presence["host_listing_exposure"].fillna(1).clip(lower=1)
    df_presence["is_multi_listing_host"] = (df_presence["host_listing_exposure"] > 1).astype(float)
    df_presence["is_highly_professional_host"] = (df_presence["host_listing_exposure"] > 5).astype(float)

    # La muestra financiera es mas exigente porque Rent_Gap no debe calcularse con importes nulos,
    # ausentes o claramente poco creibles.
    df_financial = df_presence[
        (df_presence["price"] >= 2)
        & (df_presence["estimated_revenue_l365d"] > 0)
    ].copy()
    after_presence_filters = len(df_presence)
    after_rational_filters = len(df_financial)

    stats = {
        "raw_rows": raw_rows,
        "after_room_filter": after_room_filter,
        "after_presence_filters": after_presence_filters,
        "after_rational_filters": after_rational_filters,
    }
    return df_presence, df_financial, stats


def make_airbnb_gdf(df_airbnb: pd.DataFrame) -> gpd.GeoDataFrame:
    """Convierte la tabla de Airbnb en puntos proyectados listos para el cruce espacial."""
    if df_airbnb.empty:
        return gpd.GeoDataFrame(
            df_airbnb.copy(),
            geometry=gpd.GeoSeries(index=df_airbnb.index, crs="EPSG:4326"),
            crs="EPSG:4326",
        ).to_crs(epsg=25830)
    gdf_airbnb = gpd.GeoDataFrame(
        df_airbnb,
        geometry=gpd.points_from_xy(df_airbnb["longitude"], df_airbnb["latitude"]),
        crs="EPSG:4326",
    )
    return gdf_airbnb.to_crs(epsg=25830)


def spatial_aggregate_presence(gdf_airbnb: gpd.GeoDataFrame, gdf_shp: gpd.GeoDataFrame) -> Tuple[pd.DataFrame, int]:
    """
    Cruza los anuncios de presencia con las secciones censales y los agrega por CUSEC.

    Este paso transforma la localizacion puntual de cada anuncio en una medida por seccion
    comparable con las variables residenciales y socioeconomicas oficiales.
    """
    if gdf_airbnb.empty:
        return (
            pd.DataFrame(
                columns=[
                    "CUSEC",
                    "vut_count",
                    "host_listing_exposure_median",
                    "share_multi_listing_hosts",
                    "share_highly_professional_hosts",
                ]
            ),
            0,
        )
    # El inner join es intencionado: si un punto no cae en ninguna seccion censal,
    # no debe seguir adelante como si tuviera contexto territorial.
    joined = gpd.sjoin(gdf_airbnb, gdf_shp[["CUSEC", "geometry"]], how="inner", predicate="intersects")
    agg = (
        joined.groupby("CUSEC")
        .agg(
            vut_count=("id", "count"),
            host_listing_exposure_median=("host_listing_exposure", "median"),
            share_multi_listing_hosts=("is_multi_listing_host", "mean"),
            share_highly_professional_hosts=("is_highly_professional_host", "mean"),
        )
        .reset_index()
    )
    return agg, len(joined)


def spatial_aggregate_financial(gdf_airbnb: gpd.GeoDataFrame, gdf_shp: gpd.GeoDataFrame) -> Tuple[pd.DataFrame, int]:
    """
    Agrega por CUSEC la submuestra monetaria de Airbnb.

    Para precio e ingreso estimado se usan medianas, con el fin de reducir el peso
    de valores extremos o anuncios atipicos.
    """
    if gdf_airbnb.empty:
        return (
            pd.DataFrame(
                columns=[
                    "CUSEC",
                    "financial_listing_count",
                    "avg_price",
                    "avg_revenue_l365",
                ]
            ),
            0,
        )
    joined = gpd.sjoin(gdf_airbnb, gdf_shp[["CUSEC", "geometry"]], how="inner", predicate="intersects")
    agg = (
        joined.groupby("CUSEC")
        .agg(
            financial_listing_count=("id", "count"),
            avg_price=("price", "median"),
            avg_revenue_l365=("estimated_revenue_l365d", "median"),
        )
        .reset_index()
    )
    return agg, len(joined)


def build_analysis_dataframe(
    df_master: pd.DataFrame,
    airbnb_presence_agg: pd.DataFrame,
    airbnb_financial_agg: pd.DataFrame,
    region_name: str,
) -> pd.DataFrame:
    """
    Une los datos oficiales por seccion con los agregados de Airbnb y calcula los indicadores principales.

    Las medidas de presencia existen para todas las secciones con cruce espacial valido,
    mientras que las financieras solo aparecen cuando sobrevive la submuestra monetaria.
    """
    if airbnb_presence_agg.empty:
        return pd.DataFrame()

    # Solo se conservan las filas oficiales de las secciones donde se ha observado presencia de Airbnb.
    region_cusec = airbnb_presence_agg["CUSEC"].astype(str).unique().tolist()
    df_region = df_master[df_master["cusec"].isin(region_cusec)].copy()

    presence_agg = airbnb_presence_agg.rename(columns={"CUSEC": "cusec"})
    financial_agg = airbnb_financial_agg.rename(columns={"CUSEC": "cusec"})

    df_analisis = df_region.merge(presence_agg, on="cusec", how="left")
    df_analisis = df_analisis.merge(financial_agg, on="cusec", how="left")
    df_analisis["region"] = region_name
    df_analisis["vut_count"] = df_analisis["vut_count"].fillna(0)
    df_analisis["financial_listing_count"] = df_analisis["financial_listing_count"].fillna(0)
    df_analisis["has_financial_data"] = (df_analisis["financial_listing_count"] > 0).astype(int)
    df_analisis["financial_listing_share"] = np.where(
        df_analisis["vut_count"] > 0,
        df_analisis["financial_listing_count"] / df_analisis["vut_count"],
        np.nan,
    )

    # Estos indicadores se calculan despues del merge porque necesitan convivir en la misma
    # unidad territorial: numeradores de Airbnb y denominadores oficiales.
    df_analisis["PTD"] = np.where(
        df_analisis["poblacion_total"] > 0,
        (df_analisis["vut_count"] / df_analisis["poblacion_total"]) * 1000,
        np.nan,
    )
    df_analisis["TAO"] = np.where(
        df_analisis["total_viviendas"] > 0,
        df_analisis["vut_count"] / df_analisis["total_viviendas"],
        np.nan,
    )
    df_analisis["Var_Precio_Alquiler"] = np.where(
        df_analisis["alqm2_23"] > 0,
        (df_analisis["alqm2_24"] - df_analisis["alqm2_23"]) / df_analisis["alqm2_23"],
        np.nan,
    )
    df_analisis["arrendamiento_anual_teorico"] = df_analisis["alqm2_23"] * df_analisis["slvm2_23"] * 12
    df_analisis["Rent_Gap"] = np.where(
        (df_analisis["arrendamiento_anual_teorico"] > 0) & df_analisis["avg_revenue_l365"].notna(),
        df_analisis["avg_revenue_l365"] / df_analisis["arrendamiento_anual_teorico"],
        np.nan,
    )
    # Este ratio no entra en la especificacion base, pero ayuda a interpretar
    # si Airbnb tiende a concentrarse en parque principal o no principal.
    df_analisis["ratio_vivienda_no_principal"] = np.where(
        df_analisis["viviendas_principales"] > 0,
        df_analisis["viviendas_no_principales"] / df_analisis["viviendas_principales"],
        np.nan,
    )
    # El logaritmo de la renta reduce la asimetria y evita que las diferencias muy grandes pesen en exceso.
    df_analisis["log_renta"] = np.log(df_analisis["renta_media_hogar"].replace(0, np.nan))

    return df_analisis


def prepare_regression_data(df_analisis: pd.DataFrame) -> pd.DataFrame:
    """
    Construye la muestra lista para regresion a partir de la tabla amplia de analisis.

    La idea es que la muestra econometrica quede definida por las variables que exigen
    los modelos y no por la disponibilidad de todos los campos del dataset completo.
    """
    if df_analisis.empty:
        return pd.DataFrame()
    required_cols = [
        "Var_Precio_Alquiler",
        "PTD",
        "log_renta",
        "viviendas_principales",
        "viviendas_no_principales",
    ]
    df_reg = df_analisis.copy()
    df_reg[required_cols] = df_reg[required_cols].replace([np.inf, -np.inf], np.nan)
    df_reg = df_reg.dropna(subset=required_cols)

    # Estandarizar las explicativas facilita comparar coeficientes y ayuda cuando cada variable
    # esta medida en escalas muy distintas.
    cols_to_scale = [
        "PTD",
        "log_renta",
        "viviendas_principales",
        "viviendas_no_principales",
    ]
    optional_scale_cols = [
        "share_multi_listing_hosts",
        "share_highly_professional_hosts",
    ]
    cols_to_scale.extend(
        [c for c in optional_scale_cols if c in df_reg.columns and df_reg[c].notna().all()]
    )
    if cols_to_scale:
        df_reg[cols_to_scale] = df_reg[cols_to_scale].replace([np.inf, -np.inf], np.nan)
        df_reg = df_reg.dropna(subset=cols_to_scale)
    if df_reg.empty:
        # Aunque el resultado quede vacio, se devuelven las columnas esperadas para no complicar el codigo posterior.
        for c in cols_to_scale:
            df_reg[c + "_std"] = np.nan
        return df_reg
    scaler = StandardScaler()
    df_reg[[c + "_std" for c in cols_to_scale]] = scaler.fit_transform(df_reg[cols_to_scale])

    return df_reg


def run_models(df_reg: pd.DataFrame):
    """
    Estima los dos modelos base con errores robustos HC3.

    Se exige un tamano minimo de muestra para no forzar estimaciones regionales
    demasiado inestables con muy pocas observaciones.
    """
    if len(df_reg) < 8:
        return None, None

    mod_a = smf.ols(
        "vut_count ~ viviendas_principales_std + viviendas_no_principales_std + log_renta_std",
        data=df_reg,
    ).fit(cov_type="HC3")

    mod_b = smf.ols(
        "Var_Precio_Alquiler ~ PTD_std + log_renta_std",
        data=df_reg,
    ).fit(cov_type="HC3")
    return mod_a, mod_b


def safe_weighted_section_mean(df: pd.DataFrame, value_col: str) -> float:
    """Calcula medias por seccion ponderadas por numero de anuncios cuando tiene sentido descriptivo."""
    if value_col not in df.columns or "vut_count" not in df.columns:
        return np.nan
    tmp = df[[value_col, "vut_count"]].replace([np.inf, -np.inf], np.nan).dropna()
    tmp = tmp[tmp["vut_count"] > 0]
    if tmp.empty:
        return np.nan
    return float(np.average(tmp[value_col], weights=tmp["vut_count"]))


def compute_kpi_summary(region: str, df_analisis: pd.DataFrame, df_reg: pd.DataFrame, mod_a, mod_b) -> pd.DataFrame:
    """
    Resume los principales resultados descriptivos y econometricos de un territorio.

    La tabla mezcla cobertura, intensidad, profesionalizacion y resultados de los modelos
    para poder revisar cada ambito sin abrir todos los ficheros por separado.
    """
    beta_principal = mod_a.params.get("viviendas_principales_std", np.nan) if mod_a is not None else np.nan
    beta_no_principal = mod_a.params.get("viviendas_no_principales_std", np.nan) if mod_a is not None else np.nan
    elasticidad_ptd = mod_b.params.get("PTD_std", np.nan) if mod_b is not None else np.nan
    total_presence_listings = df_analisis["vut_count"].sum(skipna=True)
    total_financial_listings = df_analisis["financial_listing_count"].sum(skipna=True)

    # ICA se usa como una heuristica compacta. No es un parametro estructural,
    # pero sirve para resumir hacia que tipo de parque apunta con mas fuerza la senal territorial.
    ica_score = beta_no_principal - abs(beta_principal) if pd.notna(beta_principal) and pd.notna(beta_no_principal) else np.nan
    ica_label = (
        "Activacion" if pd.notna(ica_score) and ica_score > 0 else "Canibalizacion"
        if pd.notna(ica_score)
        else "No estimable"
    )

    summary = pd.DataFrame(
        [
            {
                "region": region,
                "n_sections_analysis": len(df_analisis),
                "n_sections_regression": len(df_reg),
                "n_sections_financial": int((df_analisis["financial_listing_count"] > 0).sum()),
                "n_listings_presence_total": total_presence_listings,
                "n_listings_financial_total": total_financial_listings,
                "financial_listing_share_total": (
                    total_financial_listings / total_presence_listings if total_presence_listings else np.nan
                ),
                "PTD_median": df_analisis["PTD"].median(skipna=True),
                "TAO_median": df_analisis["TAO"].median(skipna=True),
                "Rent_Gap_median": df_analisis["Rent_Gap"].median(skipna=True),
                "host_listing_exposure_median": df_analisis["host_listing_exposure_median"].median(skipna=True),
                "share_multi_listing_hosts_weighted": safe_weighted_section_mean(
                    df_analisis, "share_multi_listing_hosts"
                ),
                "share_highly_professional_hosts_weighted": safe_weighted_section_mean(
                    df_analisis, "share_highly_professional_hosts"
                ),
                "ICA_beta_viviendas_principales_std": beta_principal,
                "ICA_beta_viviendas_no_principales_std": beta_no_principal,
                "ICA_score": ica_score,
                "ICA_label": ica_label,
                "Elasticidad_PTD_std": elasticidad_ptd,
                "Elasticidad_pvalue": mod_b.pvalues.get("PTD_std", np.nan) if mod_b is not None else np.nan,
                "Modelo_A_R2": mod_a.rsquared if mod_a is not None else np.nan,
                "Modelo_B_R2": mod_b.rsquared if mod_b is not None else np.nan,
            }
        ]
    )
    return summary


def save_model_outputs(output_dir: Path, mod_a, mod_b) -> None:
    """Guarda los resumenes de los modelos y sus tablas de coeficientes en formato legible."""
    if mod_a is None or mod_b is None:
        (output_dir / "model_a_summary.txt").write_text(
            "Modelo A no estimable por muestra insuficiente o datos no validos para regresion.",
            encoding="utf-8",
        )
        (output_dir / "model_b_summary.txt").write_text(
            "Modelo B no estimable por muestra insuficiente o datos no validos para regresion.",
            encoding="utf-8",
        )
        return

    (output_dir / "model_a_summary.txt").write_text(str(mod_a.summary()), encoding="utf-8")
    (output_dir / "model_b_summary.txt").write_text(str(mod_b.summary()), encoding="utf-8")

    coef_a = mod_a.summary2().tables[1]
    coef_b = mod_b.summary2().tables[1]
    coef_a.to_csv(output_dir / "model_a_coefficients.csv", sep=";", decimal=",")
    coef_b.to_csv(output_dir / "model_b_coefficients.csv", sep=";", decimal=",")


def _save_figure(fig, path: Path) -> None:
    """Aplica la misma configuracion de exportacion a todas las figuras para que sean comparables."""
    fig.tight_layout()
    fig.savefig(path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_correlation_heatmap(df: pd.DataFrame, output_dir: Path, prefix: str) -> None:
    """
    Guarda una matriz amplia de correlaciones para lectura exploratoria.

    No sustituye a las regresiones, pero ayuda mucho a detectar patrones,
    cambios de signo y relaciones llamativas antes o despues de estimar.
    """
    candidate_cols = [
        "vut_count",
        "PTD",
        "TAO",
        "Rent_Gap",
        "Var_Precio_Alquiler",
        "renta_media_hogar",
        "viviendas_principales",
        "viviendas_no_principales",
        "share_multi_listing_hosts",
        "share_highly_professional_hosts",
    ]
    cols = [c for c in candidate_cols if c in df.columns and df[c].notna().sum() >= 3]
    if len(cols) < 2:
        return
    corr_data = df[cols].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    corr = corr_data.corr(numeric_only=True)
    if corr.empty:
        return

    fig_width = max(10, len(cols) * 0.9)
    fig_height = max(7, len(cols) * 0.7)
    fig, ax = plt.subplots(figsize=(fig_width, fig_height))
    sns.heatmap(corr, annot=True, fmt=".2f", cmap="RdBu_r", center=0, ax=ax)
    ax.set_title(f"{prefix} - Correlation Heatmap")
    _save_figure(fig, output_dir / f"{prefix.lower()}_correlation_heatmap.png")


def plot_regression_scatters(df: pd.DataFrame, output_dir: Path, prefix: str) -> None:
    """Exporta los dos graficos bivariantes mas vinculados con las hipotesis del trabajo."""
    d1 = (
        df[["Rent_Gap", "TAO"]]
        .apply(pd.to_numeric, errors="coerce")
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )
    if len(d1) >= 3:
        fig, ax = plt.subplots(figsize=(9, 6))
        # Es un grafico descriptivo: sirve para ver la pendiente y la dispersion de un vistazo.
        sns.regplot(data=d1, x="Rent_Gap", y="TAO", scatter_kws={"alpha": 0.45, "s": 28}, line_kws={"color": "#b22222"}, ax=ax)
        ax.set_title(f"{prefix} - Rent Gap vs TAO")
        ax.set_xlabel("Rent Gap")
        ax.set_ylabel("TAO")
        _save_figure(fig, output_dir / f"{prefix.lower()}_rentgap_vs_tao_regplot.png")

    d2 = (
        df[["PTD", "Var_Precio_Alquiler"]]
        .apply(pd.to_numeric, errors="coerce")
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )
    if len(d2) >= 3:
        fig, ax = plt.subplots(figsize=(9, 6))
        sns.regplot(
            data=d2,
            x="PTD",
            y="Var_Precio_Alquiler",
            scatter_kws={"alpha": 0.45, "s": 28},
            line_kws={"color": "#0b5fa5"},
            ax=ax,
        )
        ax.set_title(f"{prefix} - PTD vs Var_Precio_Alquiler")
        ax.set_xlabel("PTD")
        ax.set_ylabel("Var_Precio_Alquiler")
        _save_figure(fig, output_dir / f"{prefix.lower()}_ptd_vs_var_precio_regplot.png")


def plot_income_distribution(df: pd.DataFrame, output_dir: Path, prefix: str) -> None:
    """
    Compara la distribucion de renta entre secciones con menor y mayor PTD.

    El corte se hace en la mediana para que cada territorio se evalue respecto a su propia
    intensidad observada y no frente a un umbral externo arbitrario.
    """
    data = (
        df[["PTD", "renta_media_hogar"]]
        .apply(pd.to_numeric, errors="coerce")
        .replace([np.inf, -np.inf], np.nan)
        .dropna()
    )
    if len(data) < 4:
        return

    threshold = data["PTD"].median()
    data = data.assign(
        densidad_airbnb=np.where(data["PTD"] >= threshold, "Alta densidad Airbnb", "Baja densidad Airbnb")
    )

    fig, ax = plt.subplots(figsize=(9, 6))
    sns.boxplot(
        data=data,
        x="densidad_airbnb",
        y="renta_media_hogar",
        hue="densidad_airbnb",
        dodge=False,
        palette=["#1f77b4", "#ff7f0e"],
        ax=ax,
    )
    leg = ax.get_legend()
    if leg is not None:
        leg.remove()
    ax.set_title(f"{prefix} - Renta por densidad Airbnb (boxplot)")
    ax.set_xlabel("")
    ax.set_ylabel("Renta media hogar")
    _save_figure(fig, output_dir / f"{prefix.lower()}_renta_boxplot_densidad.png")

    fig, ax = plt.subplots(figsize=(9, 6))
    sns.violinplot(
        data=data,
        x="densidad_airbnb",
        y="renta_media_hogar",
        hue="densidad_airbnb",
        dodge=False,
        palette=["#1f77b4", "#ff7f0e"],
        cut=0,
        ax=ax,
    )
    leg = ax.get_legend()
    if leg is not None:
        leg.remove()
    ax.set_title(f"{prefix} - Renta por densidad Airbnb (violin)")
    ax.set_xlabel("")
    ax.set_ylabel("Renta media hogar")
    _save_figure(fig, output_dir / f"{prefix.lower()}_renta_violin_densidad.png")


def run_region_pipeline(
    region: str,
    df_master: pd.DataFrame,
    gdf_shp: gpd.GeoDataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Ejecuta el flujo completo de una region, desde el CSV bruto de Airbnb hasta los resultados guardados.

    Esta funcion es el nucleo regional del script: aqui se hacen la limpieza, el cruce espacial,
    la construccion de indicadores, los modelos base, los graficos y el registro de proceso.
    """
    region_dir = REGIONAL_DIR / region
    region_dir.mkdir(parents=True, exist_ok=True)

    csv_path = AIRBNB_ROOT / region / "listings.csv"
    df_presence, df_financial, stats = prepare_airbnb_samples(csv_path)
    # Presencia y finanzas se trabajan en paralelo porque responden a preguntas distintas.
    gdf_presence = make_airbnb_gdf(df_presence)
    gdf_financial = make_airbnb_gdf(df_financial)
    airbnb_presence_agg, presence_joined_count = spatial_aggregate_presence(gdf_presence, gdf_shp)
    airbnb_financial_agg, financial_joined_count = spatial_aggregate_financial(gdf_financial, gdf_shp)

    df_analisis = build_analysis_dataframe(
        df_master=df_master,
        airbnb_presence_agg=airbnb_presence_agg,
        airbnb_financial_agg=airbnb_financial_agg,
        region_name=region,
    )
    # La muestra de regresion sale de la tabla amplia ya construida; no nace de un ETL distinto.
    df_reg = prepare_regression_data(df_analisis)
    try:
        mod_a, mod_b = run_models(df_reg)
    except Exception:
        # Si una region no da para estimar, el resto del proceso no debe detenerse.
        mod_a, mod_b = None, None
    kpi_summary = compute_kpi_summary(region, df_analisis, df_reg, mod_a, mod_b)

    # Se guardan tanto la tabla completa de analisis como la muestra ya lista para regresion.
    df_analisis.to_csv(region_dir / f"{region.lower()}_analysis_data.csv", sep=";", decimal=",", index=False)
    df_reg.to_csv(region_dir / f"{region.lower()}_regression_data.csv", sep=";", decimal=",", index=False)
    kpi_summary.to_csv(region_dir / f"{region.lower()}_kpis_summary.csv", sep=";", decimal=",", index=False)
    save_model_outputs(region_dir, mod_a, mod_b)

    plot_correlation_heatmap(df_analisis, region_dir, region)
    plot_regression_scatters(df_analisis, region_dir, region)
    plot_income_distribution(df_analisis, region_dir, region)

    # Este log deja trazado rapido de lo ocurrido y luego se reutiliza en las auditorias de seleccion y CRS.
    pd.DataFrame(
        [
            {
                "region": region,
                **stats,
                "spatial_join_rows": financial_joined_count,
                "presence_spatial_join_rows": presence_joined_count,
                "financial_spatial_join_rows": financial_joined_count,
                "sections_with_airbnb": len(airbnb_presence_agg),
                "sections_with_airbnb_presence": len(airbnb_presence_agg),
                "sections_with_airbnb_financial": len(airbnb_financial_agg),
                "regression_rows": len(df_reg),
                "models_estimable": int(mod_a is not None and mod_b is not None),
            }
        ]
    ).to_csv(
        region_dir / f"{region.lower()}_processing_log.csv",
        sep=";",
        decimal=",",
        index=False,
    )

    return df_analisis, df_reg, kpi_summary


def run_national_pipeline(all_analysis: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Repite la misma logica sobre la tabla agregada para obtener el bloque nacional.

    La etapa nacional replica la regional para que los resultados sigan siendo comparables
    entre escalas.
    """
    NATIONAL_DIR.mkdir(parents=True, exist_ok=True)

    df_national = all_analysis.copy()
    df_reg = prepare_regression_data(df_national)
    try:
        mod_a, mod_b = run_models(df_reg)
    except Exception:
        mod_a, mod_b = None, None
    kpi_summary = compute_kpi_summary("NATIONAL", df_national, df_reg, mod_a, mod_b)

    df_national.to_csv(NATIONAL_DIR / "national_analysis_data.csv", sep=";", decimal=",", index=False)
    df_reg.to_csv(NATIONAL_DIR / "national_regression_data.csv", sep=";", decimal=",", index=False)
    kpi_summary.to_csv(NATIONAL_DIR / "national_kpis_summary.csv", sep=";", decimal=",", index=False)
    save_model_outputs(NATIONAL_DIR, mod_a, mod_b)

    plot_correlation_heatmap(df_national, NATIONAL_DIR, "NATIONAL")
    plot_regression_scatters(df_national, NATIONAL_DIR, "NATIONAL")
    plot_income_distribution(df_national, NATIONAL_DIR, "NATIONAL")

    return df_reg, kpi_summary


def _as_float(value, default=np.nan) -> float:
    """Convierte de forma segura a float los valores de auditoria que llegan desde CSV."""
    try:
        if pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def audit_airbnb_inputs(gdf_shp: gpd.GeoDataFrame) -> pd.DataFrame:
    """
    Audita, region por region, los datos brutos de Airbnb antes de mezclarlos con la base oficial.

    Sirve sobre todo para distinguir entre problemas de origen del dato y problemas
    de procesamiento espacial, como paso con los campos monetarios de Barcelona y Girona.
    """
    rows = []
    for region in list_regions():
        csv_path = AIRBNB_ROOT / region / "listings.csv"
        df = pd.read_csv(csv_path, low_memory=False)
        raw_rows = len(df)
        df_entire = df[df["room_type"] == "Entire home/apt"].copy()
        entire_rows = len(df_entire)

        price = pd.to_numeric(df_entire["price"].astype(str).replace(r"[\$,]", "", regex=True), errors="coerce")
        revenue = pd.to_numeric(df_entire["estimated_revenue_l365d"], errors="coerce")
        lat = pd.to_numeric(df_entire["latitude"], errors="coerce")
        lon = pd.to_numeric(df_entire["longitude"], errors="coerce")
        host_exposure = build_host_listing_exposure(df_entire)
        valid_coords = lat.notna() & lon.notna() & df_entire["id"].notna()
        strict_financial = (price >= 2) & (revenue > 0) & valid_coords
        valid_host_exposure = host_exposure.loc[valid_coords].fillna(1).clip(lower=1)

        # Se repite aqui un cruce espacial ligero para ver si el problema viene de la geometria
        # y del CRS o, en cambio, de campos incompletos en el origen.
        spatial_join_no_finance_rows = 0
        spatial_join_no_finance_sections = 0
        if valid_coords.any():
            gdf_presence = gpd.GeoDataFrame(
                df_entire.loc[valid_coords].copy(),
                geometry=gpd.points_from_xy(lon.loc[valid_coords], lat.loc[valid_coords]),
                crs="EPSG:4326",
            ).to_crs(epsg=25830)
            joined_presence = gpd.sjoin(
                gdf_presence,
                gdf_shp[["CUSEC", "geometry"]],
                how="inner",
                predicate="intersects",
            )
            spatial_join_no_finance_rows = len(joined_presence)
            spatial_join_no_finance_sections = joined_presence["CUSEC"].nunique()

        rows.append(
            {
                "region": region,
                "raw_rows": raw_rows,
                "entire_home_rows": entire_rows,
                "entire_valid_coords_rows": int(valid_coords.sum()),
                "price_non_null_rows": int(price.notna().sum()),
                "revenue_non_null_rows": int(revenue.notna().sum()),
                "price_revenue_both_null_rows": int((price.isna() & revenue.isna()).sum()),
                "price_zero_rows": int((price == 0).sum()),
                "revenue_zero_rows": int((revenue == 0).sum()),
                "strict_financial_rows": int(strict_financial.sum()),
                "strict_financial_share_entire": strict_financial.sum() / entire_rows if entire_rows else np.nan,
                "host_listing_exposure_median_presence": valid_host_exposure.median(skipna=True),
                "share_multi_listing_hosts_presence": (valid_host_exposure > 1).mean() if len(valid_host_exposure) else np.nan,
                "share_highly_professional_hosts_presence": (valid_host_exposure > 5).mean() if len(valid_host_exposure) else np.nan,
                "spatial_join_no_finance_rows": spatial_join_no_finance_rows,
                "spatial_join_no_finance_sections": spatial_join_no_finance_sections,
            }
        )
    return pd.DataFrame(rows)


def compute_selection_bias(
    df_master: pd.DataFrame,
    all_analysis: pd.DataFrame,
    national_regression: pd.DataFrame,
) -> pd.DataFrame:
    """
    Compara las muestras observadas con el marco oficial completo.

    El objetivo no es corregir la seleccion aqui, sino dejar medible y visible su magnitud.
    """
    master = df_master.drop_duplicates("cusec").copy()
    analysis = all_analysis.drop_duplicates("cusec").copy()
    financial = all_analysis[all_analysis["financial_listing_count"] > 0].drop_duplicates("cusec").copy()
    regression = national_regression.drop_duplicates("cusec").copy()

    metrics = [
        ("sections", "cusec", "count"),
        ("poblacion_total", "poblacion_total", "sum"),
        ("total_viviendas", "total_viviendas", "sum"),
        ("median_renta_media_hogar", "renta_media_hogar", "median"),
        ("median_alqm2_23", "alqm2_23", "median"),
        ("median_alqm2_24", "alqm2_24", "median"),
    ]
    rows = []
    for metric, col, agg in metrics:
        universe_value = getattr(master[col], agg)() if agg != "count" else master[col].count()
        analysis_value = getattr(analysis[col], agg)() if agg != "count" else analysis[col].count()
        financial_value = getattr(financial[col], agg)() if agg != "count" else financial[col].count()
        regression_value = getattr(regression[col], agg)() if agg != "count" else regression[col].count()
        rows.append(
            {
                "metric": metric,
                "reference_frame_merged_data": universe_value,
                "analysis_sample_presence": analysis_value,
                "analysis_sample_financial": financial_value,
                "regression_sample": regression_value,
                "presence_share_of_reference": analysis_value / universe_value if universe_value else np.nan,
                "financial_share_of_reference": financial_value / universe_value if universe_value else np.nan,
                "regression_share_of_reference": regression_value / universe_value if universe_value else np.nan,
            }
        )
    return pd.DataFrame(rows)


def compute_spatial_join_audit() -> pd.DataFrame:
    """Reconstruye las tasas de emparejamiento espacial por region a partir de los logs guardados."""
    rows = []
    for region in list_regions():
        log_path = REGIONAL_DIR / region / f"{region.lower()}_processing_log.csv"
        if not log_path.exists():
            continue
        log = pd.read_csv(log_path, sep=";", decimal=",")
        if log.empty:
            continue
        item = log.iloc[0].to_dict()
        after_presence_filters = _as_float(item.get("after_presence_filters"), 0)
        after_financial_filters = _as_float(item.get("after_rational_filters"), 0)
        presence_joined = _as_float(item.get("presence_spatial_join_rows"), 0)
        financial_joined = _as_float(item.get("financial_spatial_join_rows"), 0)
        rows.append(
            {
                "region": region,
                "airbnb_crs_input": "EPSG:4326",
                "working_crs": "EPSG:25830",
                "after_presence_filters": after_presence_filters,
                "presence_spatial_join_rows": presence_joined,
                "presence_spatial_join_match_rate": (
                    presence_joined / after_presence_filters if after_presence_filters else np.nan
                ),
                "presence_spatial_join_unmatched_rows": after_presence_filters - presence_joined,
                "after_financial_filters": after_financial_filters,
                "financial_spatial_join_rows": financial_joined,
                "financial_spatial_join_match_rate": (
                    financial_joined / after_financial_filters if after_financial_filters else np.nan
                ),
                "financial_spatial_join_unmatched_rows": after_financial_filters - financial_joined,
            }
        )
    return pd.DataFrame(rows)


def add_alternative_variables(df_reg: pd.DataFrame) -> pd.DataFrame:
    """
    Crea variables transformadas que solo se usan en las comprobaciones de robustez.

    Se usa log1p porque tanto los conteos como las densidades pueden tomar valor cero.
    """
    df = df_reg.copy()
    df["log1p_vut_count"] = np.log1p(df["vut_count"])
    df["log1p_PTD"] = np.log1p(df["PTD"].clip(lower=0))
    if len(df) > 0:
        scaler = StandardScaler()
        df[["log1p_PTD_std"]] = scaler.fit_transform(df[["log1p_PTD"]])
    else:
        df["log1p_PTD_std"] = np.nan
    return df


def model_formulas(scope: str, df_reg: pd.DataFrame) -> Dict[str, str]:
    """
    Reune en un solo sitio todas las especificaciones avanzadas.

    Tener las formulas aqui hace mas sencillo revisar que variantes se han estimado
    realmente y en que condiciones.
    """
    formulas = {
        "A_base_count_HC3": "vut_count ~ viviendas_principales_std + viviendas_no_principales_std + log_renta_std",
        "A_log1p_count_HC3": "log1p_vut_count ~ viviendas_principales_std + viviendas_no_principales_std + log_renta_std",
        "B_base_price_change_HC3": "Var_Precio_Alquiler ~ PTD_std + log_renta_std",
        "B_log1p_PTD_HC3": "Var_Precio_Alquiler ~ log1p_PTD_std + log_renta_std",
    }
    if (
        "share_multi_listing_hosts_std" in df_reg.columns
        and df_reg["share_multi_listing_hosts_std"].nunique(dropna=True) > 1
    ):
        # La profesionalizacion solo entra cuando de verdad existe y varia dentro de la muestra.
        formulas.update(
            {
                "A_professionalization_HC3": (
                    "vut_count ~ viviendas_principales_std + viviendas_no_principales_std + "
                    "log_renta_std + share_multi_listing_hosts_std"
                ),
                "B_professionalization_HC3": (
                    "Var_Precio_Alquiler ~ PTD_std + log_renta_std + share_multi_listing_hosts_std"
                ),
            }
        )
    if scope == "NATIONAL" and "region" in df_reg.columns and df_reg["region"].nunique() > 1:
        # Los efectos fijos y las interacciones solo tienen sentido cuando ya hay varias regiones agrupadas.
        formulas.update(
            {
                "A_region_fixed_effects_HC3": (
                    "vut_count ~ viviendas_principales_std + viviendas_no_principales_std + "
                    "log_renta_std + C(region)"
                ),
                "B_region_fixed_effects_HC3": "Var_Precio_Alquiler ~ PTD_std + log_renta_std + C(region)",
                "B_PTD_region_interactions_HC3": "Var_Precio_Alquiler ~ PTD_std * C(region) + log_renta_std",
            }
        )
    return formulas


def compute_vif(scope: str, model_key: str, plain_model) -> pd.DataFrame:
    """Calcula los factores de inflacion de la varianza para las especificaciones base."""
    names = plain_model.model.exog_names
    exog = plain_model.model.exog
    rows = []
    for idx, name in enumerate(names):
        if name == "Intercept":
            continue
        try:
            vif = variance_inflation_factor(exog, idx)
        except Exception:
            vif = np.nan
        rows.append({"scope": scope, "model_key": model_key, "variable": name, "VIF": vif})
    return pd.DataFrame(rows)


def fit_advanced_models(
    scope: str,
    df_reg: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Estima todas las variantes avanzadas y recoge sus diagnosticos en tablas ordenadas.

    Cada formula se ajusta dos veces: una con OLS simple para los diagnosticos clasicos
    y otra con HC3 para la inferencia que luego se reporta.
    """
    if len(df_reg) < 8:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    df_model = add_alternative_variables(df_reg)
    comparison_rows = []
    coefficient_rows = []
    diagnostic_rows = []
    vif_frames = []

    for model_key, formula in model_formulas(scope, df_model).items():
        try:
            # Muchos diagnosticos formales salen con mas comodidad del ajuste OLS simple,
            # mientras que HC3 es el que se toma como referencia para errores tipicos y p-valores.
            plain = smf.ols(formula, data=df_model).fit()
            robust = smf.ols(formula, data=df_model).fit(cov_type="HC3")
        except Exception as exc:
            comparison_rows.append(
                {
                    "scope": scope,
                    "model_key": model_key,
                    "formula": formula,
                    "estimable": 0,
                    "error": str(exc),
                }
            )
            continue

        # Primero se guardan las metricas globales para poder comparar modelos sin abrir los summaries.
        comparison_rows.append(
            {
                "scope": scope,
                "model_key": model_key,
                "formula": formula,
                "estimable": 1,
                "nobs": plain.nobs,
                "r2": plain.rsquared,
                "adj_r2": plain.rsquared_adj,
                "aic": plain.aic,
                "bic": plain.bic,
                "condition_number": plain.condition_number,
                "error": "",
            }
        )

        # Los coeficientes se exportan termino a termino para poder filtrarlos, graficarlos o citarlos despues.
        conf = robust.conf_int()
        for term in robust.params.index:
            coefficient_rows.append(
                {
                    "scope": scope,
                    "model_key": model_key,
                    "term": term,
                    "coef": robust.params.get(term, np.nan),
                    "std_err_HC3": robust.bse.get(term, np.nan),
                    "pvalue_HC3": robust.pvalues.get(term, np.nan),
                    "ci_low_HC3": conf.loc[term, 0] if term in conf.index else np.nan,
                    "ci_high_HC3": conf.loc[term, 1] if term in conf.index else np.nan,
                    }
            )

        # Aqui se calculan los contrastes y medidas de influencia que luego se usan
        # al interpretar los modelos.
        try:
            bp = het_breuschpagan(plain.resid, plain.model.exog)
            bp_pvalue = bp[1]
        except Exception:
            bp_pvalue = np.nan
        try:
            white = het_white(plain.resid, plain.model.exog)
            white_pvalue = white[1]
        except Exception:
            white_pvalue = np.nan
        try:
            jb_stat, jb_pvalue, skew, kurtosis = jarque_bera(plain.resid)
        except Exception:
            jb_stat, jb_pvalue, skew, kurtosis = np.nan, np.nan, np.nan, np.nan
        try:
            influence = OLSInfluence(plain)
            cooks = influence.cooks_distance[0]
            leverage = influence.hat_matrix_diag
            p = plain.df_model + 1
            n = plain.nobs
            max_cooks = np.nanmax(cooks)
            n_high_cooks = int(np.nansum(cooks > (4 / n)))
            max_leverage = np.nanmax(leverage)
            n_high_leverage = int(np.nansum(leverage > ((2 * p) / n)))
        except Exception:
            max_cooks, n_high_cooks, max_leverage, n_high_leverage = np.nan, np.nan, np.nan, np.nan

        diagnostic_rows.append(
            {
                "scope": scope,
                "model_key": model_key,
                "breusch_pagan_pvalue": bp_pvalue,
                "white_pvalue": white_pvalue,
                "jarque_bera_pvalue": jb_pvalue,
                "resid_skew": skew,
                "resid_kurtosis": kurtosis,
                "max_cooks_d": max_cooks,
                "n_cooks_d_gt_4_over_n": n_high_cooks,
                "max_leverage": max_leverage,
                "n_leverage_gt_2p_over_n": n_high_leverage,
            }
        )
        if model_key in {"A_base_count_HC3", "B_base_price_change_HC3"}:
            # El VIF se calcula en las especificaciones base, que son las primeras que se leen e interpretan.
            vif_frames.append(compute_vif(scope, model_key, plain))

    vif_df = pd.concat(vif_frames, ignore_index=True) if vif_frames else pd.DataFrame()
    return pd.DataFrame(comparison_rows), pd.DataFrame(coefficient_rows), pd.concat(
        [pd.DataFrame(diagnostic_rows), vif_df.assign(model_key=lambda d: d["model_key"] + "_VIF")],
        ignore_index=True,
        sort=False,
    )


def collect_advanced_model_outputs(national_regression: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Reune las estimaciones avanzadas de cada region y de la muestra nacional agrupada."""
    comparison_frames = []
    coefficient_frames = []
    diagnostic_frames = []

    for region in list_regions():
        reg_path = REGIONAL_DIR / region / f"{region.lower()}_regression_data.csv"
        if not reg_path.exists():
            continue
        df_reg = pd.read_csv(reg_path, sep=";", decimal=",", dtype={"cusec": str, "CUSEC": str})
        if "cusec" in df_reg.columns:
            df_reg["cusec"] = df_reg["cusec"].astype(str).str.zfill(10)
        comp, coef, diag = fit_advanced_models(region, df_reg)
        if not comp.empty:
            comparison_frames.append(comp)
        if not coef.empty:
            coefficient_frames.append(coef)
        if not diag.empty:
            diagnostic_frames.append(diag)

    # La muestra nacional se anade al final para que todas las salidas compartan el mismo esquema.
    comp, coef, diag = fit_advanced_models("NATIONAL", national_regression)
    if not comp.empty:
        comparison_frames.append(comp)
    if not coef.empty:
        coefficient_frames.append(coef)
    if not diag.empty:
        diagnostic_frames.append(diag)

    comparison = pd.concat(comparison_frames, ignore_index=True) if comparison_frames else pd.DataFrame()
    coefficients = pd.concat(coefficient_frames, ignore_index=True) if coefficient_frames else pd.DataFrame()
    diagnostics = pd.concat(diagnostic_frames, ignore_index=True, sort=False) if diagnostic_frames else pd.DataFrame()
    return comparison, coefficients, diagnostics


def run_advanced_analysis(
    df_master: pd.DataFrame,
    gdf_shp: gpd.GeoDataFrame,
    all_analysis: pd.DataFrame,
    national_regression: pd.DataFrame,
    all_kpis: pd.DataFrame,
) -> None:
    """
    Guarda la capa de auditoria y robustez una vez existen los resultados regionales y nacionales.

    Estos ficheros sirven de base tecnica para documentar cobertura, diagnosticos
    y comprobaciones de robustez.
    """
    airbnb_audit = audit_airbnb_inputs(gdf_shp)
    selection_bias = compute_selection_bias(df_master, all_analysis, national_regression)
    spatial_audit = compute_spatial_join_audit()
    model_comparison, coefficients, diagnostics = collect_advanced_model_outputs(national_regression)

    airbnb_audit.to_csv(ADVANCED_DIR / "airbnb_financial_integrity_audit.csv", sep=";", decimal=",", index=False)
    selection_bias.to_csv(ADVANCED_DIR / "selection_bias_summary.csv", sep=";", decimal=",", index=False)
    spatial_audit.to_csv(ADVANCED_DIR / "spatial_join_crs_audit.csv", sep=";", decimal=",", index=False)
    model_comparison.to_csv(ADVANCED_DIR / "advanced_model_comparison.csv", sep=";", decimal=",", index=False)
    coefficients.to_csv(ADVANCED_DIR / "advanced_model_coefficients.csv", sep=";", decimal=",", index=False)
    diagnostics.to_csv(ADVANCED_DIR / "formal_diagnostics.csv", sep=";", decimal=",", index=False)
def main() -> None:
    """Ejecuta el pipeline completo, desde los datos de entrada hasta los diagnosticos guardados."""
    ensure_output_dirs()

    engine = get_engine()
    df_master = load_master_data(engine)
    gdf_shp = load_census_shapefile()
    regions = list_regions()

    all_analysis_frames = []
    all_kpi_frames = []

    # Primero se procesa cada region por separado para que cualquier incidencia quede localizada.
    for region in regions:
        df_analisis_region, _, kpi_region = run_region_pipeline(region, df_master, gdf_shp)
        all_analysis_frames.append(df_analisis_region)
        all_kpi_frames.append(kpi_region)
        print(f"[OK] Region procesada: {region} | secciones={len(df_analisis_region)}")

    # La muestra nacional no se carga aparte: se construye uniendo las salidas regionales.
    all_analysis = pd.concat(all_analysis_frames, ignore_index=True)
    national_regression, national_kpi = run_national_pipeline(all_analysis)

    all_kpis = pd.concat(all_kpi_frames + [national_kpi], ignore_index=True)
    all_kpis.to_csv(OUTPUT_DIR / "all_regions_and_national_kpis_summary.csv", sep=";", decimal=",", index=False)
    all_analysis.to_csv(OUTPUT_DIR / "all_regions_combined_analysis_data.csv", sep=";", decimal=",", index=False)
    run_advanced_analysis(df_master, gdf_shp, all_analysis, national_regression, all_kpis)

    print("\n" + "=" * 70)
    print("PIPELINE ECONOMETRICO COMPLETADO")
    print("=" * 70)
    print(f"Regiones procesadas: {len(regions)}")
    print(f"Carpeta de salida: {OUTPUT_DIR}")
    print(f"Secciones combinadas en el analisis: {len(all_analysis)}")


if __name__ == "__main__":
    main()
