Offline map tiles go here as {z}/{x}/{y}.png  (e.g. 12/2989/1656.png).
The maps in CIIS read from /offline/tiles/{z}/{x}/{y}.png (see src/lib/map-tiles.ts).
Or run a local tile server and set VITE_MAP_TILE_URL in frontend/.env.
Without tiles the maps still show markers, routes and geofences on a plain background.
