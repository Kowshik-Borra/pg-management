import { useState } from "react";
import PropertyMap from "./PropertyMap";

function hasCoordinates(lat, lng) {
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

function formatDuration(seconds) {
  const mins = Math.max(1, Math.round(Number(seconds || 0) / 60));
  if (mins < 60) return `${mins} min`;
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem > 0 ? `${hrs} hr ${rem} min` : `${hrs} hr`;
}

export default function PropertyDirections({
  name,
  latitude,
  longitude,
  fullAddress,
}) {
  const coordsAvailable = hasCoordinates(latitude, longitude);
  const destLat = coordsAvailable ? Number(latitude) : null;
  const destLng = coordsAvailable ? Number(longitude) : null;

  const [startQuery, setStartQuery] = useState("");
  const [travelMode, setTravelMode] = useState("driving");
  const [originCoords, setOriginCoords] = useState(null);
  const [routeInfo, setRouteInfo] = useState(null);
  const [loadingRoute, setLoadingRoute] = useState(false);
  const [geoError, setGeoError] = useState("");

  async function calculateRouteFromCoords(origLat, origLng, mode = travelMode) {
    if (!coordsAvailable) return;
    setLoadingRoute(true);
    setGeoError("");
    try {
      const profile = mode === "walking" ? "foot" : "driving";
      const osrmUrl = `https://router.project-osrm.org/route/v1/${profile}/${origLng},${origLat};${destLng},${destLat}?overview=full&geometries=geojson&steps=true`;
      const res = await fetch(osrmUrl);
      if (!res.ok) {
        throw new Error("Routing service unavailable");
      }
      const data = await res.json();
      const route = data?.routes?.[0];
      if (!route || !route.geometry?.coordinates?.length) {
        throw new Error("No drivable or walkable route found between these points");
      }
      const latLngPath = route.geometry.coordinates.map(([lng, lat]) => [lat, lng]);
      const steps = (route.legs?.[0]?.steps || [])
        .map((s) => s?.name || s?.maneuver?.type)
        .filter(Boolean)
        .slice(0, 8);

      setOriginCoords([origLat, origLng]);
      setRouteInfo({
        distanceKm: (Number(route.distance) / 1000).toFixed(1),
        durationText: formatDuration(route.duration),
        mode,
        steps,
        coordinates: latLngPath,
      });
    } catch (err) {
      setGeoError(
        err?.message ||
          "Could not calculate in-app route right now. You can use the external directions links below."
      );
      setOriginCoords([origLat, origLng]);
      setRouteInfo(null);
    } finally {
      setLoadingRoute(false);
    }
  }

  async function handleAddressSubmit(e) {
    e.preventDefault();
    const query = startQuery.trim();
    if (!query) {
      setGeoError("Enter a starting locality, landmark, or address, or use your current location.");
      return;
    }
    setLoadingRoute(true);
    setGeoError("");
    try {
      const nomUrl = `https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(
        query
      )}`;
      const res = await fetch(nomUrl, {
        headers: { Accept: "application/json" },
      });
      if (!res.ok) {
        throw new Error("Address lookup service unavailable");
      }
      const matches = await res.json();
      if (!Array.isArray(matches) || matches.length === 0) {
        setGeoError("Starting location could not be found. Try adding city name or landmark.");
        setLoadingRoute(false);
        return;
      }
      const origLat = Number(matches[0].lat);
      const origLng = Number(matches[0].lon);
      await calculateRouteFromCoords(origLat, origLng, travelMode);
    } catch (err) {
      setGeoError(err?.message || "Unable to look up starting location right now.");
      setLoadingRoute(false);
    }
  }

  function handleUseMyLocation() {
    setGeoError("");
    if (!navigator.geolocation) {
      setGeoError("Browser location access is not supported here. Enter a starting address instead.");
      return;
    }
    setLoadingRoute(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const origLat = pos.coords.latitude;
        const origLng = pos.coords.longitude;
        setStartQuery("My Current Location");
        calculateRouteFromCoords(origLat, origLng, travelMode);
      },
      () => {
        setLoadingRoute(false);
        setGeoError("Location permission denied or unavailable. Enter a starting address above.");
      },
      { timeout: 10000 }
    );
  }

  function handleModeChange(nextMode) {
    setTravelMode(nextMode);
    if (originCoords) {
      calculateRouteFromCoords(originCoords[0], originCoords[1], nextMode);
    }
  }

  const destQuery = coordsAvailable ? `${destLat},${destLng}` : fullAddress;
  const osmDirectionsHref = coordsAvailable
    ? originCoords
      ? `https://www.openstreetmap.org/directions?engine=${
          travelMode === "walking" ? "fossgis_osrm_foot" : "fossgis_osrm_car"
        }&route=${originCoords[0]}%2C${originCoords[1]}%3B${destLat}%2C${destLng}`
      : `https://www.openstreetmap.org/?mlat=${destLat}&mlon=${destLng}#map=16/${destLat}/${destLng}`
    : `https://www.openstreetmap.org/search?query=${encodeURIComponent(fullAddress)}`;

  const googleDirectionsHref = originCoords
    ? `https://www.google.com/maps/dir/?api=1&origin=${originCoords[0]},${originCoords[1]}&destination=${encodeURIComponent(
        destQuery
      )}&travelmode=${travelMode}`
    : `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(destQuery)}`;

  return (
    <div className="card pgc-card p-4">
      <div className="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
        <div>
          <h2 className="h5 fw-bold mb-1">Location Map & Directions</h2>
          {fullAddress ? <p className="text-secondary small mb-0">{fullAddress}</p> : null}
        </div>
        <div className="d-flex flex-wrap gap-2">
          <a
            href={osmDirectionsHref}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-outline-secondary btn-sm"
          >
            OpenStreetMap Directions
          </a>
          <a
            href={googleDirectionsHref}
            target="_blank"
            rel="noopener noreferrer"
            className="btn btn-outline-primary btn-sm"
          >
            Google Maps Directions
          </a>
        </div>
      </div>

      <PropertyMap
        latitude={latitude}
        longitude={longitude}
        label={name}
        address={fullAddress}
        originCoords={originCoords}
        routeCoordinates={routeInfo?.coordinates || null}
        height="300px"
      />

      {coordsAvailable ? (
        <div className="mt-3 pt-3 border-top">
          <form onSubmit={handleAddressSubmit} className="row g-2 align-items-end">
            <div className="col-md-5">
              <label htmlFor="dir-start-address" className="form-label small fw-semibold mb-1">
                Starting Location
              </label>
              <input
                id="dir-start-address"
                type="text"
                className="form-control form-control-sm"
                placeholder="Enter locality, station, or address"
                value={startQuery}
                onChange={(e) => setStartQuery(e.target.value)}
              />
            </div>
            <div className="col-6 col-md-2">
              <label htmlFor="dir-mode" className="form-label small fw-semibold mb-1">
                Travel Mode
              </label>
              <select
                id="dir-mode"
                className="form-select form-select-sm"
                value={travelMode}
                onChange={(e) => handleModeChange(e.target.value)}
              >
                <option value="driving">Driving</option>
                <option value="walking">Walking</option>
              </select>
            </div>
            <div className="col-6 col-md-2">
              <button
                type="submit"
                className="btn btn-primary btn-sm w-100"
                disabled={loadingRoute}
              >
                {loadingRoute ? "Routing..." : "Get Directions"}
              </button>
            </div>
            <div className="col-12 col-md-3">
              <button
                type="button"
                className="btn btn-outline-secondary btn-sm w-100"
                disabled={loadingRoute}
                onClick={handleUseMyLocation}
              >
                Use My Current Location
              </button>
            </div>
          </form>

          {geoError ? (
            <div className="alert alert-warning py-2 small mt-3 mb-0" role="alert">
              {geoError}
            </div>
          ) : null}

          {routeInfo ? (
            <div className="border rounded p-3 mt-3 pgc-surface" role="region" aria-label="Route summary">
              <div className="d-flex flex-wrap justify-content-between align-items-center gap-2">
                <div>
                  <span className="pgc-stat-label d-block">Estimated Route</span>
                  <strong>
                    {routeInfo.distanceKm} km ({routeInfo.durationText} by{" "}
                    {routeInfo.mode === "walking" ? "foot" : "car"})
                  </strong>
                </div>
                <button
                  type="button"
                  className="btn btn-link btn-sm p-0 text-decoration-none"
                  onClick={() => {
                    setOriginCoords(null);
                    setRouteInfo(null);
                    setGeoError("");
                  }}
                >
                  Clear Route
                </button>
              </div>
              {routeInfo.steps.length > 0 ? (
                <div className="small text-secondary mt-2">
                  Route via: {routeInfo.steps.join(" -> ")}
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : (
        <p className="text-muted small mt-3 mb-0">
          Map pin and in-app routing require owner-supplied coordinates. Use the address-based
          external directions buttons above to navigate using the street address.
        </p>
      )}
    </div>
  );
}
