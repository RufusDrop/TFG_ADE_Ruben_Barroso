# Metodologia tecnica del analisis econometrico

Este documento recoge la metodologia realmente ejecutada en `code/econometrics/run_full_econometrics.py` tras la revision bibliografica y la rerreproduccion completa del pipeline en mayo de 2026. Su funcion es servir como base metodologica de la memoria y como trazabilidad tecnica de las decisiones adoptadas.

La revision de referencias ha llevado a una mejora importante del pipeline: el analisis ya no utiliza un unico marco muestral para todo, sino dos marcos complementarios. El primero mide presencia e intensidad territorial de Airbnb. El segundo mide solo el bloque financiero, necesario para `Rent_Gap` y para indicadores basados en ingresos observados. Este cambio permite recuperar Barcelona y Girona para el analisis no financiero sin forzar imputaciones artificiales sobre `price` o `estimated_revenue_l365d`.

## 1. Objetivo empirico

El objetivo del analisis es estudiar la relacion territorial entre la presencia de vivienda turistica tipo Airbnb y varias dimensiones del mercado residencial espanol:

- intensidad de penetracion de la oferta VUT;
- estructura del parque de viviendas principal y no principal;
- incentivo bruto a favor del uso turistico frente al alquiler residencial;
- variacion reciente del precio oficial del alquiler;
- grado de profesionalizacion de la oferta.

La unidad de observacion es la seccion censal (`CUSEC`, 10 digitos). La interpretacion correcta de los resultados es territorial y agregada. No se infieren decisiones individuales de propietarios ni causalidad fuerte a partir de un unico corte transversal.

## 2. Fuentes de datos

### 2.1. Airbnb / Inside Airbnb

Ruta:

`data/used_data/airbnb_data/<Region>/listings.csv`

Regiones procesadas:

- Barcelona
- Euskadi
- Girona
- Madrid
- Malaga
- Mallorca
- Menorca
- Sevilla
- Valencia

Variables usadas en la version final:

- `id`
- `latitude`, `longitude`
- `room_type`
- `price`
- `estimated_revenue_l365d`
- `calculated_host_listings_count`
- variables auxiliares de anfitrion cuando es necesario reconstruir intensidad de profesionalizacion

### 2.2. Base maestra oficial

La base territorial oficial procede de PostgreSQL local y se consume desde `merged_data`.

Variables principales:

- `cusec`
- `total_viviendas`
- `viviendas_principales`
- `viviendas_no_principales`
- `poblacion_total`
- `alqm2_23`
- `alqm2_24`
- `slvm2_23`
- `slvm2_24`
- `renta_media_hogar`

### 2.3. Cartografia censal

Shapefile de trabajo:

`data/used_data/spatial_mapping_data/SECC_CE_20230101.shp`

CRS oficial de trabajo:

`EPSG:25830`

Los puntos Airbnb entran en `EPSG:4326` y se reproyectan antes del `spatial join`.

## 3. Cambio metodologico principal: dos marcos muestrales

La bibliografia revisada hace conveniente distinguir entre presencia territorial y bloque financiero. En esta version final se ejecutan dos marcos distintos:

### 3.1. Marco A - Presencia / densidad

Filtros:

- `room_type == 'Entire home/apt'`
- `id` no nulo
- `latitude` y `longitude` validas

Este marco se usa para:

- `vut_count`
- `PTD`
- `TAO`
- Modelo A
- Modelo B
- mapas y graficos de presencia
- profesionalizacion territorial

Consecuencia empirica importante:

Barcelona y Girona vuelven a entrar en el analisis econometrico no financiero porque si tienen coordenadas validas y una presencia territorial muy amplia, aunque carezcan de `price` e `estimated_revenue_l365d`.

### 3.2. Marco B - Financiero

Filtros:

- todos los del marco A;
- `price >= 2`;
- `estimated_revenue_l365d > 0`

Este marco se usa para:

- `avg_price`
- `avg_revenue_l365`
- `Rent_Gap`
- comparaciones de incentivo bruto
- graficos que dependen de ingresos Airbnb

Consecuencia empirica:

Barcelona y Girona siguen fuera del bloque financiero estricto, pero ya no contaminan el analisis de presencia.

## 4. Limpieza y construccion de muestras Airbnb

El pipeline ejecutado hace los siguientes pasos:

1. Lee el `listings.csv` regional.
2. Filtra `room_type == 'Entire home/apt'`.
3. Limpia `price` eliminando simbolos monetarios y separadores.
4. Convierte a numerico:
   - `price`
   - `estimated_revenue_l365d`
   - `latitude`
   - `longitude`
   - variables de conteo de listings por host
5. Reconstruye una variable unica de exposicion del anfitrion:
   - prioridad a `calculated_host_listings_count`;
   - si falta, usa `host_listings_count` o `host_total_listings_count`;
   - se trunca por abajo en 1.
6. Construye dos submuestras:
   - presencia;
   - financiera.

## 5. Profesionalizacion de la oferta

La revision de referencias obliga a incorporar una medida mas clara de profesionalizacion. En esta version se construyen dos indicadores a nivel de listing:

- `is_multi_listing_host = 1` si el anfitrion controla mas de un anuncio;
- `is_highly_professional_host = 1` si controla mas de cinco anuncios.

Despues del `spatial join`, estos indicadores se agregan por CUSEC como proporciones:

- `share_multi_listing_hosts`
- `share_highly_professional_hosts`

Tambien se agrega:

- `host_listing_exposure_median`

Estas variables no sustituyen a los modelos base validados en Madrid, pero si enriquecen la lectura descriptiva y las pruebas de robustez avanzada.

## 6. Integracion espacial

### 6.1. Construccion de geometria

Los registros Airbnb del marco A y del marco B se convierten en puntos con:

`gpd.points_from_xy(longitude, latitude)`

### 6.2. Reproyeccion

Todos los puntos se reproyectan a `EPSG:25830`.

### 6.3. Spatial join

El enlace punto-poligono se ejecuta con:

`gpd.sjoin(..., predicate='intersects')`

La auditoria final del pipeline confirma tasas de enlace muy altas:

- presencia: entre 97,62% y 100,00% segun region;
- financiero: entre 97,43% y 100,00% en las regiones con datos monetarios validos.

Barcelona y Girona no presentan un problema cartografico: el bloqueo esta exclusivamente en la ausencia de variables financieras de origen.

## 7. Agregacion por CUSEC

### 7.1. Agregacion de presencia

Por seccion censal se agregan:

- `vut_count`: conteo de anuncios del marco A;
- `host_listing_exposure_median`;
- `share_multi_listing_hosts`;
- `share_highly_professional_hosts`.

### 7.2. Agregacion financiera

Por seccion censal se agregan, solo sobre el marco B:

- `financial_listing_count`;
- `avg_price`: mediana de `price`;
- `avg_revenue_l365`: mediana de `estimated_revenue_l365d`.

La mediana se mantiene como estadistico principal porque la literatura y la propia distribucion de Airbnb muestran colas largas y fuerte sensibilidad a outliers de lujo.

## 8. Variables y KPIs

### 8.1. KPIs de presencia

`PTD = (vut_count / poblacion_total) * 1000`

`TAO = vut_count / total_viviendas`

`Var_Precio_Alquiler = (alqm2_24 - alqm2_23) / alqm2_23`

### 8.2. KPI financiero

`arrendamiento_anual_teorico = alqm2_23 * slvm2_23 * 12`

`Rent_Gap = avg_revenue_l365 / arrendamiento_anual_teorico`

`Rent_Gap` solo se calcula donde existe bloque financiero valido. No se imputan ceros ni ingresos ficticios.

### 8.3. Variables estructurales

`ratio_vivienda_no_principal = viviendas_no_principales / viviendas_principales`

`log_renta = ln(renta_media_hogar)`

### 8.4. Variables de profesionalizacion

`financial_listing_share = financial_listing_count / vut_count`

`share_multi_listing_hosts`

`share_highly_professional_hosts`

## 9. Preparacion econometrica

La muestra de regresion ya no elimina observaciones por carecer de `price` o `estimated_revenue_l365d`. Solo exige que existan las variables necesarias para cada modelo base:

- `Var_Precio_Alquiler`
- `PTD`
- `log_renta`
- `viviendas_principales`
- `viviendas_no_principales`

Esto es lo que hace posible que Barcelona y Girona entren en el bloque no financiero.

Se estandarizan con `StandardScaler`:

- `PTD`
- `log_renta`
- `viviendas_principales`
- `viviendas_no_principales`

Y, cuando estan disponibles sin nulos en la muestra de regresion:

- `share_multi_listing_hosts`
- `share_highly_professional_hosts`

## 10. Modelos base

Los modelos base se conservan para mantener la replica Madrid-validada.

### 10.1. Modelo A

```text
vut_count ~ viviendas_principales_std + viviendas_no_principales_std + log_renta_std
```

Interpretacion:

- coeficiente positivo de `viviendas_no_principales_std`: compatible con alineacion de la oferta VUT con stock no principal;
- coeficiente positivo de `viviendas_principales_std`: puede captar escala urbana, centralidad o presion sobre tejido residencial consolidado;
- `log_renta_std`: control socioeconomico.

### 10.2. Modelo B

```text
Var_Precio_Alquiler ~ PTD_std + log_renta_std
```

Interpretacion:

- coeficiente positivo de `PTD_std`: compatible con tension territorial del alquiler;
- coeficiente negativo: compatible con heterogeneidad de mercado, saturacion, composicion urbana o regulacion diferencial;
- no identifica causalidad fuerte por si solo.

### 10.3. Estimacion

Ambos modelos se ajustan con OLS y errores robustos `HC3`.

## 11. Modelos suplementarios realmente ejecutados

Ademas de los modelos base, el pipeline actual ejecuta varias robusteces:

- `A_log1p_count_HC3`
- `B_log1p_PTD_HC3`
- `A_professionalization_HC3`
- `B_professionalization_HC3`
- `A_region_fixed_effects_HC3` en nacional
- `B_region_fixed_effects_HC3` en nacional
- `B_PTD_region_interactions_HC3` en nacional

Los modelos con profesionalizacion anaden:

`share_multi_listing_hosts_std`

Esto permite comprobar si una mayor presencia de operadores multilistado altera la lectura de conteos y de precios.

## 12. Diagnosticos formales

Se calculan:

- VIF;
- Breusch-Pagan;
- White;
- Jarque-Bera;
- leverage;
- Cook's distance.

Estos diagnosticos no convierten el diseno en causal, pero si permiten auditar heterocedasticidad, normalidad residual e influencia de observaciones atipicas.

## 13. Cobertura empirica de la corrida final

La corrida final ya no tiene una sola cobertura, sino tres:

### 13.1. Presencia

- 5.591 secciones censales;
- 15,22% del marco `merged_data`;
- 7.981.301 residentes;
- 4.119.130 viviendas.

### 13.2. Financiera

- 3.850 secciones censales;
- 10,48% del marco `merged_data`;
- 5.370.426 residentes;
- 2.731.199 viviendas.

### 13.3. Regresion nacional

- 4.678 secciones censales;
- 12,74% del marco `merged_data`;
- 6.893.287 residentes;
- 3.581.878 viviendas.

La muestra sigue siendo una muestra focalizada de mercados turisticos relevantes, no un censo exhaustivo de Espana. Aun asi, la ampliacion del marco de presencia mejora de forma clara la cobertura respecto a la version financiera estricta.

## 14. Implicaciones metodologicas del cambio

El cambio ejecutado resuelve un problema importante de coherencia:

- antes, los conteos y la presion territorial dependian de filtros financieros que no eran necesarios para medir presencia;
- ahora, presencia y finanzas quedan separadas;
- Barcelona y Girona ya no desaparecen del bloque no financiero;
- `Rent_Gap` sigue protegido frente a imputaciones arbitrarias.

Este ajuste hace al pipeline mas fiel a la literatura y mas defendible para la memoria.

## 15. Limitaciones que siguen vigentes

- Falacia ecologica: los resultados son agregados por CUSEC.
- Endogeneidad: el modelo no separa completamente causalidad inversa.
- Variables omitidas: centralidad, hoteleria, puntos de interes, transporte, regulacion y costa siguen siendo relevantes.
- Dependencia espacial: se diagnostica, pero no se modeliza como especificacion principal.
- Cobertura parcial: la muestra es intensa en mercados turistificados, no nacional exhaustiva.
- `Rent_Gap` es un incentivo bruto, no rentabilidad neta.

## 16. Conclusion metodologica

La version final del pipeline mantiene el nucleo validado en Madrid, pero introduce tres mejoras ejecutadas y sustantivas:

1. separacion formal entre presencia territorial y bloque financiero;
2. reintegracion de Barcelona y Girona en el analisis no financiero;
3. incorporacion de profesionalizacion como dimension cuantificable y como robustez adicional.

Con ello, la metodologia queda mas alineada con la bibliografia, mas coherente internamente y mejor preparada para que la memoria se redacte sobre una base empirica ya estabilizada.
