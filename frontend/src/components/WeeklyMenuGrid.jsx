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

const DIET_STYLE = {
  VEG: { label: "Veg", cls: "text-bg-success" },
  NON_VEG: { label: "Non-Veg", cls: "text-bg-danger" },
  VEG_AND_NON_VEG: { label: "Veg & Non-Veg", cls: "text-bg-warning text-dark" },
};

export default function WeeklyMenuGrid({ items = [] }) {
  const slotMap = {};
  for (const item of items) {
    slotMap[`${item.day_of_week}:${item.meal_type}`] = item;
  }

  if (items.length === 0) {
    return (
      <div className="border rounded p-3 bg-light text-muted small">
        No weekly meal schedule published for this property yet.
      </div>
    );
  }

  return (
    <div className="table-responsive">
      <table className="table table-bordered table-sm align-middle mb-0">
        <thead className="table-light">
          <tr>
            <th scope="col" style={{ minWidth: "110px" }}>
              Day
            </th>
            {MEALS.map((m) => (
              <th key={m.key} scope="col" style={{ minWidth: "160px" }}>
                {m.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {DAYS.map((d) => (
            <tr key={d.day}>
              <th scope="row" className="fw-semibold bg-light">
                {d.label}
              </th>
              {MEALS.map((m) => {
                const entry = slotMap[`${d.day}:${m.key}`];
                if (!entry) {
                  return (
                    <td key={m.key} className="text-muted small">
                      -
                    </td>
                  );
                }
                const diet = DIET_STYLE[entry.diet_type] || { label: entry.diet_type, cls: "text-bg-secondary" };
                return (
                  <td key={m.key}>
                    <div className="small text-dark mb-1">{entry.item_description}</div>
                    <span className={`pgc-badge ${diet.cls}`}>{diet.label}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
