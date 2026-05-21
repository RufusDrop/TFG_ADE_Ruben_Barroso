export type VariableOption = {
  key: string;
  label: string;
};

export type RadiusKpiResponse = {
  input: {
    lat: number;
    lng: number;
    radius_meters: number;
    median_surface_m2: number;
  };
  kpis: {
    ptd: number | null;
    tao: number | null;
    rent_gap: number | null;
    viviendas_vacias_ponderadas: number | null;
    variacion_alquiler_23_24: number | null;
  };
  support: Record<string, number | null>;
};

export type AirbnbFeatureCollection = GeoJSON.FeatureCollection<
  GeoJSON.Point,
  {
    listing_id: number;
    price_eur: number;
    estimated_revenue_l365: number | null;
    host_listings_count: number | null;
  }
>;
