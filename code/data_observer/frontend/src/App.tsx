import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Map, { Layer, Popup, Source, type MapLayerMouseEvent, type MapRef, type ViewState } from "react-map-gl/maplibre";
import maplibregl from "maplibre-gl";
import { circle as turfCircle } from "@turf/turf";
import type { FeatureCollection, Polygon } from "geojson";
import { apiBase, fetchAirbnbBBox, fetchSection, fetchVariables, geocodeMadridAddress, runRadiusAnalysis } from "./api";
import type { AirbnbFeatureCollection, RadiusKpiResponse, VariableOption } from "./types";
import "maplibre-gl/dist/maplibre-gl.css";

const DEFAULT_VARIABLES: VariableOption[] = [
  { key: "renta_media_hogar", label: "Renta media por hogar (2023)" },
  { key: "alqm2_23", label: "Precio Alquiler EUR/m2 (2023)" },
  { key: "alqm2_24", label: "Precio Alquiler EUR/m2 (2024)" },
  { key: "var_alq_23_24", label: "Variacion Alquiler 23-24" },
  { key: "poblacion_total", label: "Poblacion Total (2023)" },
];

const INITIAL_VIEW: Partial<ViewState> = {
  longitude: -3.7038,
  latitude: 40.4168,
  zoom: 5.5,
};

const EMPTY_AIRBNB: AirbnbFeatureCollection = {
  type: "FeatureCollection",
  features: [],
};

type LegendConfig = {
  title: string;
  unit: string;
  stops: [number, number, number, number];
};

type KpiInfo = {
  key: string;
  title: string;
  suffix?: string;
  asPercent?: boolean;
  description: string;
};

const KPI_INFO: KpiInfo[] = [
  {
    key: "ptd",
    title: "PTD",
    suffix: "‰",
    description: "Presion Turistica Demografica: (VUTs / poblacion ponderada) * 1000.",
  },
  {
    key: "tao",
    title: "TAO",
    suffix: "%",
    asPercent: true,
    description: "Tasa de Absorcion de Oferta: (VUTs / viviendas totales ponderadas) * 100.",
  },
  {
    key: "rent_gap",
    title: "Rent Gap",
    description: "Mediana ingresos Airbnb L365 / (alquiler m2 * superficie mediana * 12).",
  },
  {
    key: "viviendas_vacias_ponderadas",
    title: "Vacias Pond.",
    description: "Suma ponderada por area de viviendas no principales en el radio.",
  },
  {
    key: "variacion_alquiler_23_24",
    title: "Var. Alq 23-24",
    suffix: " EUR/m2",
    description: "Media ponderada por area de la variacion de alquiler entre 2023 y 2024.",
  },
];

function formatNumber(value: number | null, decimals = 2): string {
  if (value === null || Number.isNaN(value)) {
    return "N/D";
  }
  return new Intl.NumberFormat("es-ES", {
    maximumFractionDigits: decimals,
    minimumFractionDigits: 0,
  }).format(value);
}

function getLegendConfig(variable: string): LegendConfig {
  switch (variable) {
    case "renta_media_hogar":
      return { title: "Renta media por hogar", unit: "EUR", stops: [12000, 18000, 26000, 38000] };
    case "alqm2_23":
      return { title: "Alquiler 2023", unit: "EUR/m2", stops: [8, 12, 16, 24] };
    case "alqm2_24":
      return { title: "Alquiler 2024", unit: "EUR/m2", stops: [8, 12, 16, 24] };
    case "var_alq_23_24":
      return { title: "Variacion alquiler 23-24", unit: "EUR/m2", stops: [-1, 0, 1, 3] };
    case "poblacion_total":
      return { title: "Poblacion total", unit: "habitantes", stops: [1200, 2200, 3500, 5000] };
    default:
      return { title: "Indicador", unit: "", stops: [0, 10, 20, 30] };
  }
}

export default function App() {
  const mapRef = useRef<MapRef | null>(null);
  const loadTimerRef = useRef<number | null>(null);
  const airbnbAbortRef = useRef<AbortController | null>(null);
  const lastAirbnbKeyRef = useRef<string>("");

  const [variableOptions, setVariableOptions] = useState<VariableOption[]>(DEFAULT_VARIABLES);
  const [selectedVariable, setSelectedVariable] = useState<string>(DEFAULT_VARIABLES[0].key);
  const [showAirbnb, setShowAirbnb] = useState(true);
  const [showPois, setShowPois] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [search, setSearch] = useState("");
  const [radiusMode, setRadiusMode] = useState(false);
  const [radiusMeters, setRadiusMeters] = useState(500);
  const [kpis, setKpis] = useState<RadiusKpiResponse | null>(null);
  const [radiusGeoJson, setRadiusGeoJson] = useState<FeatureCollection<Polygon> | null>(null);
  const [airbnbData, setAirbnbData] = useState<AirbnbFeatureCollection>(EMPTY_AIRBNB);
  const [airbnbError, setAirbnbError] = useState<string | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [sectionData, setSectionData] = useState<Record<string, unknown> | null>(null);
  const [sectionId, setSectionId] = useState<string | null>(null);
  const [hoveredCusec, setHoveredCusec] = useState<string | null>(null);
  const [selectedCusec, setSelectedCusec] = useState<string | null>(null);
  const [firstSymbolLayerId, setFirstSymbolLayerId] = useState<string | null>(null);
  const [hoveredAirbnb, setHoveredAirbnb] = useState<{
    lng: number;
    lat: number;
    price: number;
    revenue: number | null;
    hostCount: number | null;
  } | null>(null);

  useEffect(() => {
    fetchVariables()
      .then((items) => {
        const fallback = items.length ? items : DEFAULT_VARIABLES;
        setVariableOptions(fallback);
        if (!fallback.some((x) => x.key === selectedVariable)) {
          setSelectedVariable(fallback[0].key);
        }
      })
      .catch(() => setVariableOptions(DEFAULT_VARIABLES));
  }, [selectedVariable]);

  const applyPoiVisibility = useCallback((visible: boolean) => {
    if (!mapRef.current) {
      return;
    }
    const map = mapRef.current.getMap();
    const style = map.getStyle();
    if (!style?.layers) {
      return;
    }
    style.layers.forEach((layer) => {
      const id = layer.id.toLowerCase();
      const isPoiLayer = id.startsWith("poi") || id.includes("-poi-") || id.includes("_poi_");
      if (isPoiLayer) {
        map.setLayoutProperty(layer.id, "visibility", visible ? "visible" : "none");
      }
    });
  }, []);

  const loadAirbnb = useCallback(async () => {
    if (!showAirbnb || !mapRef.current) {
      setAirbnbData(EMPTY_AIRBNB);
      lastAirbnbKeyRef.current = "";
      return;
    }
    const zoom = mapRef.current.getZoom();
    if (zoom < 6) {
      setAirbnbData(EMPTY_AIRBNB);
      setAirbnbError("Haz zoom para cargar VUTs y mejorar rendimiento.");
      lastAirbnbKeyRef.current = "";
      return;
    }

    const bounds = mapRef.current.getBounds();
    if (!bounds) {
      return;
    }

    const key = [
      zoom < 7 ? 6 : zoom < 9 ? 8 : 10,
      bounds.getWest().toFixed(2),
      bounds.getSouth().toFixed(2),
      bounds.getEast().toFixed(2),
      bounds.getNorth().toFixed(2),
    ].join("|");
    if (lastAirbnbKeyRef.current === key) {
      return;
    }
    lastAirbnbKeyRef.current = key;

    const limit = zoom < 7 ? 700 : zoom < 9 ? 1200 : 2400;
    airbnbAbortRef.current?.abort();
    const controller = new AbortController();
    airbnbAbortRef.current = controller;

    try {
      const data = await fetchAirbnbBBox(
        bounds.getWest(),
        bounds.getSouth(),
        bounds.getEast(),
        bounds.getNorth(),
        limit,
        controller.signal,
      );
      setAirbnbData(data);
      setAirbnbError(null);
    } catch (error) {
      if (controller.signal.aborted) {
        return;
      }
      setAirbnbError(error instanceof Error ? error.message : "No se pudieron cargar VUTs.");
    }
  }, [showAirbnb]);

  const scheduleAirbnbLoad = useCallback(() => {
    if (loadTimerRef.current) {
      window.clearTimeout(loadTimerRef.current);
    }
    loadTimerRef.current = window.setTimeout(() => {
      void loadAirbnb();
    }, 120);
  }, [loadAirbnb]);

  useEffect(() => {
    scheduleAirbnbLoad();
    return () => {
      if (loadTimerRef.current) {
        window.clearTimeout(loadTimerRef.current);
      }
      airbnbAbortRef.current?.abort();
    };
  }, [scheduleAirbnbLoad]);

  useEffect(() => {
    applyPoiVisibility(showPois);
  }, [applyPoiVisibility, showPois]);

  const legend = useMemo(() => getLegendConfig(selectedVariable), [selectedVariable]);

  const sectionFillPaint = useMemo(() => {
    const [a, b, c, d] = legend.stops;
    return {
      "fill-color": [
        "interpolate",
        ["linear"],
        ["coalesce", ["to-number", ["get", selectedVariable]], 0],
        a,
        "#f1d9a9",
        b,
        "#e6ab57",
        c,
        "#db7c2f",
        d,
        "#0a6d6d",
      ],
      "fill-opacity": 0.58,
    };
  }, [legend.stops, selectedVariable]);

  const onMapClick = useCallback(
    async (event: MapLayerMouseEvent) => {
      const lng = event.lngLat.lng;
      const lat = event.lngLat.lat;

      if (radiusMode) {
        const circle = turfCircle([lng, lat], radiusMeters / 1000, { units: "kilometers", steps: 96 });
        setRadiusGeoJson({ type: "FeatureCollection", features: [circle] });
        setSectionData(null);
        try {
          const response = await runRadiusAnalysis({ lat, lng, radius_meters: radiusMeters });
          setKpis(response);
          setBackendError(null);
        } catch (error) {
          setBackendError(error instanceof Error ? error.message : "Error en analisis de radio.");
        }
        return;
      }

      const feature = event.features?.find((f) => f.layer.id === "sections-fill");
      if (!feature) {
        return;
      }
      const cusec = String(feature.properties?.cusec ?? "");
      if (!cusec) {
        return;
      }
      setSelectedCusec(cusec);
      try {
        const section = await fetchSection(cusec);
        setSectionData(section);
        setSectionId(cusec);
        setBackendError(null);
      } catch (error) {
        setBackendError(error instanceof Error ? error.message : "No se pudo cargar la seccion.");
      }
    },
    [radiusMeters, radiusMode],
  );

  const onMouseMove = useCallback(
    (event: MapLayerMouseEvent) => {
      const map = mapRef.current;
      if (!map) {
        setHoveredAirbnb(null);
        setHoveredCusec(null);
        return;
      }

      const sectionFeature = event.features?.find((f) => f.layer.id === "sections-fill");
      setHoveredCusec(sectionFeature ? String(sectionFeature.properties?.cusec ?? "") : null);

      if (!showAirbnb) {
        setHoveredAirbnb(null);
        return;
      }
      const native = map.getMap();
      if (!native.getLayer("airbnb-points")) {
        setHoveredAirbnb(null);
        return;
      }
      const features = map.queryRenderedFeatures(event.point, { layers: ["airbnb-points"] });
      if (!features.length) {
        setHoveredAirbnb(null);
        return;
      }
      const feature = features[0];
      const coords = feature.geometry.type === "Point" ? feature.geometry.coordinates : null;
      if (!coords) {
        setHoveredAirbnb(null);
        return;
      }
      setHoveredAirbnb({
        lng: Number(coords[0]),
        lat: Number(coords[1]),
        price: Number(feature.properties?.price_eur ?? 0),
        revenue:
          feature.properties?.estimated_revenue_l365 !== null &&
          feature.properties?.estimated_revenue_l365 !== undefined
            ? Number(feature.properties.estimated_revenue_l365)
            : null,
        hostCount:
          feature.properties?.host_listings_count !== null &&
          feature.properties?.host_listings_count !== undefined
            ? Number(feature.properties.host_listings_count)
            : null,
      });
    },
    [showAirbnb],
  );

  const handleSearch = useCallback(async () => {
    if (!search.trim() || !mapRef.current) {
      return;
    }
    const result = await geocodeMadridAddress(search.trim());
    if (!result) {
      setBackendError("Direccion no encontrada.");
      return;
    }
    mapRef.current.flyTo({
      center: [result.lng, result.lat],
      zoom: 13,
      duration: 1200,
    });
    setBackendError(null);
  }, [search]);

  return (
    <div className="h-screen w-screen bg-brand-bg text-brand-ink">
      <header className="flex h-16 items-center gap-3 border-b border-black/10 bg-gradient-to-r from-brand-panel to-brand-accentSoft px-4">
        <h1 className="text-base font-semibold tracking-wide md:text-lg">
          Observatorio de datos: Vivienda Turistica en España
        </h1>
        <div className="ml-auto flex w-full max-w-xl items-center gap-2">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => (e.key === "Enter" ? void handleSearch() : null)}
            className="w-full rounded-xl border border-black/15 bg-white px-3 py-2 text-sm outline-none ring-brand-accent focus:ring-2"
            placeholder="Buscar direccion..."
          />
          <button onClick={() => void handleSearch()} className="rounded-xl bg-brand-accent px-3 py-2 text-sm font-semibold text-white">
            Buscar
          </button>
        </div>
        <button
          onClick={() => setShowHelp(true)}
          className="rounded-xl border border-brand-accent bg-white px-3 py-2 text-xs font-semibold text-brand-accent md:text-sm"
          aria-label="Ayuda"
        >
          ¿Que estoy viendo?
        </button>
      </header>

      <main className="flex h-[calc(100vh-4rem)] flex-col md:flex-row">
        <aside className="w-full overflow-y-auto border-b border-black/10 bg-brand-panel p-4 shadow-panel md:w-[440px] md:border-b-0 md:border-r">
          <div className="space-y-4">
            <section>
              <h2 className="text-sm font-semibold uppercase tracking-wide">Capas y Variables</h2>
              <label className="mt-2 block text-xs font-medium">Variable de analisis</label>
              <select
                value={selectedVariable}
                onChange={(e) => setSelectedVariable(e.target.value)}
                className="mt-1 w-full rounded-lg border border-black/15 bg-white px-3 py-2 text-sm"
              >
                {variableOptions.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.label}
                  </option>
                ))}
              </select>
              <div className="mt-3 space-y-2 text-sm">
                <label className="flex items-center justify-between rounded-lg border border-black/10 px-3 py-2">
                  <span>Puntos Airbnb (VUTs)</span>
                  <input type="checkbox" checked={showAirbnb} onChange={(e) => setShowAirbnb(e.target.checked)} />
                </label>
                <label className="flex items-center justify-between rounded-lg border border-black/10 px-3 py-2">
                  <span>POIs basicos (OSM)</span>
                  <input type="checkbox" checked={showPois} onChange={(e) => setShowPois(e.target.checked)} />
                </label>
                <p className="rounded-lg bg-white/70 px-3 py-2 text-xs text-black/70">
                  POIs basicos = etiquetas y puntos de interes del mapa base (parques, comercios, estaciones, servicios).
                  Activarlo muestra mas contexto urbano; desactivarlo limpia el mapa.
                </p>
              </div>
            </section>

            <section className="rounded-xl border border-black/10 bg-white p-3">
              <h3 className="text-sm font-semibold">{legend.title}</h3>
              <div className="mt-2 h-3 rounded-full bg-gradient-to-r from-[#f1d9a9] via-[#db7c2f] to-[#0a6d6d]" />
              <div className="mt-2 grid grid-cols-4 text-[11px] text-black/70">
                {legend.stops.map((s) => (
                  <span key={s}>{formatNumber(s, 0)}</span>
                ))}
              </div>
              <div className="text-[11px] text-black/60">{legend.unit}</div>
            </section>

            <section className="rounded-xl bg-gradient-to-br from-brand-accentSoft to-white p-3">
              <h2 className="text-sm font-semibold uppercase tracking-wide">Analisis de Radio</h2>
              <label className="mt-2 flex items-center justify-between rounded-lg bg-white/70 px-3 py-2 text-sm">
                <span>Modo radio</span>
                <input type="checkbox" checked={radiusMode} onChange={(e) => setRadiusMode(e.target.checked)} />
              </label>
              <label className="mt-2 block text-xs font-medium">Radio (m): {radiusMeters}</label>
              <input
                type="range"
                min={150}
                max={20000}
                step={100}
                value={radiusMeters}
                onChange={(e) => setRadiusMeters(Number(e.target.value))}
                className="w-full"
              />
              <p className="mt-2 text-xs text-black/70">Con modo radio activo, haz clic en el mapa para calcular KPIs.</p>
            </section>

            <section className="grid grid-cols-2 gap-2">
              {KPI_INFO.map((meta) => (
                <KpiCard
                  key={meta.key}
                  title={meta.title}
                  value={(() => {
                    const raw = (kpis?.kpis as Record<string, number | null> | undefined)?.[meta.key] ?? null;
                    if (raw === null) {
                      return null;
                    }
                    return meta.asPercent ? raw * 100 : raw;
                  })()}
                  suffix={meta.suffix}
                  tooltip={meta.description}
                />
              ))}
            </section>

            {airbnbError && <div className="rounded-lg bg-red-100 px-3 py-2 text-xs text-red-800">{airbnbError}</div>}
            {backendError && <div className="rounded-lg bg-red-100 px-3 py-2 text-xs text-red-800">{backendError}</div>}
          </div>
        </aside>

        <section className="relative flex-1">
          <Map
            ref={mapRef}
            mapLib={maplibregl}
            initialViewState={INITIAL_VIEW}
            mapStyle="https://tiles.openfreemap.org/styles/liberty"
            interactiveLayerIds={["sections-fill"]}
            onLoad={() => {
              scheduleAirbnbLoad();
              applyPoiVisibility(showPois);
              const styleLayers = mapRef.current?.getMap().getStyle()?.layers ?? [];
              const firstSymbol = styleLayers.find((layer) => layer.type === "symbol");
              setFirstSymbolLayerId(firstSymbol?.id ?? null);
            }}
            onMoveEnd={scheduleAirbnbLoad}
            onMouseMove={onMouseMove}
            onMouseLeave={() => {
              setHoveredAirbnb(null);
              setHoveredCusec(null);
            }}
            onClick={(event) => void onMapClick(event)}
            onError={(e) => {
              const msg = (e as unknown as { error?: { message?: string } }).error?.message;
              if (msg) {
                setBackendError(msg);
              }
            }}
          >
            <Source id="census-source" type="vector" tiles={[`${apiBase}/api/tiles/{z}/{x}/{y}.pbf?variable=${selectedVariable}`]}>
              <Layer
                id="sections-fill"
                source-layer="sections"
                type="fill"
                paint={sectionFillPaint as any}
                beforeId={firstSymbolLayerId ?? undefined}
              />
              <Layer
                id="sections-line"
                source-layer="sections"
                type="line"
                paint={{ "line-color": "#184141", "line-width": 0.5, "line-opacity": 0.22 }}
                beforeId={firstSymbolLayerId ?? undefined}
              />
              <Layer
                id="sections-hover-line"
                source-layer="sections"
                type="line"
                filter={["==", ["get", "cusec"], hoveredCusec ?? ""]}
                paint={{ "line-color": "#f7fbff", "line-width": 1.8, "line-opacity": 0.95 }}
                beforeId={firstSymbolLayerId ?? undefined}
              />
              <Layer
                id="sections-selected-line"
                source-layer="sections"
                type="line"
                filter={["==", ["get", "cusec"], selectedCusec ?? ""]}
                paint={{ "line-color": "#0b3247", "line-width": 2.4, "line-opacity": 1 }}
                beforeId={firstSymbolLayerId ?? undefined}
              />
            </Source>

            {showAirbnb && (
              <Source id="airbnb-source" type="geojson" data={airbnbData}>
                <Layer
                  id="airbnb-points"
                  type="circle"
                  paint={{
                    "circle-radius": [
                      "interpolate",
                      ["linear"],
                      ["zoom"],
                      6,
                      [
                        "interpolate",
                        ["linear"],
                        ["coalesce", ["to-number", ["get", "estimated_revenue_l365"]], 0],
                        0,
                        2.4,
                        10000,
                        3.4,
                        30000,
                        4.6,
                        70000,
                        6.2,
                      ],
                      10,
                      [
                        "interpolate",
                        ["linear"],
                        ["coalesce", ["to-number", ["get", "estimated_revenue_l365"]], 0],
                        0,
                        3.8,
                        10000,
                        5,
                        30000,
                        6.5,
                        70000,
                        8.4,
                      ],
                      14,
                      [
                        "interpolate",
                        ["linear"],
                        ["coalesce", ["to-number", ["get", "estimated_revenue_l365"]], 0],
                        0,
                        5,
                        10000,
                        6.5,
                        30000,
                        8.5,
                        70000,
                        11,
                      ],
                    ],
                    "circle-color": "#db7c2f",
                    "circle-stroke-color": "#fff",
                    "circle-stroke-width": 1,
                    "circle-opacity": 0.83,
                  }}
                  beforeId={firstSymbolLayerId ?? undefined}
                />
              </Source>
            )}

            {radiusGeoJson && (
              <Source id="radius-source" type="geojson" data={radiusGeoJson}>
                <Layer
                  id="radius-fill"
                  type="fill"
                  paint={{ "fill-color": "#0a6d6d", "fill-opacity": 0.14 }}
                  beforeId={firstSymbolLayerId ?? undefined}
                />
                <Layer
                  id="radius-line"
                  type="line"
                  paint={{ "line-color": "#0a6d6d", "line-width": 2.2 }}
                  beforeId={firstSymbolLayerId ?? undefined}
                />
              </Source>
            )}

            {hoveredAirbnb && (
              <Popup longitude={hoveredAirbnb.lng} latitude={hoveredAirbnb.lat} closeButton={false} closeOnClick={false} offset={14}>
                <div className="text-xs">
                  <div><b>Precio/noche:</b> {formatNumber(hoveredAirbnb.price)} EUR</div>
                  <div><b>Rentabilidad L365:</b> {formatNumber(hoveredAirbnb.revenue)} EUR</div>
                  <div><b>Host Listings:</b> {formatNumber(hoveredAirbnb.hostCount, 0)}</div>
                </div>
              </Popup>
            )}
          </Map>

          {sectionData && !radiusMode && (
            <div className="absolute right-2 top-2 z-10 max-h-[calc(100%-1rem)] w-[360px] overflow-y-auto rounded-xl border border-black/10 bg-white p-3 shadow-panel">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-sm font-semibold">Seccion censal {sectionId}</h3>
                <button
                  onClick={() => {
                    setSectionData(null);
                    setSelectedCusec(null);
                  }}
                  className="rounded border border-black/15 px-2 py-1 text-xs"
                >
                  Cerrar
                </button>
              </div>
              <div className="space-y-1 text-xs">
                {Object.entries(sectionData).map(([key, value]) => (
                  <div key={key} className="flex items-start justify-between gap-2 border-b border-black/5 py-1">
                    <span className="font-medium">{key}</span>
                    <span className="text-right">{String(value ?? "N/D")}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      </main>

      {showHelp && <HelpModal onClose={() => setShowHelp(false)} />}
    </div>
  );
}

function KpiCard({
  title,
  value,
  suffix = "",
  tooltip,
}: {
  title: string;
  value: number | null;
  suffix?: string;
  tooltip: string;
}) {
  return (
    <article className="group relative rounded-xl border border-black/10 bg-white p-3">
      <h4 className="text-[11px] uppercase tracking-wide text-black/65">{title}</h4>
      <p className="mt-1 text-lg font-semibold text-brand-accent">
        {formatNumber(value)}
        {suffix}
      </p>
      <div className="pointer-events-none absolute left-2 top-2 flex h-4 w-4 items-center justify-center rounded-full border border-black/20 text-[10px] text-black/60">
        ?
      </div>
      <div className="pointer-events-none absolute bottom-[calc(100%+6px)] left-0 z-30 hidden w-56 rounded-lg bg-black px-2 py-2 text-[11px] text-white shadow-lg group-hover:block">
        {tooltip}
      </div>
    </article>
  );
}

function HelpModal({ onClose }: { onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/45 p-4">
      <article className="max-h-[88vh] w-full max-w-5xl overflow-y-auto rounded-2xl bg-white p-6 shadow-panel">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-xl font-semibold">¿Que estoy viendo?</h2>
          <button onClick={onClose} className="rounded-lg border border-black/20 px-3 py-1 text-sm">
            Cerrar
          </button>
        </div>
        <div className="space-y-4 text-sm leading-relaxed">
          <section className="rounded-lg bg-brand-accentSoft/60 p-3">
            <p>
              Observatorio de datos creado por <b>Ruben Barroso Garcia</b> para su TFG de Administracion de Empresas (2026):
              <i> Nombre por decidir</i>. Tutor: <b>Juan Jose De Lucio Fernandez</b>.
            </p>
          </section>
          <section>
            <h3 className="font-semibold">Alcance y objetivo del observatorio</h3>
            <p>
              Esta herramienta analiza como la vivienda turistica influye en el mercado residencial en Espana. Cruza oferta
              Airbnb con demografia, renta, parque de viviendas y precios oficiales de alquiler para visualizar incentivos,
              presion sobre oferta y externalidades en precios.
            </p>
          </section>
          <section>
            <h3 className="font-semibold">Fuentes de datos integradas</h3>
            <p>
              Inside Airbnb (scrape septiembre 2025, metricas L365), INE Censo anual de poblacion (2023), INE Censo de
              Viviendas 2021 (t18_1, t19_1, t19_2), SERPAVI-MIVAU (alqm2 2023 y 2024, superficie mediana), y cartografia
              oficial INE 2023 de secciones censales (EPSG:25830).
            </p>
          </section>
          <section>
            <h3 className="font-semibold">Como leer el mapa</h3>
            <p>
              La capa de color representa la variable socioeconomica seleccionada. Los puntos naranjas son VUTs filtradas a
              "entire home/apt". El contorno claro aparece al pasar el raton por una seccion; el contorno oscuro fija la
              seleccion al hacer clic.
            </p>
          </section>
          <section>
            <h3 className="font-semibold">Modo radio y motor analitico</h3>
            <p>
              Con "modo radio" activo (hasta 20 km), el sistema aplica interpolacion areal: cada seccion aporta segun el
              porcentaje de area cubierta por el buffer. Con ello calcula PTD, TAO, Rent Gap, viviendas vacias ponderadas y
              variacion de alquiler 2023-2024 en tiempo real.
            </p>
          </section>
          <section>
            <h3 className="font-semibold">POIs basicos (OSM)</h3>
            <p>
              El interruptor POIs muestra u oculta etiquetas y puntos de interes del mapa base (servicios, equipamientos,
              comercio, transporte, parques). No altera los KPI ni la base estadistica; solo el contexto visual.
            </p>
          </section>
          <section>
            <h3 className="font-semibold">Diccionario resumido de variables</h3>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-xs">
                <thead>
                  <tr className="bg-black/5">
                    <th className="border border-black/10 p-2 text-left">Variable</th>
                    <th className="border border-black/10 p-2 text-left">Definicion</th>
                    <th className="border border-black/10 p-2 text-left">Ano</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="border border-black/10 p-2">renta_media_hogar</td>
                    <td className="border border-black/10 p-2">Renta neta media anual por hogar.</td>
                    <td className="border border-black/10 p-2">2023</td>
                  </tr>
                  <tr>
                    <td className="border border-black/10 p-2">alqm2_23</td>
                    <td className="border border-black/10 p-2">Alquiler mensual mediano por m2.</td>
                    <td className="border border-black/10 p-2">2023</td>
                  </tr>
                  <tr>
                    <td className="border border-black/10 p-2">alqm2_24</td>
                    <td className="border border-black/10 p-2">Alquiler mensual mediano por m2.</td>
                    <td className="border border-black/10 p-2">2024</td>
                  </tr>
                  <tr>
                    <td className="border border-black/10 p-2">var_alq_23_24</td>
                    <td className="border border-black/10 p-2">Diferencia alqm2_24 - alqm2_23.</td>
                    <td className="border border-black/10 p-2">2023-2024</td>
                  </tr>
                  <tr>
                    <td className="border border-black/10 p-2">poblacion_total</td>
                    <td className="border border-black/10 p-2">Poblacion residente total.</td>
                    <td className="border border-black/10 p-2">2023</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </article>
    </div>
  );
}
