import { defineConfig, loadEnv } from "vite"
import react from "@vitejs/plugin-react"
import basicSsl from "@vitejs/plugin-basic-ssl"
import { VitePWA } from "vite-plugin-pwa"
import * as path from "path"
import * as fs from "fs"

const projectRoot = path.resolve(__dirname)

// Ensure dist/icon.svg exists so vite:css-analysis doesn't throw ENOENT when resolving /icon.svg
function ensureDistIconPlugin() {
  return {
    name: "ensure-dist-icon",
    configResolved() {
      const distIcon = path.join(projectRoot, "dist", "icon.svg")
      const publicIcon = path.join(projectRoot, "public", "icon.svg")
      if (!fs.existsSync(distIcon) && fs.existsSync(publicIcon)) {
        const distDir = path.dirname(distIcon)
        if (!fs.existsSync(distDir)) fs.mkdirSync(distDir, { recursive: true })
        fs.copyFileSync(publicIcon, distIcon)
      }
    },
  }
}

// Android only offers to install a download sent with the APK media type. Vite's static
// server writes an empty Content-Type for unknown extensions in writeHead, so set it there.
function apkMimePlugin() {
  const setApkType = (
    req: { url?: string },
    res: { setHeader: (k: string, v: string) => void; writeHead: (...args: any[]) => any },
    next: () => void,
  ) => {
    if (req.url?.split("?")[0].endsWith(".apk")) {
      const writeHead = res.writeHead.bind(res)
      res.writeHead = (status: number, ...rest: any[]) => {
        const headers = rest.find((r) => r && typeof r === "object")
        if (headers) headers["Content-Type"] = "application/vnd.android.package-archive"
        res.setHeader("Content-Type", "application/vnd.android.package-archive")
        return writeHead(status, ...rest)
      }
    }
    next()
  }
  return {
    name: "apk-mime",
    configureServer(server: { middlewares: { use: (fn: typeof setApkType) => void } }) {
      server.middlewares.use(setApkType)
    },
    configurePreviewServer(server: { middlewares: { use: (fn: typeof setApkType) => void } }) {
      server.middlewares.use(setApkType)
    },
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, projectRoot, "")
  const apiBase = env.VITE_API_BASE_URL?.trim()
  // Same-origin /api + /media + /ml via proxy.
  const proxyTarget = apiBase || "http://127.0.0.1:8000"
  const mlProxyTarget = env.VITE_ML_SERVICE_URL?.trim() || "http://127.0.0.1:8100"
  const useDevProxy =
    !apiBase ||
    apiBase.startsWith("http://127.0.0.1") ||
    apiBase.startsWith("http://localhost")

  return {
    root: projectRoot,
    publicDir: path.join(projectRoot, "public"),
    plugins: [
      ensureDistIconPlugin(),
      apkMimePlugin(),
      basicSsl(),
      react(),
      VitePWA({
        // Prompt / silent wait — never force a full-page reload on every client.
        registerType: "prompt",
        includeAssets: [
          "custom-logo.PNG",
          "icon.svg",
          "models/blazeface/model.json",
          "models/blazeface/group1-shard1of1.bin",
        ],
        manifest: {
          name: "Pakistan Customs — Secure Access Portal",
          short_name: "Customs Portal",
          description:
            "Pakistan Customs integrated management system — VMS, WMS, AI Analytics, and more.",
          theme_color: "#2563eb",
          background_color: "#fafafa",
          display: "standalone",
          orientation: "any",
          scope: "/",
          start_url: "/",
          lang: "en",
          dir: "ltr",
          icons: [
            {
              src: "custom-logo.PNG",
              sizes: "512x512",
              type: "image/png",
              purpose: "any",
            },
            {
              src: "custom-logo.PNG",
              sizes: "192x192",
              type: "image/png",
              purpose: "any",
            },
          ],
        },
        workbox: {
          globPatterns: ["**/*.{js,css,html,ico,png,svg,woff2,jpg,jpeg,bin,json}"],
          navigateFallback: "/index.html",
          // Never let the SW claim API/media/ML — MJPEG multipart streams break if intercepted.
          // /downloads: the APK must come from the server, not the SPA's index.html.
          navigateFallbackDenylist: [/^\/api/, /^\/media/, /^\/ml/, /^\/_/, /^\/downloads/],
          cleanupOutdatedCaches: true,
          skipWaiting: true,
          clientsClaim: true,
          runtimeCaching: [
            {
              urlPattern: ({ url }) =>
                url.pathname.startsWith("/ml/") ||
                url.pathname.startsWith("/api/") ||
                url.pathname.startsWith("/media/"),
              handler: "NetworkOnly",
            },
          ],
        },
      }),
    ],
    optimizeDeps: {
      include: [
        "qrcode",
        "react",
        "react-dom",
        "react-router-dom",
        "@tanstack/react-query",
        "formik",
        "yup",
      ],
    },
    build: {
      commonjsOptions: {
        include: [/qrcode/, /node_modules/],
        transformMixedEsModules: true,
      },
    },
    resolve: {
      alias: {
        "@": path.join(projectRoot, "src"),
      },
    },
    server: {
      port: 3000,
      warmup: {
        clientFiles: [
          "./src/main.tsx",
          "./src/routes.tsx",
          "./src/components/dashboard-layout.tsx",
          "./src/components/dashboard/sidebar.tsx",
          "./src/pages/dashboard/Dashboard.tsx",
          "./src/pages/registration/WalkInRegistration.tsx",
          "./src/pages/registration/PreRegistration.tsx",
          "./src/pages/vms/VisitorManagementOverview.tsx",
        ],
      },
      ...(useDevProxy
        ? {
            proxy: {
              "/api": {
                target: proxyTarget,
                changeOrigin: true,
                secure: false,
                // All Cities HD view MJPEG is long-lived multipart
                timeout: 0,
                proxyTimeout: 0,
                configure: (proxy) => {
                  proxy.on("proxyReq", (proxyReq) => {
                    proxyReq.setHeader("Accept-Encoding", "identity")
                  })
                  proxy.on("proxyRes", (proxyRes) => {
                    const ct = String(proxyRes.headers["content-type"] || "")
                    if (ct.includes("multipart") || ct.includes("mjpeg")) {
                      proxyRes.headers["cache-control"] = "no-cache, no-store, must-revalidate"
                      proxyRes.headers["pragma"] = "no-cache"
                      proxyRes.headers["x-accel-buffering"] = "no"
                    }
                  })
                },
              },
              "/media": { target: proxyTarget, changeOrigin: true, secure: false },
              "/socket.io": {
                // Long-polling only (Django runserver cannot upgrade WebSocket).
                target: proxyTarget,
                changeOrigin: true,
                secure: false,
              },
              // Browser MJPEG feeds use /ml/... (same-origin). Strip prefix → ML api_server.
              // Long-lived multipart streams need no proxy timeout / no buffering.
              "/ml": {
                target: mlProxyTarget,
                changeOrigin: true,
                secure: false,
                timeout: 0,
                proxyTimeout: 0,
                rewrite: (p: string) => p.replace(/^\/ml/, ""),
                configure: (proxy) => {
                  proxy.on("proxyReq", (proxyReq) => {
                    proxyReq.setHeader("Accept-Encoding", "identity")
                  })
                  proxy.on("proxyRes", (proxyRes) => {
                    proxyRes.headers["cache-control"] = "no-cache, no-store, must-revalidate"
                    proxyRes.headers["pragma"] = "no-cache"
                    proxyRes.headers["x-accel-buffering"] = "no"
                  })
                },
              },
            },
          }
        : {}),
    },
    preview: {
      port: 3000,
      host: true,
    },
  }
})
