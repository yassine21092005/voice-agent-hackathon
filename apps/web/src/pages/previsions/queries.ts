import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { API_BASE, ApiRequestError } from "@/lib/api";
import { toast } from "@/ui/toast";
import type { ForecastBacktest, ProductForecast, ShortageOutlook } from "./types";

export { useMeta } from "@/lib/queries";
interface ForecastParams { date?: string; horizon?: number }

async function read<T>(path: string, params?: ForecastParams, empty?: () => T): Promise<T> {
  const query = new URLSearchParams();
  if (params?.date) query.set("date", params.date);
  if (params?.horizon !== undefined) query.set("horizon", String(params.horizon));
  try {
    const response = await fetch(`${API_BASE}/forecast/${path}${query.size ? `?${query}` : ""}`);
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new ApiRequestError(response.status, body.error?.code ?? `http_${response.status}`, body.error?.message || response.statusText || "Erreur");
    }
    if (response.status === 204 && empty) return empty();
    return await response.json() as T;
  } catch (cause) {
    const error = cause instanceof ApiRequestError ? cause :
      new ApiRequestError(0, "network", "Connexion interrompue. Vérifiez la commande avant de réessayer.");
    toast.error("Chargement impossible", error.message);
    throw error;
  }
}

export const useForecastShortages = (p?: ForecastParams) =>
  useQuery({ queryKey: ["stock", "forecast", "shortages", p ?? {}], queryFn: () => read<ShortageOutlook>("shortages", p), placeholderData: keepPreviousData });
export const useProductForecast = (id?: string, p?: ForecastParams) =>
  useQuery({ queryKey: ["stock", "forecast", "product", id, p ?? {}], queryFn: () => read<ProductForecast>(`products/${encodeURIComponent(id!)}`, p), enabled: !!id, placeholderData: keepPreviousData });
export const useForecastBacktest = () =>
  useQuery({ queryKey: ["forecast-backtest"], queryFn: () => read<ForecastBacktest | null>("backtest", undefined, () => null), staleTime: Infinity });
