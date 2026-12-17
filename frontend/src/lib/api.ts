/**
 * Typed client for the RouteWise FastAPI backend.
 * Types come from api-types.ts, generated from the backend's OpenAPI schema:
 *     npm run gen:api        (with the backend running)
 */
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type ParsedIntent = Schemas["ParsedIntent"];
export type ParseResponse = Schemas["ParseResponse"];
export type PersonaOut = Schemas["PersonaOut"];
export type Place = Schemas["Place"];
export type CompareRequest = Schemas["CompareRequest"];
export type CompareResponse = Schemas["CompareResponse"];
export type RouteOut = Schemas["RouteOut"];
export type PinOut = Schemas["PinOut"];
export type FactorOut = Schemas["FactorOut"];
export type StopPlan = Schemas["StopPlanOut"];
export type StopOption = Schemas["StopOptionOut"];

/** The area RouteWise covers (same box as the backend's OSM extract). */
export const BANGALORE_BOUNDS = { west: 77.4, south: 12.8, east: 77.85, north: 13.15 };

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError("Can't reach the RouteWise API - is uvicorn running on port 8000?", 0);
  }
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail))
        message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* response wasn't JSON - keep the status text */
    }
    throw new ApiError(message, res.status);
  }
  return (await res.json()) as T;
}

export const getPersonas = () => request<PersonaOut[]>("/personas");

export const parseIntent = (text: string) =>
  request<ParseResponse>("/parse-intent", { method: "POST", body: JSON.stringify({ text }) });

export const geocode = (q: string) =>
  request<Place[]>(`/geocode?q=${encodeURIComponent(q)}`);

export const compareRoutes = (body: CompareRequest) =>
  request<CompareResponse>("/routes/compare", { method: "POST", body: JSON.stringify(body) });

export function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : "Something went wrong";
}
