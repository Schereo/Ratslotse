/** Leaflet, loaded when a map is on the page — with German names on the zoom
 *  buttons, which are both tooltip and screen reader text („Zoom in"). */
export async function loadLeaflet() {
  const L = (await import("leaflet")).default;
  Object.assign(L.Control.Zoom.prototype.options, { zoomInTitle: "Vergrößern", zoomOutTitle: "Verkleinern" });
  return L;
}
