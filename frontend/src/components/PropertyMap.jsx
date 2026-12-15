import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

const DEFAULT_CENTER = [12.9716, 77.5946];

function createPinIcon(fillColor = "#EA580C", borderColor = "#C2410C") {
  return L.divIcon({
    className: "pgc-map-pin-icon",
    html: `<svg width="28" height="36" viewBox="0 0 28 36" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
      <path d="M14 1C6.82 1 1 6.82 1 14C1 23.75 14 35 14 35C14 35 27 23.75 27 14C27 6.82 21.18 1 14 1Z" fill="${fillColor}" stroke="${borderColor}" stroke-width="2"/>
      <circle cx="14" cy="14" r="5" fill="#FFFFFF"/>
    </svg>`,
    iconSize: [28, 36],
    iconAnchor: [14, 35],
    popupAnchor: [0, -32],
  });
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function isValidCoordPair(lat, lng) {
  return (
    lat !== null &&
    lat !== undefined &&
    String(lat).trim() !== "" &&
    lng !== null &&
    lng !== undefined &&
    String(lng).trim() !== "" &&
    !Number.isNaN(Number(lat)) &&
    !Number.isNaN(Number(lng))
  );
}

export default function PropertyMap({
  latitude,
  longitude,
  interactive = false,
  onSelectCoordinates = null,
  label = "Property Location",
  address = "",
  markers = null,
  originCoords = null,
  routeCoordinates = null,
  height = "260px",
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);

  const hasSingleCoords = isValidCoordPair(latitude, longitude);
  const validMarkers = Array.isArray(markers)
    ? markers.filter((m) => isValidCoordPair(m.latitude, m.longitude))
    : [];
  const hasMarkers = Array.isArray(markers) && validMarkers.length > 0;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return undefined;
    if (!hasSingleCoords && !interactive && !hasMarkers) return undefined;

    const initialCenter = hasMarkers
      ? [Number(validMarkers[0].latitude), Number(validMarkers[0].longitude)]
      : hasSingleCoords
      ? [Number(latitude), Number(longitude)]
      : DEFAULT_CENTER;

    let mapInstance;
    try {
      mapInstance = L.map(el, {
        center: initialCenter,
        zoom: hasSingleCoords ? 15 : 11,
        scrollWheelZoom: false,
      });

      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "Map data OpenStreetMap contributors",
        maxZoom: 19,
      }).addTo(mapInstance);

      const boundsPoints = [];
      const destIcon = createPinIcon("#EA580C", "#C2410C");

      if (hasMarkers) {
        for (const item of validMarkers) {
          const lat = Number(item.latitude);
          const lng = Number(item.longitude);
          boundsPoints.push([lat, lng]);
          const popupParts = [`<strong>${escapeHtml(item.name)}</strong>`];
          const loc = [item.locality, item.city].filter(Boolean).join(", ");
          if (loc) popupParts.push(`<div>${escapeHtml(loc)}</div>`);
          if (item.available_beds !== undefined) {
            popupParts.push(
              `<div>${escapeHtml(item.available_beds)} / ${escapeHtml(item.total_beds)} beds available</div>`
            );
          }
          if (item.slug) {
            popupParts.push(
              `<div style="margin-top:4px;"><a href="/pgs/${encodeURIComponent(
                item.slug
              )}" style="color:#C2410C;font-weight:600;text-decoration:none;">View Property Details</a></div>`
            );
          }
          L.marker([lat, lng], { icon: destIcon })
            .addTo(mapInstance)
            .bindPopup(popupParts.join(""));
        }
      } else {
        const lat = hasSingleCoords ? Number(latitude) : DEFAULT_CENTER[0];
        const lng = hasSingleCoords ? Number(longitude) : DEFAULT_CENTER[1];
        boundsPoints.push([lat, lng]);

        const destMarker = L.marker([lat, lng], { icon: destIcon }).addTo(mapInstance);
        if (label || address) {
          const popupHtml = [
            label ? `<strong>${escapeHtml(label)}</strong>` : "",
            address ? `<div style="font-size:12px;color:#475569;">${escapeHtml(address)}</div>` : "",
          ]
            .filter(Boolean)
            .join("");
          destMarker.bindPopup(popupHtml);
        }

        if (interactive && onSelectCoordinates) {
          mapInstance.on("click", (e) => {
            const nextLat = e.latlng.lat.toFixed(6);
            const nextLng = e.latlng.lng.toFixed(6);
            destMarker.setLatLng([e.latlng.lat, e.latlng.lng]);
            onSelectCoordinates(nextLat, nextLng);
          });
        }
      }

      if (
        Array.isArray(originCoords) &&
        originCoords.length === 2 &&
        isValidCoordPair(originCoords[0], originCoords[1])
      ) {
        const origLat = Number(originCoords[0]);
        const origLng = Number(originCoords[1]);
        boundsPoints.push([origLat, origLng]);
        const origIcon = createPinIcon("#0F172A", "#020617");
        L.marker([origLat, origLng], { icon: origIcon })
          .addTo(mapInstance)
          .bindPopup("<strong>Starting Location</strong>");
      }

      if (Array.isArray(routeCoordinates) && routeCoordinates.length > 1) {
        const polyline = L.polyline(routeCoordinates, {
          color: "#EA580C",
          weight: 5,
          opacity: 0.9,
        }).addTo(mapInstance);
        mapInstance.fitBounds(polyline.getBounds(), { padding: [36, 36] });
      } else if (boundsPoints.length > 1) {
        mapInstance.fitBounds(boundsPoints, { padding: [36, 36], maxZoom: 15 });
      }

      mapRef.current = mapInstance;
    } catch {
      // Fallback safely in non-DOM/jsdom test runners
    }

    return () => {
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
      }
    };
  }, [
    hasSingleCoords,
    hasMarkers,
    interactive,
    latitude,
    longitude,
    label,
    address,
    markers,
    originCoords,
    routeCoordinates,
    onSelectCoordinates,
  ]);

  if (!hasSingleCoords && !interactive && !hasMarkers) {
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
