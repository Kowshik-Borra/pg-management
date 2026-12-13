import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const DEFAULT_CENTER = [12.9716, 77.5946];

export default function PropertyMap({
  latitude,
  longitude,
  interactive = false,
  onSelectCoordinates = null,
  label = "Property Location",
  height = "260px",
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const markerRef = useRef(null);

  const hasCoords =
    latitude !== null &&
    latitude !== undefined &&
    String(latitude).trim() !== "" &&
    longitude !== null &&
    longitude !== undefined &&
    String(longitude).trim() !== "" &&
    !Number.isNaN(Number(latitude)) &&
    !Number.isNaN(Number(longitude));

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return undefined;
    if (!hasCoords && !interactive) return undefined;

    const lat = hasCoords ? Number(latitude) : DEFAULT_CENTER[0];
    const lng = hasCoords ? Number(longitude) : DEFAULT_CENTER[1];

    let mapInstance;
    try {
      mapInstance = L.map(el, {
        center: [lat, lng],
        zoom: hasCoords ? 14 : 11,
        scrollWheelZoom: false,
      });

      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "Map data OpenStreetMap contributors",
        maxZoom: 19,
      }).addTo(mapInstance);

      const marker = L.circleMarker([lat, lng], {
        radius: 9,
        color: "#C2410C",
        weight: 2,
        fillColor: "#EA580C",
        fillOpacity: 0.85,
      }).addTo(mapInstance);

      if (label) {
        marker.bindPopup(label);
      }

      if (interactive && onSelectCoordinates) {
        mapInstance.on("click", (e) => {
          const nextLat = e.latlng.lat.toFixed(6);
          const nextLng = e.latlng.lng.toFixed(6);
          marker.setLatLng([e.latlng.lat, e.latlng.lng]);
          onSelectCoordinates(nextLat, nextLng);
        });
      }

      mapRef.current = mapInstance;
      markerRef.current = marker;
    } catch {
      // Fallback safely in non-DOM/jsdom test runners
    }

    return () => {
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
        markerRef.current = null;
      }
    };
  }, [hasCoords, interactive, latitude, longitude, label, onSelectCoordinates]);

  if (!hasCoords && !interactive) {
    return (
      <div className="border rounded p-3 bg-light text-muted small">
        Exact map coordinates were not provided by the owner for this listing.
      </div>
    );
  }

  return (
    <div>
      <div
        ref={containerRef}
        aria-label={label}
        className="border rounded w-100"
        style={{ height, zIndex: 1 }}
      />
      {interactive ? (
        <div className="form-text">
          Click on the map to set latitude and longitude automatically, or enter coordinates above.
        </div>
      ) : null}
    </div>
  );
}
