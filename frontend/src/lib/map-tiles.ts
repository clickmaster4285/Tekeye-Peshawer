/**
 * Map background tiles, served locally so maps work without internet.
 *
 * Default: tiles in frontend/public/offline/tiles/{z}/{x}/{y}.png (served by Vite / nginx).
 * To use a local tile server instead, set VITE_MAP_TILE_URL in frontend/.env, e.g.
 *   VITE_MAP_TILE_URL=http://192.168.88.48:8080/styles/basic/{z}/{x}/{y}.png
 * Missing tiles show as plain background (markers, routes and geofences still draw).
 */
const envUrl = (import.meta.env.VITE_MAP_TILE_URL as string | undefined)?.trim()

export const MAP_TILE_URL = envUrl || "/offline/tiles/{z}/{x}/{y}.png"

/** 1x1 transparent GIF: shown instead of a broken-image icon where a tile is missing. */
const BLANK_TILE =
  "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"

export function mapTileOptions(maxZoom = 18): Record<string, unknown> {
  return {
    maxZoom,
    errorTileUrl: BLANK_TILE,
    attribution: "&copy; OpenStreetMap contributors",
  }
}
