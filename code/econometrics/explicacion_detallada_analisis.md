# Explicacion detallada del analisis econometrico

Este documento explica con detalle como se ha construido y ejecutado el analisis econometrico del proyecto a partir de `code/econometrics/run_full_econometrics.py`. Su objetivo es dejar claro:

- que datos entran en el analisis;
- como se limpian y agregan;
- que transformaciones y normalizaciones se aplican;
- que se hace para que los resultados sean mas robustos;
- como deben interpretarse los coeficientes, los p-valores y los indicadores finales.

## 1. Objetivo del analisis

El analisis busca estudiar la relacion entre la presencia de vivienda turistica tipo Airbnb y varias dimensiones del mercado residencial a escala de seccion censal (`CUSEC`):

- intensidad territorial de la oferta turistica;
- estructura del parque de viviendas;
- presion turistica relativa sobre la poblacion y el parque residencial;
- incentivo bruto de uso turistico frente al alquiler residencial;
- variacion reciente del precio del alquiler;
- grado de profesionalizacion de la oferta.

La unidad de observacion no es el anuncio individual ni el propietario, sino la seccion censal. Por tanto, los resultados deben interpretarse como asociaciones territoriales agregadas.

## 2. Fuentes de datos utilizadas

### 2.1. Datos de Airbnb

Se utilizan los `listings.csv` de las regiones disponibles en:

`data/used_data/airbnb_data/`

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

Variables principales utilizadas:

- `id`
- `room_type`
- `price`
- `estimated_revenue_l365d`
- `latitude`
- `longitude`
- `calculated_host_listings_count`
- `host_listings_count`
- `host_total_listings_count`

### 2.2. Base territorial oficial integrada

Se lee desde PostgreSQL local, tabla `merged_data`, y aporta las variables estructurales y oficiales a escala CUSEC. Entre las mas importantes:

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

Se usa el shapefile:

`data/used_data/spatial_mapping_data/SECC_CE_20230101.shp`

La geometria censal es la referencia espacial que permite asignar cada anuncio de Airbnb a su seccion censal.

## 3. Diseno muestral: separacion entre presencia y finanzas

Una de las decisiones metodologicas mas importantes del analisis es separar dos marcos muestrales.

### 3.1. Muestra de presencia

Se usa para medir donde esta Airbnb y con que intensidad territorial.

Filtros aplicados:

- `room_type == "Entire home/apt"`
- `id` no nulo
- `latitude` y `longitude` validas

Esta muestra permite construir:

- `vut_count`
- `PTD`
- `TAO`
- indicadores de profesionalizacion
- Modelo A
- Modelo B

### 3.2. Muestra financiera

Se usa solo para variables que necesitan informacion monetaria fiable.

Filtros aplicados:

- todos los filtros de presencia;
- `price >= 2`;
- `estimated_revenue_l365d > 0`

Esta muestra permite construir:

- `avg_price`
- `avg_revenue_l365`
- `Rent_Gap`
- indicadores financieros derivados

### 3.3. Por que esta separacion mejora el analisis

Si se exigieran `price` e `estimated_revenue_l365d` para todo el pipeline, se perderian regiones con muy buena cobertura espacial pero con problemas en los campos monetarios. La separacion evita ese error.

Ejemplo importante:

- Barcelona y Girona si entran en el analisis de presencia y en los modelos no financieros;
- Barcelona y Girona no entran en `Rent_Gap` porque sus variables monetarias no son utilizables.

Esta decision mejora la coherencia del analisis porque no mezcla un problema financiero de origen con la medicion territorial de la oferta.

## 4. Preparacion y limpieza de los datos Airbnb

Para cada region se sigue el mismo flujo:

1. Se lee `listings.csv`.
2. Se filtran solo viviendas completas: `room_type == "Entire home/apt"`.
3. Se limpia `price`, eliminando simbolos monetarios y comas.
4. Se convierten a numerico:
   - `price`
   - `estimated_revenue_l365d`
   - `latitude`
   - `longitude`
   - contadores de anuncios por anfitrion
5. Se construye una variable unica de exposicion del anfitrion:
   - primero `calculated_host_listings_count`;
   - si falta, `host_listings_count`;
   - si tambien falta, `host_total_listings_count`.
6. Esa variable se recorta por abajo en 1 para evitar valores imposibles.

## 5. Profesionalizacion de la oferta

El analisis no trata todos los anuncios como si fueran iguales. Se incorpora una dimension de profesionalizacion del mercado.

Se construyen dos indicadores a nivel de anuncio:

- `is_multi_listing_host = 1` si el anfitrion controla mas de un anuncio;
- `is_highly_professional_host = 1` si controla mas de cinco anuncios.

Despues, al agregar por seccion censal, se calculan:

- `share_multi_listing_hosts`
- `share_highly_professional_hosts`
- `host_listing_exposure_median`

Estas variables permiten distinguir mejor entre oferta ocasional y oferta mas organizada.

## 6. Integracion espacial

### 6.1. Construccion de puntos

Las coordenadas `longitude` y `latitude` se transforman en puntos geograficos con `geopandas`.

### 6.2. Sistema de referencia

Los anuncios entran en `EPSG:4326` y se reproyectan a `EPSG:25830`, que es el sistema usado por la cartografia censal.

### 6.3. Spatial join

La asignacion de cada anuncio a su seccion censal se hace con:

`gpd.sjoin(..., predicate="intersects")`

Esto produce dos beneficios:

- cada anuncio queda vinculado a un `CUSEC`;
- a partir de ahi se pueden agregar los datos Airbnb al mismo nivel que las variables oficiales.

## 7. Agregacion a nivel de seccion censal

Una vez hecho el enlace espacial, los datos se agregan por `CUSEC`.

### 7.1. Agregacion de presencia

Se calculan:

- `vut_count`: numero de anuncios en la seccion;
- `host_listing_exposure_median`
- `share_multi_listing_hosts`
- `share_highly_professional_hosts`

### 7.2. Agregacion financiera

Se calculan:

- `financial_listing_count`
- `avg_price`
- `avg_revenue_l365`

En el bloque financiero se usa la mediana y no la media.

### 7.3. Por que se usa la mediana

La mediana es menos sensible a valores extremos. En datos de Airbnb puede haber anuncios muy caros, muy atipicos o con ingresos extraordinarios. Si se usara la media, unos pocos casos podrian distorsionar demasiado el indicador de una seccion.

Usar la mediana hace que:

- `avg_price`
- `avg_revenue_l365`

sean mas estables y menos dependientes de outliers.

## 8. Variables principales construidas

### 8.1. Intensidad de presencia

`PTD = (vut_count / poblacion_total) * 1000`

Interpretacion:

- numero de anuncios por cada mil residentes.

`TAO = vut_count / total_viviendas`

Interpretacion:

- proporcion del parque total ocupada por oferta VUT.

### 8.2. Variacion del alquiler

`Var_Precio_Alquiler = (alqm2_24 - alqm2_23) / alqm2_23`

Interpretacion:

- variacion relativa del alquiler entre 2023 y 2024.

Ejemplo:

- `0,05` significa un aumento del 5%;
- `-0,02` significa una caida del 2%.

### 8.3. Incentivo bruto a favor del uso turistico

Primero se calcula:

`arrendamiento_anual_teorico = alqm2_23 * slvm2_23 * 12`

Despues:

`Rent_Gap = avg_revenue_l365 / arrendamiento_anual_teorico`

Interpretacion:

- si `Rent_Gap > 1`, el ingreso bruto turistico mediano supera el arrendamiento anual teorico residencial;
- si `Rent_Gap < 1`, el alquiler residencial teorico iguala o supera ese ingreso bruto turistico.

Es importante insistir en que `Rent_Gap` es un incentivo bruto. No descuenta costes, ocupacion real, comisiones, fiscalidad, regulacion ni riesgo.

### 8.4. Variables estructurales

`ratio_vivienda_no_principal = viviendas_no_principales / viviendas_principales`

`log_renta = ln(renta_media_hogar)`

`log_renta` reduce asimetria y hace mas comparable la relacion entre renta y resultados.

## 9. Normalizaciones y transformaciones aplicadas

Esta parte es clave para entender despues los coeficientes.

### 9.1. Transformacion logaritmica de la renta

La renta del hogar se transforma con:

`log_renta = log(renta_media_hogar)`

Se hace por tres motivos:

- la distribucion de renta suele ser asimetrica;
- el logaritmo reduce el peso de valores muy altos;
- la relacion economica entre renta y fenomenos urbanos suele ser mas interpretable en escala logaritmica que en niveles brutos.

### 9.2. Estandarizacion con Z-scores

Antes de estimar los modelos base, se estandarizan con `StandardScaler`:

- `PTD`
- `log_renta`
- `viviendas_principales`
- `viviendas_no_principales`

Y, cuando procede:

- `share_multi_listing_hosts`
- `share_highly_professional_hosts`

La estandarizacion convierte cada variable en:

`(x - media) / desviacion_tipica`

Despues de esto:

- media aproximada igual a 0;
- desviacion tipica igual a 1.

### 9.3. Por que se estandarizan estas variables

La estandarizacion tiene varias ventajas:

- hace comparables coeficientes de variables medidas en escalas muy distintas;
- mejora la estabilidad numerica;
- facilita interpretar que variable tiene una asociacion mas intensa en el modelo;
- evita que una variable domine solo por estar medida en numeros mucho mayores.

### 9.4. Transformaciones adicionales de robustez

En las pruebas avanzadas tambien se construyen:

- `log1p_vut_count = log(1 + vut_count)`
- `log1p_PTD = log(1 + PTD)`
- `log1p_PTD_std`, que es `log1p_PTD` estandarizada

Estas transformaciones se usan para comprobar si los resultados dependen demasiado de distribuciones muy sesgadas o de observaciones con mucha intensidad.

## 10. Muestra final de regresion

La muestra de regresion no exige disponer de bloque financiero. Para entrar en los modelos base solo hace falta tener datos validos en:

- `Var_Precio_Alquiler`
- `PTD`
- `log_renta`
- `viviendas_principales`
- `viviendas_no_principales`

Esta decision es importante porque:

- permite aprovechar mucha mas informacion territorial;
- evita perder regiones por falta de `price` o `estimated_revenue_l365d`;
- hace que el bloque de precios no dependa de una condicion financiera innecesaria.

## 11. Modelos econometricos base

### 11.1. Modelo A

Formula:

```text
vut_count ~ viviendas_principales_std + viviendas_no_principales_std + log_renta_std
```

Variable dependiente:

- `vut_count`

Variables explicativas:

- `viviendas_principales_std`
- `viviendas_no_principales_std`
- `log_renta_std`

Que intenta medir:

- con que tipo de estructura residencial se asocia mas la presencia de Airbnb.

### 11.2. Como interpretar el Modelo A

Como las variables explicativas estan estandarizadas, cada coeficiente indica el cambio esperado en `vut_count` asociado a un aumento de una desviacion tipica en esa variable, manteniendo constantes las demas.

Ejemplo de lectura:

- si `viviendas_no_principales_std` tiene coeficiente positivo y grande, las secciones con mas vivienda no principal tienden a concentrar mas anuncios VUT;
- si `viviendas_principales_std` no es significativa, no conviene afirmar que el parque principal explique con claridad el volumen VUT en esa especificacion;
- si `log_renta_std` es negativa, a igualdad del resto, una renta mas alta se asocia con menor conteo VUT en esa muestra concreta.

El signo, el tamano y la significacion deben leerse conjuntamente.

### 11.3. Modelo B

Formula:

```text
Var_Precio_Alquiler ~ PTD_std + log_renta_std
```

Variable dependiente:

- `Var_Precio_Alquiler`

Variables explicativas:

- `PTD_std`
- `log_renta_std`

Que intenta medir:

- si una mayor presion turistica territorial se asocia con mayor variacion del alquiler.

### 11.4. Como interpretar el Modelo B

`PTD_std` esta estandarizada. Por tanto, su coeficiente indica cuanto cambia la variacion relativa del alquiler cuando la presion turistica aumenta en una desviacion tipica, manteniendo constante la renta.

Ejemplo:

- un coeficiente de `0,0016` significa aproximadamente `0,16` puntos porcentuales mas de crecimiento del alquiler por cada desviacion tipica adicional de `PTD`, si el coeficiente fuera estadisticamente significativo.

Lecturas posibles:

- coeficiente positivo: mayor presion turistica asociada con mayor crecimiento del alquiler;
- coeficiente negativo: la relacion observada va en sentido contrario;
- coeficiente no significativo: no hay evidencia estadistica suficiente para defender una asociacion lineal clara en esa especificacion.

## 12. Que se hace para que el analisis sea robusto

La robustez del analisis no depende de una sola tecnica, sino de varias decisiones acumuladas.

### 12.1. Filtros estrictos sobre los anuncios

Solo se analizan viviendas completas (`Entire home/apt`) y en el bloque financiero solo anuncios con:

- `price >= 2`
- `estimated_revenue_l365d > 0`

Esto reduce ruido y observaciones poco creibles.

### 12.2. Separacion entre presencia y finanzas

Evita usar filtros monetarios cuando solo se quiere medir presencia territorial. Esta separacion hace el diseno mas coherente.

### 12.3. Uso de medianas en variables monetarias

Reduce la sensibilidad a valores extremos.

### 12.4. Reproyeccion y auditoria espacial

Se unifican los sistemas de referencia y se revisa el `spatial join`. Esto ayuda a confirmar que los resultados no dependen de un error cartografico.

### 12.5. Errores robustos HC3

Los modelos se estiman con OLS, pero los errores estandar se calculan con `cov_type="HC3"`.

Esto es importante porque en datos territoriales es frecuente que exista heterocedasticidad. HC3 hace mas prudente la inferencia sobre significacion.

### 12.6. Modelos alternativos

Se ejecutan especificaciones adicionales para comprobar si los resultados cambian mucho:

- `A_log1p_count_HC3`
- `B_log1p_PTD_HC3`
- `A_professionalization_HC3`
- `B_professionalization_HC3`
- `A_region_fixed_effects_HC3`
- `B_region_fixed_effects_HC3`
- `B_PTD_region_interactions_HC3`

### 12.7. Inclusion de profesionalizacion

Se comprueba si una mayor presencia de hosts multilistado cambia la lectura de los modelos base.

### 12.8. Efectos fijos regionales e interacciones

En el agregado nacional se introducen dummies regionales y, en una especificacion, interacciones entre `PTD_std` y region. Esto sirve para comprobar si el efecto medio nacional oculta comportamientos distintos entre territorios.

## 13. Diagnosticos formales

Ademas de estimar coeficientes, el pipeline calcula varios diagnosticos.

### 13.1. VIF

Sirve para evaluar multicolinealidad. Si una variable tiene VIF alto, puede estar demasiado correlacionada con otras explicativas.

### 13.2. Breusch-Pagan y White

Detectan heterocedasticidad. Si rechazan homocedasticidad, se refuerza la necesidad de usar errores robustos.

### 13.3. Jarque-Bera

Evalua si los residuos se alejan de la normalidad.

### 13.4. Cook's distance y leverage

Permiten detectar observaciones con influencia desproporcionada.

## 14. Como interpretar bien los resultados

### 14.1. No mirar solo el signo

Un coeficiente positivo no basta. Hay que mirar:

- signo;
- magnitud;
- p-valor;
- intervalo de confianza;
- estabilidad en modelos alternativos.

### 14.2. Significativo no significa causal

Aunque un coeficiente sea significativo, eso no prueba causalidad fuerte. El diseno sigue siendo observacional y agregado.

### 14.3. R2 y R2 ajustado

- `R2` indica la proporcion de variacion explicada por el modelo;
- `R2 ajustado` penaliza la inclusion de variables adicionales.

Un `R2` bajo no invalida automaticamente el analisis, sobre todo en fenomenos urbanos complejos. Pero si obliga a evitar conclusiones demasiado fuertes.

### 14.4. AIC y BIC

Sirven para comparar especificaciones. Cuanto mas bajos, mejor equilibrio entre ajuste y complejidad dentro de modelos comparables.

### 14.5. Numero de condicion

Un numero de condicion muy alto puede indicar problemas de escala o colinealidad.

## 15. Como interpretar los KPIs principales

### 15.1. PTD

- alto `PTD`: mucha presion turistica en relacion con la poblacion;
- bajo `PTD`: menor densidad relativa de oferta VUT.

### 15.2. TAO

- alto `TAO`: la oferta VUT absorbe una parte mayor del parque residencial total.

### 15.3. Rent_Gap

- `> 1`: incentivo bruto turistico favorable;
- `< 1`: el alquiler residencial teorico es relativamente mas competitivo.

### 15.4. ICA

El pipeline calcula un indicador sintetico:

`ICA_score = beta_viviendas_no_principales - abs(beta_viviendas_principales)`

Y lo resume en etiquetas como `Activacion` o `Canibalizacion`.

Debe interpretarse con cuidado:

- es una ayuda de lectura;
- no es una prueba definitiva sobre impacto social;
- no demuestra por si sola ausencia o presencia de desplazamiento residencial.

## 16. Donde se guardan los resultados

### 16.1. Resultados regionales

En:

`code/econometrics/full_analysis/regional/<Region>/`

Archivos principales:

- `*_analysis_data.csv`
- `*_regression_data.csv`
- `*_kpis_summary.csv`
- `model_a_summary.txt`
- `model_b_summary.txt`
- `model_a_coefficients.csv`
- `model_b_coefficients.csv`
- graficos y logs de procesamiento

### 16.2. Resultados nacionales

En:

`code/econometrics/full_analysis/national/`

### 16.3. Diagnosticos avanzados

En:

`code/econometrics/full_analysis/advanced_diagnostics/`

Archivos destacados:

- `advanced_model_comparison.csv`
- `advanced_model_coefficients.csv`
- `formal_diagnostics.csv`
- `selection_bias_summary.csv`
- `spatial_join_crs_audit.csv`
- `airbnb_financial_integrity_audit.csv`

## 17. Lectura final correcta del analisis

La forma correcta de explicar el analisis es esta:

1. Se construye una base territorial homogenea a escala CUSEC a partir de Airbnb, cartografia censal y datos oficiales.
2. Se separa la medicion de presencia territorial de la medicion financiera para no perder informacion espacial por problemas monetarios de origen.
3. Se estiman modelos base comparables entre regiones y un agregado nacional.
4. Se aplican errores robustos, modelos alternativos y diagnosticos formales para comprobar si las conclusiones se mantienen.
5. Los resultados se interpretan como asociaciones territoriales robustas en distinto grado, no como pruebas causales definitivas.

## 18. Resumen corto para defensa o exposicion oral

Si hiciera falta explicarlo en poco tiempo, la version corta seria:

- Se ha trabajado a nivel de seccion censal.
- Los anuncios de Airbnb se han limpiado, geolocalizado y agregado espacialmente.
- Se han separado los indicadores de presencia de los indicadores financieros.
- Las variables clave se han estandarizado para hacer comparables los coeficientes.
- Los modelos se han estimado con errores robustos HC3.
- Se han hecho pruebas adicionales con transformaciones logaritmicas, profesionalizacion y efectos fijos regionales.
- Los resultados mas firmes son territoriales y estructurales; los de precios exigen mas prudencia.
