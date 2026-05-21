# Analisis avanzado de resultados econometricos

Documento reescrito tras la rerreproduccion completa del pipeline con el nuevo esquema dual de presencia y bloque financiero. Todas las cifras de este archivo proceden de los outputs reales generados en `code/econometrics/full_analysis/`.

## 1. Lectura ejecutiva

- La muestra de presencia pasa a 5.591 secciones censales, el 15,22% del marco `merged_data`.
- La submuestra financiera mantiene 3.850 secciones, el 10,48% del marco de referencia.
- La regresion nacional se estima ahora con 4.678 secciones, el 12,74% del marco de referencia.
- Barcelona y Girona entran en los modelos no financieros porque si tienen presencia territorial y datos espaciales validos, aunque siguen fuera de `Rent_Gap` por ausencia estructural de `price` e `estimated_revenue_l365d`.
- La profesionalizacion del mercado es alta: el 73,45% de los listings del agregado nacional pertenecen a hosts con mas de un anuncio y el 54,22% a hosts con mas de cinco anuncios.
- El resultado nacional de precios sigue siendo debil en el modelo base, pero la heterogeneidad regional se confirma y gana aun mas peso con efectos fijos e interacciones.

## 2. Tabla sintesis de la corrida final

| Region | N presencia | N regresion | N financiera | PTD med. | TAO med. | Rent Gap med. | Share multi-host | ICA | Beta PTD | p PTD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Barcelona | 846 | 843 | 0 | 4,338 | 0,0089 | n.d. | 0,833 | Activacion | 0,0012 | 0,268 |
| Euskadi | 923 | 284 | 863 | 1,880 | 0,0039 | 1,237 | 0,544 | Activacion | 0,0012 | 0,612 |
| Girona | 446 | 303 | 0 | 9,231 | 0,0163 | n.d. | 0,665 | Activacion | -0,0021 | 0,159 |
| Madrid | 1713 | 1689 | 1444 | 2,701 | 0,0059 | 1,225 | 0,729 | Activacion | 0,0017 | 0,005 |
| Malaga | 363 | 333 | 326 | 4,540 | 0,0101 | 0,652 | 0,754 | Activacion | 0,0108 | 0,443 |
| Mallorca | 395 | 341 | 377 | 6,400 | 0,0119 | 1,760 | 0,802 | Activacion | 0,0007 | 0,835 |
| Menorca | 52 | 47 | 48 | 4,462 | 0,0083 | 1,273 | 0,699 | Activacion | -0,0094 | 0,233 |
| Sevilla | 332 | 323 | 302 | 3,170 | 0,0061 | 1,130 | 0,739 | Activacion | -0,0059 | 0,002 |
| Valencia | 521 | 515 | 490 | 4,348 | 0,0086 | 1,392 | 0,713 | Activacion | 0,0012 | 0,583 |
| NATIONAL | 5591 | 4678 | 3850 | 3,376 | 0,0070 | 1,228 | 0,734 | Activacion | 0,0016 | 0,371 |

Lectura inmediata:

- Mallorca sigue siendo el caso mas intenso en `Rent_Gap`.
- Girona y Barcelona reaparecen con mucha fuerza en densidad y absorcion territorial.
- Madrid se consolida como el unico caso claramente positivo y significativo en el Modelo B.
- Sevilla mantiene un patron negativo y significativo en el Modelo B.
- El agregado nacional no puede resumirse con un unico mecanismo lineal simple.

## 3. Cambios sustantivos frente a la version anterior

El cambio metodologico ha alterado de forma clara la estructura de resultados:

1. `PTD`, `TAO`, Modelo A y Modelo B ya no dependen del filtro financiero.
2. Barcelona y Girona dejan de ser "no estimables" en el bloque no financiero.
3. La muestra nacional de analisis aumenta de 3.850 a 5.591 secciones.
4. La muestra nacional de regresion aumenta de 3.149 a 4.678 secciones.
5. El bloque financiero se mantiene protegido: Barcelona y Girona siguen fuera de `Rent_Gap`.

Este cambio no hace mas agresivos los resultados; los hace metodologicamente mas coherentes.

## 4. Cobertura y sesgo de seleccion

La muestra sigue estando sesgada hacia mercados tensionados, pero ahora ese sesgo esta mejor identificado y documentado.

### 4.1. Cobertura

- Presencia: 15,22% de las secciones del marco `merged_data`.
- Financiera: 10,48%.
- Regresion nacional: 12,74%.

### 4.2. Intensidad socioeconomica del recorte

Frente al marco nacional `merged_data`, la muestra de presencia tiene:

- mediana de renta del hogar de 42.624 euros frente a 34.365;
- mediana de alquiler 2023 de 11,2 euros/m2 frente a 6,8;
- mediana de alquiler 2024 de 11,4 euros/m2 frente a 7,3.

Interpretacion:

La muestra no representa a toda Espana por igual. Representa de forma prioritaria territorios urbanamente tensionados, turisticamente atractivos y con mercados residenciales mas caros que la media nacional. Esto no invalida el TFG; define su verdadero alcance empirico.

## 5. Auditoria de calidad y espacialidad

La auditoria del `spatial join` confirma que el problema de Barcelona y Girona no era geografico:

- Barcelona: `presence_spatial_join_match_rate = 100,00%`
- Girona: `presence_spatial_join_match_rate = 99,08%`
- Madrid: `presence_spatial_join_match_rate = 100,00%`
- Sevilla: `presence_spatial_join_match_rate = 100,00%`
- minimo regional de presencia: Menorca, 97,62%

En el marco financiero, las tasas de enlace tambien son muy altas en todas las regiones con datos monetarios validos.

Conclusion:

El pipeline espacial es robusto. La exclusion financiera de Barcelona y Girona procede del origen de datos, no de un fallo de CRS, `sjoin` o agregacion censal.

## 6. Profesionalizacion de la oferta

La nueva capa de profesionalizacion es uno de los resultados mas relevantes de esta corrida.

### 6.1. Resultado nacional

- `share_multi_listing_hosts_weighted = 0,734`
- `share_highly_professional_hosts_weighted = 0,542`

Es decir, casi tres de cada cuatro listings del agregado nacional pertenecen a anfitriones con mas de un anuncio, y mas de la mitad a anfitriones con mas de cinco anuncios.

### 6.2. Casos mas intensos

- Barcelona: 83,26% multi-host; 66,18% altamente profesionalizados.
- Mallorca: 80,18% multi-host; 66,46% altamente profesionalizados.
- Malaga: 75,37% multi-host.
- Sevilla: 73,93% multi-host.
- Madrid: 72,91% multi-host.

### 6.3. Implicacion interpretativa

Este resultado debilita una lectura ingenua del fenomeno como "economia colaborativa domestica". Incluso en regiones donde el Modelo A se alinea con vivienda no principal, una parte sustantiva de la oferta esta organizada por actores claramente multilistado. La oferta VUT no debe interpretarse como un agregado homogeneo de hogares ocasionales.

## 7. Modelo A: estructura territorial de la oferta VUT

El resultado mas estable del TFG sigue estando en el Modelo A.

### 7.1. Resultado nacional

En el modelo base nacional:

- `viviendas_no_principales_std = 33,286`, `p < 0,001`
- `viviendas_principales_std = -0,661`, `p = 0,465`
- `log_renta_std = -0,858`, `p = 0,012`
- `R2 = 0,494`

Lectura:

La geografia de Airbnb se alinea con mucha mas fuerza con el stock no principal que con el principal. Este hallazgo es muy robusto y coincide con una parte importante de la literatura espanola.

### 7.2. Regiones donde el patron es especialmente claro

- Barcelona: `beta viviendas_no_principales = 13,863`, `p < 0,001`
- Girona: `100,935`, `p < 0,001`
- Euskadi: `5,180`, `p < 0,001`
- Madrid: `7,765`, `p = 0,029`
- Malaga: `65,913`, `p < 0,001`
- Mallorca: `43,143`, `p = 0,001`
- Sevilla: `37,038`, `p < 0,001`

Valencia y Menorca mantienen signo positivo en `viviendas_no_principales`, pero sin significacion fuerte en esta especificacion.

### 7.3. Relectura del ICA

Todas las regiones quedan etiquetadas como `Activacion` en esta corrida. Sin embargo, la interpretacion correcta no es "ausencia de desplazamiento", sino:

"La oferta VUT muestra una alineacion territorial mas intensa con el stock no principal que con el principal, lo que es compatible con dinamicas de activacion del parque secundario o vacio, sin excluir procesos simultaneos de desplazamiento o reconversion residencial."

## 8. Modelo B: presion turistica y variacion del alquiler

### 8.1. Resultado nacional base

En el modelo base nacional:

- `PTD_std = 0,001595`
- `p = 0,371`
- `R2 = 0,006`

La asociacion media nacional es positiva, pero no significativa con criterios convencionales. No es defendible cerrar una conclusion causal o incluso una conclusion media robusta solo con este coeficiente.

### 8.2. Casos regionales

Solo dos regiones muestran significacion estadistica clara en el modelo base:

- Madrid: `PTD_std = 0,001677`, `p = 0,0049`
- Sevilla: `PTD_std = -0,005886`, `p = 0,0020`

El resto de regiones, incluidas Barcelona y Girona ya recuperadas en presencia, no muestran una pendiente estadisticamente robusta en esta especificacion simple.

### 8.3. Lectura comparada

- Barcelona: el signo es positivo, pero no significativo.
- Girona: el signo es negativo, pero no significativo.
- Madrid: la presion turistica aparece asociada con mayor crecimiento del alquiler.
- Sevilla: la pendiente negativa confirma que la relacion no es homogenea entre mercados.
- Mallorca y Malaga: la intensidad turistica no se traduce automaticamente en una pendiente estadisticamente clara en este corte transversal.

## 9. Robusteces avanzadas y heterogeneidad

### 9.1. Transformacion logaritmica

En nacional, `B_log1p_PTD_HC3` mejora ligeramente el ajuste:

- `adj R2 = 0,0092`
- mejor que `0,0058` del modelo base

La mejora es pequena. No cambia la conclusion de fondo: la elasticidad precio-densidad no se resume bien con una unica pendiente simple.

### 9.2. Profesionalizacion

En nacional, el modelo con profesionalizacion muestra:

- `share_multi_listing_hosts_std = 4,054`, `p < 0,001` en el Modelo A
- `share_multi_listing_hosts_std = 0,001839`, `p = 0,0146` en el Modelo B

Ademas:

- `A_base adj R2 = 0,4934`
- `A_professionalization adj R2 = 0,5006`

- `B_base adj R2 = 0,0058`
- `B_professionalization adj R2 = 0,0068`

Interpretacion:

La profesionalizacion no sustituye a la estructura del parque residencial, pero si anade informacion. En el agregado nacional, una mayor concentracion de hosts multilistado aparece asociada con mayor volumen VUT y con una ligera intensificacion de la variacion del alquiler.

### 9.3. Efectos fijos e interacciones regionales

Aqui aparece la senal mas fuerte de heterogeneidad:

- `B_base_price_change_HC3`: `adj R2 = 0,0058`
- `B_region_fixed_effects_HC3`: `adj R2 = 0,0903`
- `B_PTD_region_interactions_HC3`: `adj R2 = 0,0930`

Lectura:

La variacion del alquiler depende mucho del contexto regional. El efecto medio nacional es una sintesis util, pero una sintesis demasiado pobre si pretende sustituir el comportamiento especifico de islas, capitales o ciudades patrimoniales.

## 10. Diagnosticos formales

En el modelo nacional base de precios:

- Breusch-Pagan `p = 0,000087`
- White `p = 0,000006`
- Jarque-Bera `p < 0,001`

Esto confirma tres cosas:

1. la heterocedasticidad sigue presente;
2. los residuos no son normales;
3. la inferencia debe descansar en errores robustos y no en supuestos clasicos estrictos.

Los errores robustos `HC3` corrigen la inferencia frente a heterocedasticidad, pero no eliminan endogeneidad, causalidad inversa ni variables omitidas.

## 11. Lectura por region

### Barcelona

La region entra ahora plenamente en el bloque no financiero:

- 846 secciones de presencia;
- 843 observaciones en regresion;
- `PTD` mediana 4,338;
- `TAO` mediana 0,0089;
- sin `Rent_Gap`.

El Modelo A muestra una asociacion muy fuerte con vivienda no principal. El Modelo B es positivo pero no significativo. La profesionalizacion es la mas alta del conjunto.

### Euskadi

Patron de activacion moderada y muy apoyado en parque no principal. `Rent_Gap` mediano 1,237. El Modelo B no muestra efecto claro sobre alquiler.

### Girona

Reaparece como uno de los espacios de mayor intensidad territorial:

- `PTD` mediana 9,231;
- `TAO` mediana 0,0163;
- sin `Rent_Gap`.

El Modelo A muestra una asociacion extremadamente fuerte con vivienda no principal. El Modelo B es negativo pero no significativo.

### Madrid

Sigue siendo el caso mejor equilibrado entre tamano de muestra, coherencia teorica y significacion en precios:

- `Rent_Gap` mediano 1,225;
- `PTD_std` positivo y significativo;
- profesionalizacion alta;
- fuerte alineacion con vivienda no principal.

Es uno de los mejores casos para sostener la lectura de incentivo bruto mas tension de alquiler, siempre en terminos de asociacion y no de causalidad definitiva.

### Malaga

Presenta una de las mayores `TAO`, pero `Rent_Gap` mediano inferior a 1. Esto sugiere que la intensidad VUT no se explica solo por rentabilidad bruta mediana y probablemente requiere factores de micro-localizacion, temporalidad y estructura turistica.

### Mallorca

Sigue siendo el caso mas claro de incentivo bruto:

- mayor `Rent_Gap` mediano;
- muy alta profesionalizacion;
- muy alta `PTD`.

Sin embargo, el modelo base de precios no arroja una pendiente significativa.

### Menorca

Muestra pequena y resultados mas inestables. El signo del Modelo B es negativo, pero sin significacion. Conviene tratar Menorca como caso exploratorio, no como base de conclusiones fuertes.

### Sevilla

Mantiene el hallazgo mas atipico en precios:

- `PTD_std` negativo y significativo.

Esto no invalida el marco teorico general. Lo que confirma es que la relacion entre densidad VUT y variacion anual del alquiler depende mucho del contexto urbano, del punto de partida del mercado y de variables omitidas.

### Valencia

Combina `Rent_Gap` mediano alto, `PTD` relativamente elevada y profesionalizacion fuerte. Aun asi, el Modelo B no es significativo en la especificacion base.

## 12. Implicaciones para las hipotesis del TFG

### Hipotesis 1: existe un incentivo economico diferencial hacia el uso turistico

Se mantiene respaldada en la submuestra financiera:

- Mallorca, Valencia, Menorca, Euskadi, Madrid y Sevilla tienen `Rent_Gap` mediano superior a 1.

Debe seguir redactandose como incentivo bruto, no como rentabilidad neta.

### Hipotesis 2: la VUT se alinea con el parque no principal

Es la hipotesis mejor sostenida por los resultados. El patron aparece con mucha claridad en el agregado nacional y en la mayoria de regiones.

### Hipotesis 3: la presion turistica se asocia con tension del alquiler, pero no de forma uniforme

Sigue siendo una hipotesis parcialmente respaldada y muy dependiente del contexto:

- Madrid apoya la version positiva;
- Sevilla la cuestiona en el modelo simple;
- el agregado nacional no cierra una conclusion fuerte.

### Hipotesis 4: la heterogeneidad territorial es central

Queda mucho mas reforzada en esta corrida que en la anterior. La mejora del Modelo B con efectos fijos e interacciones es demasiado grande como para tratar el promedio nacional como resultado autosuficiente.

## 13. Conclusiones provisionales

La corrida final deja una conclusion general bastante clara: Airbnb se comporta en Espana como un fenomeno fuertemente territorial, intensamente profesionalizado y alineado con el parque no principal, pero no traduce esa geografia en una unica pendiente nacional robusta sobre el alquiler.

Lo mas solido del TFG no esta en afirmar una causalidad unica sobre precios, sino en mostrar simultaneamente:

- que existe incentivo bruto en gran parte de la submuestra financiera;
- que la oferta VUT se apoya de forma muy consistente en vivienda no principal;
- que la profesionalizacion del mercado es alta;
- que el mecanismo precio-densidad cambia mucho entre regiones.

Esa combinacion de hallazgos, junto con la nueva separacion entre presencia y finanzas, deja el material listo para una redaccion de memoria mas precisa y mucho mejor alineada con la literatura.

## 14. Archivos de trazabilidad

- `all_regions_and_national_kpis_summary.csv`
- `all_regions_combined_analysis_data.csv`
- `national/national_analysis_data.csv`
- `national/national_regression_data.csv`
- `advanced_diagnostics/airbnb_financial_integrity_audit.csv`
- `advanced_diagnostics/selection_bias_summary.csv`
- `advanced_diagnostics/spatial_join_crs_audit.csv`
- `advanced_diagnostics/advanced_model_comparison.csv`
- `advanced_diagnostics/advanced_model_coefficients.csv`
- `advanced_diagnostics/formal_diagnostics.csv`
