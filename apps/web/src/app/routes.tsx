/** All routes. One page = one folder in src/pages/<name>/index.tsx (default export). */
import { createBrowserRouter } from "react-router-dom";
import { AppShell } from "./AppShell";
import { NotFound } from "./NotFound";
import DashboardPage from "@/pages/dashboard";

export const router = createBrowserRouter([
  { path: "/panier", lazy: async () => ({ Component: (await import("@/pages/buyer")).default }) },
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "orders", lazy: async () => ({ Component: (await import("@/pages/orders")).default }) },
      { path: "orders/:id", lazy: async () => ({ Component: (await import("@/pages/order-detail")).default }) },
      { path: "clients", lazy: async () => ({ Component: (await import("@/pages/clients")).default }) },
      { path: "clients/:id", lazy: async () => ({ Component: (await import("@/pages/client-detail")).default }) },
      { path: "products", lazy: async () => ({ Component: (await import("@/pages/products")).default }) },
      { path: "products/:id", lazy: async () => ({ Component: (await import("@/pages/product-detail")).default }) },
      { path: "stock", lazy: async () => ({ Component: (await import("@/pages/stock")).default }) },
      { path: "purchase-orders", lazy: async () => ({ Component: (await import("@/pages/purchase-orders")).default }) },
      { path: "purchase-orders/:id", lazy: async () => ({ Component: (await import("@/pages/purchase-order-detail")).default }) },
      { path: "suppliers", lazy: async () => ({ Component: (await import("@/pages/suppliers")).default }) },
      { path: "suppliers/:id", lazy: async () => ({ Component: (await import("@/pages/supplier-detail")).default }) },
      { path: "receivables", lazy: async () => ({ Component: (await import("@/pages/receivables")).default }) },
      { path: "invoices", lazy: async () => ({ Component: (await import("@/pages/invoices")).default }) },
      { path: "invoices/:id", lazy: async () => ({ Component: (await import("@/pages/invoice-detail")).default }) },
      { path: "payments", lazy: async () => ({ Component: (await import("@/pages/payments")).default }) },
      { path: "routes", lazy: async () => ({ Component: (await import("@/pages/routes")).default }) },
      { path: "activity", lazy: async () => ({ Component: (await import("@/pages/activity")).default }) },
      { path: "campaigns", lazy: async () => ({ Component: (await import("@/pages/campaigns")).default }) },
      { path: "calls", lazy: async () => ({ Component: (await import("@/pages/calls")).default }) },
      { path: "voice", lazy: async () => ({ Component: (await import("@/pages/voice")).default }) },
      { path: "history", lazy: async () => ({ Component: (await import("@/pages/history")).default }) },
      { path: "prices", lazy: async () => ({ Component: (await import("@/pages/prices")).default }) },
      { path: "groups", lazy: async () => ({ Component: (await import("@/pages/groups")).default }) },
      { path: "context", lazy: async () => ({ Component: (await import("@/pages/context")).default }) },
      { path: "*", element: <NotFound /> },
    ],
  },
]);
