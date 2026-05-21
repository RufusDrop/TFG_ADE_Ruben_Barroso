# Precauciones metodologicas y auditoria critica del analisis econometrico

Este documento resume las cautelas que deben mantenerse al redactar la memoria tras la corrida final del pipeline econometrico.

## 1. Alcance empirico real

La version final del analisis trabaja con tres niveles de muestra:

- presencia: 5.591 secciones censales, el 15,22% del marco `merged_data`;
- financiera: 3.850 secciones, el 10,48%;
- regresion nacional: 4.678 secciones, el 12,74%.

La lectura nacional debe formularse como una sintesis de mercados turisticos relevantes con datos adecuados, no como un censo exhaustivo de Espana.

## 2. Barcelona y Girona

Barcelona y Girona ya no deben tratarse como regiones "sin analisis". La situacion correcta es esta:

- si son validas para presencia, densidad y modelos no financieros;
- no son validas para `Rent_Gap` ni para graficos o inferencias que requieran `price` o `estimated_revenue_l365d`.

Hechos verificados:

- Barcelona: 11.745 listings `Entire home/apt` con coordenadas validas y 846 secciones enlazadas; `price` y `estimated_revenue_l365d` nulos en 100%.
- Girona: 16.069 listings `Entire home/apt` con coordenadas validas y 446 secciones enlazadas; `price` y `estimated_revenue_l365d` nulos en 100%.

Interpretacion correcta:

El problema sigue siendo financiero y de origen. No es un problema de CRS, ni de `spatial join`, ni de ETL.

## 3. Causalidad y falacia ecologica

La unidad de analisis es el CUSEC. Por tanto:

- los coeficientes describen asociaciones territoriales;
- no identifican decisiones individuales de hogares o propietarios;
- no prueban causalidad fuerte por si solos.

La causalidad inversa sigue siendo plausible:

- barrios con alquileres ya tensionados pueden atraer Airbnb;
- Airbnb puede contribuir despues a tensionar aun mas esos mismos barrios.

## 4. El Modelo B no debe sobrerreivindicarse

El modelo nacional base de precios mantiene una pendiente positiva de `PTD_std`, pero no significativa:

- `PTD_std = 0,001595`
- `p = 0,371`

Ademas, el ajuste base es muy bajo:

- `adj R2 = 0,0058`

La memoria no debe presentar este resultado como prueba nacional cerrada de que Airbnb encarece el alquiler en toda Espana. La formulacion defendible es:

"La asociacion media nacional es positiva pero debil, mientras que la evidencia regional muestra heterogeneidad importante."

## 5. La heterogeneidad regional no es un detalle

Los modelos nacionales mejoran mucho al introducir contexto regional:

- `B_base_price_change_HC3`: `adj R2 = 0,0058`
- `B_region_fixed_effects_HC3`: `adj R2 = 0,0903`
- `B_PTD_region_interactions_HC3`: `adj R2 = 0,0930`

Esto obliga a una cautela central:

No debe redactarse el agregado nacional como si resumiera un mecanismo unico y homogeneo para todas las regiones.

## 6. Heterocedasticidad y forma residual

En el modelo nacional base:

- Breusch-Pagan `p = 0,000087`
- White `p = 0,000006`
- Jarque-Bera `p < 0,001`

Consecuencia:

`HC3` mejora la inferencia frente a heterocedasticidad, pero no resuelve endogeneidad ni causalidad inversa. La no normalidad residual refuerza la necesidad de mantener prudencia inferencial.

## 7. El ICA debe leerse con cuidado

Todas las regiones quedan etiquetadas como `Activacion` en esta corrida. Eso no significa:

- que Airbnb no desplace residentes;
- que toda la oferta proceda de vivienda vacia;
- que no exista compra para uso turistico.

La lectura correcta es:

"La oferta VUT se alinea territorialmente mas con el stock no principal que con el principal."

Eso es un resultado fuerte y util. Pero no equivale a una prueba directa de inocuidad social.

## 8. Profesionalizacion: mejora del analisis, no solucion de endogeneidad

La nueva incorporacion de profesionalizacion es un avance real:

- 73,45% de los listings nacionales pertenecen a hosts con mas de un anuncio;
- 54,22% a hosts con mas de cinco anuncios.

Sin embargo, estas variables siguen siendo contemporaneas al propio fenomeno Airbnb. Sirven para describir la estructura del mercado y para robusteces adicionales, pero no convierten el diseno en causal.

## 9. Sesgo de seleccion territorial

La muestra de presencia tiene, frente al marco nacional:

- renta mediana del hogar mas alta;
- alquiler 2023 mas alto;
- alquiler 2024 mas alto.

Esto confirma que el TFG esta capturando principalmente mercados urbanamente tensionados y turisticamente relevantes. No es un error; si es una condicion de interpretacion que debe explicitarse.

## 10. Recomendacion de redaccion para la memoria

La memoria deberia mantener tres niveles de lenguaje:

1. descripcion de presencia, densidad, absorcion y `Rent_Gap`;
2. asociaciones econometricas robustas con OLS `HC3`;
3. interpretaciones economicas plausibles, siempre separadas de causalidad fuerte.

La mejor manera de cerrar las conclusiones no es afirmar una verdad unica nacional, sino subrayar:

- incentivo bruto en buena parte de la submuestra financiera;
- fuerte alineacion con vivienda no principal;
- profesionalizacion elevada;
- heterogeneidad clara en el canal de precios.

## 11. Juicio final de cautela

Tras la correccion metodologica ejecutada, el pipeline es mas coherente que antes y la muestra de presencia esta mejor aprovechada. Aun asi, el TFG sigue siendo:

- espacial;
- transversal en su nucleo;
- descriptivo-explicativo;
- no experimental.

Ese marco no debilita el trabajo. Lo que exige es un uso disciplinado del lenguaje y una separacion clara entre hallazgos robustos, interpretaciones plausibles y afirmaciones causales que deben reservarse para futuras extensiones.
