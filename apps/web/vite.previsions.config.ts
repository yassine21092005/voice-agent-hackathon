import { defineConfig, mergeConfig } from "vite";
import base from "./vite.config";

// Only the new endpoint has its own upstream. Preserve the existing /api and WebSocket proxies.
export default defineConfig(async (env) => {
  const original = typeof base === "function" ? await base(env) : base;
  const forecast = { "/api/forecast": { target: process.env.FORECAST_TARGET || "http://localhost:4026", changeOrigin: true } };
  const config = mergeConfig(original, {});
  config.server = { ...config.server, proxy: { ...forecast, ...config.server?.proxy } };
  return config;
});
