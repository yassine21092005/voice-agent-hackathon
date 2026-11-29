export interface ContactClaim { key: string; clientId: string; productId: string; minute: number; perLot: number; perDay: number }
export interface ContactResult { key: string; outcome: string }
export interface Eligibility { allowed: boolean; reason: string }
export interface RehearsalPlan { product: string; unit: string; cost: number; atRisk: number; expiresAt?: string | null;
  buyers: {clientId: string; name: string; orders: number; options: StudioOffer[]}[] }
export interface StudioOffer { qty: number; price: number; total: number; discount: number }
/** GET /api/campaigns/pack returns null when the lot or approved price is unavailable. */
export type CampaignPack = StudioOffer | null;
export interface StudioLine { who: "agent" | "client"; text: string; tag: string }
export interface StudioSample {
  id: string; product: string; unit: string; profile: string; outcome: string; offer: StudioOffer;
  lines: StudioLine[]; durationS: number; seed: number; tips: string[]; score?: number; evidence?: string[]; guardrailsOk: boolean;
}
export interface StudioTicket { ticket: string }
export interface StudioConfig {
  productId: string; opening: number; ceiling: number; markup: number; limit: number; seed: number;
  persona: string; profile: string; difficulty: string; apiCost: number; phoneCost: number;
}
export interface StudioForecast {
  calls: StudioSample[]; revenue: number; margin: number; recoveredQty: number; avoidedCost: number;
  apiCost: number; phoneCost: number; net: number; roi: number; interval: number[]; unit: string;
}
export interface StudioAudio { key: string; status: "absent" | "queued" | "working" | "ready" | "failed";
  progress: number; offsets?: number[]; duration?: number; message?: string }
