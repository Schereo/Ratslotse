"use client";

import { useEffect, useRef } from "react";
import type { Map as LeafletMap, TileLayer } from "leaflet";
import { loadLeaflet } from "@/lib/leaflet";
import "leaflet/dist/leaflet.css";
import { EntityGeo } from "@/lib/types";
import { basemapUrl } from "@/lib/basemap";

// Minimalist CARTO basemaps that match the clean look of the site — light "Positron"
// and dark "Dark Matter", swapped live with the site theme. (Replaces the busy default
// OpenStreetMap raster tiles.)
const TILES = {
  light: basemapUrl("light"),
  dark: basemapUrl("dark"),
};

/** A numbered place; the same number stands beside the map at its text. */
export type MapPin = { nr: number; name: string; lat: number; lon: number };

const pinHtml = (nr: number) =>
  `<div style="display:flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:9999px;background:hsl(var(--primary));color:hsl(var(--primary-foreground));font-size:13px;font-weight:700;box-shadow:0 1px 4px rgba(0,0,0,.35);border:2px solid hsl(var(--card))">${nr}</div>`;

// Plain Leaflet (no react-leaflet) — client-only (needs `window`), loaded via
// next/dynamic with ssr:false. No marker-icon images (CircleMarker), so nothing to
// fetch beyond the tiles (allowed in the CSP img-src).
/** `maxZoom`: how close the map goes to an outline; 15 keeps a street in its
 *  surroundings, a single structure drawn by hand needs more. With `pins` the
 *  map shows these places instead of the one of `geo`. */
export function EntityMap({ geo, pins, name, maxZoom = 15, className }: {
  geo?: EntityGeo; pins?: MapPin[]; name: string; maxZoom?: number;
  /** Height and frame, where the map is part of a larger card. */
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const mapRef = useRef<LeafletMap | null>(null);

  useEffect(() => {
    let cancelled = false;
    let observer: MutationObserver | null = null;
    void (async () => {
      const L = await loadLeaflet();
      if (cancelled || !ref.current || mapRef.current) return;
      // Places in a long strip fit much better between two whole zoom levels.
      const map = L.map(ref.current, { scrollWheelZoom: false, zoomSnap: pins?.length ? 0.25 : 1 });
      mapRef.current = map;

      const isDark = () => document.documentElement.classList.contains("dark");
      const tiles: TileLayer = L.tileLayer(isDark() ? TILES.dark : TILES.light, {
        maxZoom: 19,
        detectRetina: true,
        subdomains: "abcd",
        attribution: "&copy; OpenStreetMap, &copy; CARTO",
      }).addTo(map);
      // Swap light/dark tiles when the site theme toggles.
      observer = new MutationObserver(() => tiles.setUrl(isDark() ? TILES.dark : TILES.light));
      observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });

      const primary = getComputedStyle(document.documentElement).getPropertyValue("--primary").trim();
      const color = primary ? `hsl(${primary})` : "#0764a6";
      const dot = { radius: 7, color, weight: 2, fillColor: color, fillOpacity: 0.5 };

      if (pins?.length) {
        for (const p of pins) {
          // Out of the tab order: the rows beside the map say the same.
          L.marker([p.lat, p.lon], {
            keyboard: false,
            icon: L.divIcon({ className: "", html: pinHtml(p.nr), iconSize: [26, 26], iconAnchor: [13, 13] }),
          }).addTo(map).bindTooltip(p.name, { direction: "top", offset: [0, -12] });
        }
        map.fitBounds(L.latLngBounds(pins.map((p) => [p.lat, p.lon] as [number, number])), { padding: [28, 28], maxZoom });
      } else if (geo?.geojson) {
        const layer = L.geoJSON(geo.geojson as never, {
          style: { color, weight: 4, opacity: 0.9, fillColor: color, fillOpacity: 0.12 },
          pointToLayer: (_f, latlng) => L.circleMarker(latlng, dot),
        }).addTo(map);
        try {
          // The cap keeps a short street/area from zooming in too far (more context).
          map.fitBounds(layer.getBounds(), { padding: [30, 30], maxZoom });
        } catch {
          map.setView([geo.lat, geo.lon], 14);
        }
      } else if (geo) {
        L.circleMarker([geo.lat, geo.lon], dot).addTo(map).bindTooltip(name);
        map.setView([geo.lat, geo.lon], 14);
      }
    })();
    return () => {
      cancelled = true;
      observer?.disconnect();
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
    };
  }, [geo, pins, name, maxZoom]);

  return (
    <div
      ref={ref}
      className={className ?? "h-64 w-full overflow-hidden rounded-lg border border-border"}
      aria-label={`Karte: ${name}`}
    />
  );
}
