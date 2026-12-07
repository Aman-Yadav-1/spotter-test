/**
 * MapLibre with its web worker wired up for Vite.
 *
 * MapLibre derives the worker's URL from its own module URL at runtime, which
 * bundlers can't follow, so the worker file would be missing from the build.
 * Importing it with `?url` makes Vite emit it and tells MapLibre where it lives.
 */
import * as maplibregl from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

maplibregl.setWorkerUrl(workerUrl)

export default maplibregl
