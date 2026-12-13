import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData } from "../../api/client";
import FormField from "../../components/FormField";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError, formatINR } from "../../utils/formatters";

export default function OwnerStructurePage() {
  const { showSuccess, showError } = useToast();
  const [properties, setProperties] = useState([]);
  const [propertyId, setPropertyId] = useState("");
  const [buildings, setBuildings] = useState([]);
  const [floorsByBuilding, setFloorsByBuilding] = useState({});
  const [rooms, setRooms] = useState([]);
  const [bedsByRoom, setBedsByRoom] = useState({});
  const [loading, setLoading] = useState(true);

  const [buildingForm, setBuildingForm] = useState({ name: "", code: "" });
  const [floorForm, setFloorForm] = useState({ buildingId: "", floor_number: "1", name: "" });
  const [roomForm, setRoomForm] = useState({
    floorId: "",
    room_number: "",
    room_type: "DOUBLE",
    capacity: "2",
    monthly_rent: "8000",
    security_deposit: "10000",
  });
  const [bedForm, setBedForm] = useState({ roomId: "", bed_number: "", monthly_rent: "8000" });

  const [availFilter, setAvailFilter] = useState({
    start_date: new Date().toISOString().slice(0, 10),
    end_date: "",
    room_type: "",
    max_rent: "",
  });
  const [availableBeds, setAvailableBeds] = useState(null);

  useEffect(() => {
    apiClient
      .get("/properties", { params: { page: 1, page_size: 100 } })
      .then((res) => {
        const list = unwrapData(res) || [];
        setProperties(list);
        if (list.length > 0) setPropertyId(list[0].id);
      })
      .catch((err) => showError(extractApiError(err).message))
      .finally(() => setLoading(false));
  }, [showError]);

  const loadTree = useCallback(async () => {
    if (!propertyId) return;
    setLoading(true);
    try {
      const [bRes, rRes] = await Promise.all([
        apiClient.get(`/properties/${propertyId}/buildings`),
        apiClient.get(`/properties/${propertyId}/rooms`),
      ]);
      const bList = unwrapData(bRes) || [];
      const rList = unwrapData(rRes) || [];
      setBuildings(bList);
      setRooms(rList);

      const floorEntries = await Promise.all(
        bList.map(async (b) => {
          const fRes = await apiClient.get(`/buildings/${b.id}/floors`);
          return [b.id, unwrapData(fRes) || []];
        })
      );
      setFloorsByBuilding(Object.fromEntries(floorEntries));

      const bedEntries = await Promise.all(
        rList.map(async (r) => {
          const bdRes = await apiClient.get(`/rooms/${r.id}/beds`);
          return [r.id, unwrapData(bdRes) || []];
        })
      );
      setBedsByRoom(Object.fromEntries(bedEntries));
    } catch (err) {
      showError(extractApiError(err, "Failed to load property structure").message);
    } finally {
      setLoading(false);
    }
  }, [propertyId, showError]);

  useEffect(() => {
    loadTree();
  }, [loadTree]);

  const allFloors = Object.values(floorsByBuilding).flat();

  async function handleAddBuilding(e) {
    e.preventDefault();
    try {
      await apiClient.post(`/properties/${propertyId}/buildings`, {
        name: buildingForm.name.trim(),
        code: buildingForm.code.trim() || null,
      });
      showSuccess("Building created");
      setBuildingForm({ name: "", code: "" });
      await loadTree();
    } catch (err) {
      showError(extractApiError(err).message);
    }
  }

  async function handleAddFloor(e) {
    e.preventDefault();
    if (!floorForm.buildingId) return;
    try {
      await apiClient.post(`/buildings/${floorForm.buildingId}/floors`, {
        floor_number: Number(floorForm.floor_number),
        name: floorForm.name.trim(),
      });
      showSuccess("Floor added");
      setFloorForm((f) => ({ ...f, name: "" }));
      await loadTree();
    } catch (err) {
      showError(extractApiError(err).message);
    }
  }

  async function handleAddRoom(e) {
    e.preventDefault();
    if (!roomForm.floorId) return;
    try {
      await apiClient.post(`/floors/${roomForm.floorId}/rooms`, {
        room_number: roomForm.room_number.trim(),
        room_type: roomForm.room_type,
        capacity: Number(roomForm.capacity),
        monthly_rent: roomForm.monthly_rent,
        security_deposit: roomForm.security_deposit || "0.00",
      });
      showSuccess("Room added");
      setRoomForm((r) => ({ ...r, room_number: "" }));
      await loadTree();
    } catch (err) {
      showError(extractApiError(err).message);
    }
  }

  async function handleAddBed(e) {
    e.preventDefault();
    if (!bedForm.roomId) return;
    try {
      await apiClient.post(`/rooms/${bedForm.roomId}/beds`, {
        bed_number: bedForm.bed_number.trim(),
        monthly_rent: bedForm.monthly_rent,
      });
      showSuccess("Bed added");
      setBedForm((b) => ({ ...b, bed_number: "" }));
      await loadTree();
    } catch (err) {
      showError(extractApiError(err).message);
    }
  }

  async function handleToggleMaintenance(bed) {
    const nextStatus = bed.status === "MAINTENANCE" ? "AVAILABLE" : "MAINTENANCE";
    try {
      await apiClient.patch(`/beds/${bed.id}`, { status: nextStatus });
      showSuccess(`Bed ${bed.bed_number} marked ${nextStatus}`);
      await loadTree();
    } catch (err) {
      showError(extractApiError(err).message);
    }
  }

  async function handleCheckAvailability(e) {
    e.preventDefault();
    if (!propertyId) return;
    try {
      const res = await apiClient.get(`/properties/${propertyId}/availability`, {
        params: {
          start_date: availFilter.start_date,
          end_date: availFilter.end_date || undefined,
          room_type: availFilter.room_type || undefined,
          max_rent: availFilter.max_rent || undefined,
        },
      });
      setAvailableBeds(unwrapData(res) || []);
    } catch (err) {
      showError(extractApiError(err).message);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Buildings, Floors, Rooms & Beds</h1>
        <select
          aria-label="Select Property"
          className="form-select form-select-sm w-auto"
          value={propertyId}
          onChange={(e) => setPropertyId(e.target.value)}
        >
          {properties.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.status})
            </option>
          ))}
        </select>
      </div>

      {!propertyId ? (
        <div className="alert alert-info">Create a property first to manage its hierarchy.</div>
      ) : (
        <>
          {/* Quick Creation Forms */}
          <div className="row g-3 mb-4">
            <div className="col-md-6 col-xl-3">
              <div className="card pgc-stat-card h-100">
                <div className="card-header bg-white fw-semibold small">Add Building</div>
                <div className="card-body">
                  <form onSubmit={handleAddBuilding}>
                    <FormField
                      name="b_name"
                      label="Building Name"
                      required
                      value={buildingForm.name}
                      onChange={(e) => setBuildingForm((f) => ({ ...f, name: e.target.value }))}
                    />
                    <FormField
                      name="b_code"
                      label="Code"
                      value={buildingForm.code}
                      onChange={(e) => setBuildingForm((f) => ({ ...f, code: e.target.value }))}
                    />
                    <button type="submit" className="btn btn-primary btn-sm w-100">
                      Add Building
                    </button>
                  </form>
                </div>
              </div>
            </div>

            <div className="col-md-6 col-xl-3">
              <div className="card pgc-stat-card h-100">
                <div className="card-header bg-white fw-semibold small">Add Floor</div>
                <div className="card-body">
                  <form onSubmit={handleAddFloor}>
                    <FormField
                      name="f_building"
                      label="Building"
                      type="select"
                      required
                      value={floorForm.buildingId}
                      options={[
                        { value: "", label: "Select building..." },
                        ...buildings.map((b) => ({ value: b.id, label: b.name })),
                      ]}
                      onChange={(e) => setFloorForm((f) => ({ ...f, buildingId: e.target.value }))}
                    />
                    <FormField
                      name="f_num"
                      label="Floor Number"
                      type="number"
                      required
                      value={floorForm.floor_number}
                      onChange={(e) =>
                        setFloorForm((f) => ({ ...f, floor_number: e.target.value }))
                      }
                    />
                    <FormField
                      name="f_name"
                      label="Floor Name"
                      required
                      value={floorForm.name}
                      onChange={(e) => setFloorForm((f) => ({ ...f, name: e.target.value }))}
                    />
                    <button type="submit" className="btn btn-primary btn-sm w-100">
                      Add Floor
                    </button>
                  </form>
                </div>
              </div>
            </div>

            <div className="col-md-6 col-xl-3">
              <div className="card pgc-stat-card h-100">
                <div className="card-header bg-white fw-semibold small">Add Room</div>
                <div className="card-body">
                  <form onSubmit={handleAddRoom}>
                    <FormField
                      name="r_floor"
                      label="Floor"
                      type="select"
                      required
                      value={roomForm.floorId}
                      options={[
                        { value: "", label: "Select floor..." },
                        ...allFloors.map((fl) => ({
                          value: fl.id,
                          label: `${fl.name} (#${fl.floor_number})`,
                        })),
                      ]}
                      onChange={(e) => setRoomForm((f) => ({ ...f, floorId: e.target.value }))}
                    />
                    <FormField
                      name="r_num"
                      label="Room Number"
                      required
                      value={roomForm.room_number}
                      onChange={(e) => setRoomForm((f) => ({ ...f, room_number: e.target.value }))}
                    />
                    <div className="row g-2">
                      <div className="col-6">
                        <FormField
                          name="r_type"
                          label="Type"
                          type="select"
                          value={roomForm.room_type}
                          options={[
                            { value: "SINGLE", label: "Single" },
                            { value: "DOUBLE", label: "Double" },
                            { value: "TRIPLE", label: "Triple" },
                            { value: "SHARED", label: "Shared" },
                          ]}
                          onChange={(e) => setRoomForm((f) => ({ ...f, room_type: e.target.value }))}
                        />
                      </div>
                      <div className="col-6">
                        <FormField
                          name="r_cap"
                          label="Capacity"
                          type="number"
                          min="1"
                          required
                          value={roomForm.capacity}
                          onChange={(e) => setRoomForm((f) => ({ ...f, capacity: e.target.value }))}
                        />
                      </div>
                    </div>
                    <FormField
                      name="r_rent"
                      label="Monthly Rent"
                      type="number"
                      min="0"
                      required
                      value={roomForm.monthly_rent}
                      onChange={(e) => setRoomForm((f) => ({ ...f, monthly_rent: e.target.value }))}
                    />
                    <button type="submit" className="btn btn-primary btn-sm w-100">
                      Add Room
                    </button>
                  </form>
                </div>
              </div>
            </div>

            <div className="col-md-6 col-xl-3">
              <div className="card pgc-stat-card h-100">
                <div className="card-header bg-white fw-semibold small">Add Bed</div>
                <div className="card-body">
                  <form onSubmit={handleAddBed}>
                    <FormField
                      name="bd_room"
                      label="Room"
                      type="select"
                      required
                      value={bedForm.roomId}
                      options={[
                        { value: "", label: "Select room..." },
                        ...rooms.map((rm) => ({
                          value: rm.id,
                          label: `Room ${rm.room_number} (${rm.room_type})`,
                        })),
                      ]}
                      onChange={(e) => setBedForm((f) => ({ ...f, roomId: e.target.value }))}
                    />
                    <FormField
                      name="bd_num"
                      label="Bed Number"
                      required
                      value={bedForm.bed_number}
                      onChange={(e) => setBedForm((f) => ({ ...f, bed_number: e.target.value }))}
                    />
                    <FormField
                      name="bd_rent"
                      label="Bed Monthly Rent"
                      type="number"
                      min="0"
                      required
                      value={bedForm.monthly_rent}
                      onChange={(e) => setBedForm((f) => ({ ...f, monthly_rent: e.target.value }))}
                    />
                    <button type="submit" className="btn btn-primary btn-sm w-100">
                      Add Bed
                    </button>
                  </form>
                </div>
              </div>
            </div>
          </div>

          {/* Hierarchy Tree */}
          {loading ? (
            <LoadingSpinner />
          ) : (
            <div className="card pgc-stat-card mb-4">
              <div className="card-header bg-white fw-semibold">Property Hierarchy Tree</div>
              <div className="card-body">
                {buildings.length === 0 ? (
                  <p className="text-muted small mb-0">No buildings added yet.</p>
                ) : (
                  buildings.map((b) => {
                    const bFloors = floorsByBuilding[b.id] || [];
                    return (
                      <div key={b.id} className="mb-3">
                        <div className="fw-bold text-dark">
                          Building: {b.name} {b.code ? `(${b.code})` : ""}
                        </div>
                        <div className="pgc-tree-indent mt-2">
                          {bFloors.length === 0 ? (
                            <p className="text-muted small mb-1">No floors yet.</p>
                          ) : (
                            bFloors.map((fl) => {
                              const flRooms = rooms.filter((r) => r.floor_id === fl.id);
                              return (
                                <div key={fl.id} className="mb-2">
                                  <div className="fw-semibold small text-secondary">
                                    Floor {fl.floor_number}: {fl.name}
                                  </div>
                                  <div className="pgc-tree-indent mt-1">
                                    {flRooms.length === 0 ? (
                                      <p className="text-muted small mb-1">No rooms yet.</p>
                                    ) : (
                                      flRooms.map((rm) => {
                                        const rmBeds = bedsByRoom[rm.id] || [];
                                        return (
                                          <div
                                            key={rm.id}
                                            className="border rounded p-2 mb-2 bg-light"
                                          >
                                            <div className="d-flex flex-wrap justify-content-between align-items-center mb-1">
                                              <span className="fw-semibold small">
                                                Room {rm.room_number} ({rm.room_type}, cap {rm.capacity})
                                              </span>
                                              <span className="small text-muted">
                                                Base Rent: {formatINR(rm.monthly_rent)}
                                              </span>
                                            </div>
                                            <div className="d-flex flex-wrap gap-2">
                                              {rmBeds.map((bed) => (
                                                <div
                                                  key={bed.id}
                                                  className="border rounded bg-white px-2 py-1 d-flex align-items-center gap-2 small"
                                                >
                                                  <strong>Bed {bed.bed_number}</strong>
                                                  <span>{formatINR(bed.monthly_rent)}</span>
                                                  <StatusBadge status={bed.status} />
                                                  {bed.status === "AVAILABLE" ||
                                                  bed.status === "MAINTENANCE" ? (
                                                    <button
                                                      type="button"
                                                      className="btn btn-outline-secondary btn-sm py-0 px-1"
                                                      onClick={() => handleToggleMaintenance(bed)}
                                                    >
                                                      {bed.status === "MAINTENANCE"
                                                        ? "Mark Available"
                                                        : "Maintenance"}
                                                    </button>
                                                  ) : null}
                                                </div>
                                              ))}
                                            </div>
                                          </div>
                                        );
                                      })
                                    )}
                                  </div>
                                </div>
                              );
                            })
                          )}
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          )}

          {/* Date-aware availability */}
          <div className="card pgc-stat-card">
            <div className="card-header bg-white fw-semibold">Check Bed Availability</div>
            <div className="card-body">
              <form onSubmit={handleCheckAvailability} className="row g-2 align-items-end mb-3">
                <div className="col-md-3">
                  <FormField
                    name="avail_start"
                    label="Start Date"
                    type="date"
                    required
                    className="mb-0"
                    value={availFilter.start_date}
                    onChange={(e) =>
                      setAvailFilter((f) => ({ ...f, start_date: e.target.value }))
                    }
                  />
                </div>
                <div className="col-md-3">
                  <FormField
                    name="avail_end"
                    label="End Date (optional)"
                    type="date"
                    className="mb-0"
                    value={availFilter.end_date}
                    onChange={(e) => setAvailFilter((f) => ({ ...f, end_date: e.target.value }))}
                  />
                </div>
                <div className="col-md-2">
                  <FormField
                    name="avail_type"
                    label="Room Type"
                    type="select"
                    className="mb-0"
                    value={availFilter.room_type}
                    options={[
                      { value: "", label: "Any" },
                      { value: "SINGLE", label: "Single" },
                      { value: "DOUBLE", label: "Double" },
                      { value: "TRIPLE", label: "Triple" },
                      { value: "SHARED", label: "Shared" },
                    ]}
                    onChange={(e) => setAvailFilter((f) => ({ ...f, room_type: e.target.value }))}
                  />
                </div>
                <div className="col-md-2">
                  <FormField
                    name="avail_max"
                    label="Max Rent"
                    type="number"
                    className="mb-0"
                    value={availFilter.max_rent}
                    onChange={(e) => setAvailFilter((f) => ({ ...f, max_rent: e.target.value }))}
                  />
                </div>
                <div className="col-md-2">
                  <button type="submit" className="btn btn-outline-primary btn-sm w-100">
                    Search Beds
                  </button>
                </div>
              </form>

              {availableBeds ? (
                availableBeds.length === 0 ? (
                  <p className="text-muted small mb-0">No beds match that range/filter.</p>
                ) : (
                  <div className="d-flex flex-wrap gap-2">
                    {availableBeds.map((ab) => (
                      <div key={ab.bed_id} className="border rounded px-2 py-1 small bg-light">
                        Room {ab.room_number} / Bed {ab.bed_number} ({ab.room_type}) -{" "}
                        <strong>{formatINR(ab.monthly_rent)}</strong>
                      </div>
                    ))}
                  </div>
                )
              ) : null}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
