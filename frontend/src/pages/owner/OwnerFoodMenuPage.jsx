import { useCallback, useEffect, useState } from "react";
import { apiClient, unwrapData } from "../../api/client";
import FormField from "../../components/FormField";
import LoadingSpinner from "../../components/LoadingSpinner";
import StatusBadge from "../../components/StatusBadge";
import { useToast } from "../../context/ToastContext";
import { extractApiError } from "../../utils/formatters";

const DAYS = [
  { day: 1, label: "Monday" },
  { day: 2, label: "Tuesday" },
  { day: 3, label: "Wednesday" },
  { day: 4, label: "Thursday" },
  { day: 5, label: "Friday" },
  { day: 6, label: "Saturday" },
  { day: 7, label: "Sunday" },
];

const MEALS = [
  { key: "BREAKFAST", label: "Breakfast" },
  { key: "LUNCH", label: "Lunch" },
  { key: "SNACKS", label: "Snacks" },
  { key: "DINNER", label: "Dinner" },
];

function createEmptyGrid() {
  const grid = {};
  for (const d of DAYS) {
    for (const m of MEALS) {
      grid[`${d.day}:${m.key}`] = { item_description: "", diet_type: "VEG" };
    }
  }
  return grid;
}

export default function OwnerFoodMenuPage() {
  const { showSuccess, showError } = useToast();
  const [properties, setProperties] = useState([]);
  const [propertyId, setPropertyId] = useState("");
  const [menuMeta, setMenuMeta] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [foodAvailability, setFoodAvailability] = useState("NOT_AVAILABLE");
  const [foodCharge, setFoodCharge] = useState("0.00");
  const [notes, setNotes] = useState("");
  const [grid, setGrid] = useState(createEmptyGrid);

  useEffect(() => {
    apiClient
      .get("/properties", { params: { page: 1, page_size: 100 } })
      .then((res) => {
        const list = unwrapData(res) || [];
        setProperties(list);
        if (list.length > 0) setPropertyId(list[0].id);
      })
      .catch((err) => showError(extractApiError(err, "Failed to load properties").message))
      .finally(() => setLoading(false));
  }, [showError]);

  const loadMenu = useCallback(async () => {
    if (!propertyId) return;
    setLoading(true);
    try {
      const res = await apiClient.get(`/properties/${propertyId}/food-menu`);
      const data = unwrapData(res);
      setMenuMeta(data);
      setFoodAvailability(data.food_availability || "NOT_AVAILABLE");
      setFoodCharge(String(data.food_monthly_charge ?? "0.00"));
      setNotes(data.notes || "");

      const nextGrid = createEmptyGrid();
      for (const item of data.items || []) {
        nextGrid[`${item.day_of_week}:${item.meal_type}`] = {
          item_description: item.item_description,
          diet_type: item.diet_type,
        };
      }
      setGrid(nextGrid);
    } catch (err) {
      showError(extractApiError(err, "Failed to load weekly food menu").message);
    } finally {
      setLoading(false);
    }
  }, [propertyId, showError]);

  useEffect(() => {
    loadMenu();
  }, [loadMenu]);

  function updateCell(day, meal, field, value) {
    const key = `${day}:${meal}`;
    setGrid((prev) => ({
      ...prev,
      [key]: { ...prev[key], [field]: value },
    }));
  }

  async function handleSave(e) {
    e.preventDefault();
    if (!propertyId) return;
    setSaving(true);
    try {
      const items = [];
      for (const d of DAYS) {
        for (const m of MEALS) {
          const cell = grid[`${d.day}:${m.key}`];
          if (cell && cell.item_description.trim()) {
            items.push({
              day_of_week: d.day,
              meal_type: m.key,
              item_description: cell.item_description.trim(),
              diet_type: cell.diet_type,
            });
          }
        }
      }
      const res = await apiClient.put(`/properties/${propertyId}/food-menu`, {
        notes: notes.trim() || null,
        food_availability: foodAvailability,
        food_monthly_charge: foodCharge || "0.00",
        items,
      });
      setMenuMeta(unwrapData(res));
      showSuccess("Weekly food menu saved");
    } catch (err) {
      showError(extractApiError(err, "Failed to save weekly food menu").message);
    } finally {
      setSaving(false);
    }
  }

  async function handlePublishToggle(nextState) {
    if (!propertyId) return;
    setSaving(true);
    try {
      const res = await apiClient.patch(`/properties/${propertyId}/food-menu/publish`, {
        is_published: nextState,
      });
      setMenuMeta(unwrapData(res));
      showSuccess(nextState ? "Weekly menu published" : "Weekly menu unpublished");
    } catch (err) {
      showError(extractApiError(err, "Failed to update menu publish status").message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
        <h1 className="h4 fw-bold mb-0">Weekly Food Menu</h1>
        <select
          aria-label="Select Property"
          className="form-select form-select-sm w-auto"
          value={propertyId}
          onChange={(e) => setPropertyId(e.target.value)}
        >
          {properties.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>

      {!propertyId ? (
        <div className="alert alert-info">Create a PG property first to configure weekly menus.</div>
      ) : loading ? (
        <LoadingSpinner />
      ) : (
        <form onSubmit={handleSave}>
          <div className="card pgc-stat-card mb-4">
            <div className="card-body d-flex flex-wrap justify-content-between align-items-center gap-3">
              <div>
                <div className="d-flex align-items-center gap-2 mb-1">
                  <strong>{menuMeta?.property_name}</strong>
                  <StatusBadge status={menuMeta?.is_published ? "ACTIVE" : "DRAFT"} />
                </div>
                <div className="small text-muted">
                  {menuMeta?.is_published
                    ? "Published weekly menu is visible on the public PG details page."
                    : "Save meal items below, then publish to display publicly."}
                </div>
              </div>
              <div className="d-flex gap-2">
                {menuMeta?.is_published ? (
                  <button
                    type="button"
                    className="btn btn-outline-danger btn-sm"
                    disabled={saving}
                    onClick={() => handlePublishToggle(false)}
                  >
                    Unpublish Menu
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    disabled={saving}
                    onClick={() => handlePublishToggle(true)}
                  >
                    Publish Menu
                  </button>
                )}
              </div>
            </div>
          </div>

          <div className="card pgc-stat-card mb-4">
            <div className="card-header bg-white fw-semibold">Meal Plan Settings</div>
            <div className="card-body row g-3">
              <div className="col-md-4">
                <FormField
                  name="food_availability"
                  label="Food Availability"
                  type="select"
                  className="mb-0"
                  value={foodAvailability}
                  options={[
                    { value: "NOT_AVAILABLE", label: "No Meal Service" },
                    { value: "INCLUDED", label: "Included in Monthly Rent" },
                    { value: "OPTIONAL", label: "Optional (Additional Charge)" },
                  ]}
                  onChange={(e) => setFoodAvailability(e.target.value)}
                />
              </div>
              <div className="col-md-4">
                <FormField
                  name="food_charge"
                  label="Additional Monthly Charge (INR)"
                  type="number"
                  min="0"
                  step="0.01"
                  className="mb-0"
                  disabled={foodAvailability !== "OPTIONAL"}
                  value={foodCharge}
                  onChange={(e) => setFoodCharge(e.target.value)}
                />
              </div>
              <div className="col-md-4">
                <FormField
                  name="menu_notes"
                  label="Timings / Notes"
                  placeholder="e.g. Breakfast 7:30-9:30 AM"
                  className="mb-0"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>
            </div>
          </div>

          <div className="card pgc-stat-card">
            <div className="card-header bg-white d-flex justify-content-between align-items-center">
              <span className="fw-semibold">Monday to Sunday Meal Schedule</span>
              <button type="submit" className="btn btn-primary btn-sm" disabled={saving}>
                {saving ? "Saving..." : "Save Weekly Menu"}
              </button>
            </div>
            <div className="table-responsive">
              <table className="table table-bordered table-sm align-middle mb-0">
                <thead className="table-light">
                  <tr>
                    <th scope="col" style={{ minWidth: "110px" }}>
                      Day
                    </th>
                    {MEALS.map((m) => (
                      <th key={m.key} scope="col" style={{ minWidth: "190px" }}>
                        {m.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {DAYS.map((d) => (
                    <tr key={d.day}>
                      <th scope="row" className="bg-light fw-semibold">
                        {d.label}
                      </th>
                      {MEALS.map((m) => {
                        const cell = grid[`${d.day}:${m.key}`] || {
                          item_description: "",
                          diet_type: "VEG",
                        };
                        return (
                          <td key={m.key} className="p-2">
                            <input
                              type="text"
                              aria-label={`${d.label} ${m.label} items`}
                              className="form-control form-control-sm mb-1"
                              placeholder="Dish / meal description"
                              value={cell.item_description}
                              onChange={(e) =>
                                updateCell(d.day, m.key, "item_description", e.target.value)
                              }
                            />
                            <select
                              aria-label={`${d.label} ${m.label} diet`}
                              className="form-select form-select-sm"
                              value={cell.diet_type}
                              onChange={(e) =>
                                updateCell(d.day, m.key, "diet_type", e.target.value)
                              }
                            >
                              <option value="VEG">Veg</option>
                              <option value="NON_VEG">Non-Veg</option>
                              <option value="VEG_AND_NON_VEG">Veg & Non-Veg</option>
                            </select>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}
