import type { AirbnbFeatureCollection, RadiusKpiResponse } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export const apiBase = API_BASE;

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function geocodeMadridAddress(query: string): Promise<{ lng: number; lat: number } | null> {
  const q = encodeURIComponent(`${query}, Spain`);
  const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=${q}`;
  const response = await fetch(url, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    return null;
  }
  const data = (await response.json()) as Array<{ lat: string; lon: string }>;
  if (!data.length) {
    return null;
  }
  return {
    lat: Number(data[0].lat),
    lng: Number(data[0].lon),
  };
}

export async function fetchVariables(): Promise<Array<{ key: string; label: string }>> {
  const data = await fetchJson<{ variables: Array<{ key: string; label: string }> }>(`${API_BASE}/api/variables`);
  return data.variables;
}

export async function fetchSection(cusec: string): Promise<Record<string, unknown>> {
  const data = await fetchJson<{ section: Record<string, unknown> }>(`${API_BASE}/api/sections/${encodeURIComponent(cusec)}`);
  return data.section;
}

export async function fetchAirbnbBBox(
  minLng: number,
  minLat: number,
  maxLng: number,
  maxLat: number,
  limit = 1600,
  signal?: AbortSignal,
): Promise<AirbnbFeatureCollection> {
  const params = new URLSearchParams({
    min_lng: String(minLng),
    min_lat: String(minLat),
    max_lng: String(maxLng),
    max_lat: String(maxLat),
    limit: String(limit),
  });
  return fetchJson<AirbnbFeatureCollection>(`${API_BASE}/api/airbnb?${params.toString()}`, { signal });
}

export async function runRadiusAnalysis(payload: {
  lat: number;
  lng: number;
  radius_meters: number;
}): Promise<RadiusKpiResponse> {
  return fetchJson<RadiusKpiResponse>(`${API_BASE}/api/analysis/radius`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
