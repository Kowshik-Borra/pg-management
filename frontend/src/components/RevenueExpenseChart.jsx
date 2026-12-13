import { useEffect, useRef } from "react";
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  Legend,
  LinearScale,
  Tooltip,
} from "chart.js";

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

export default function RevenueExpenseChart({ monthly = [] }) {
  const canvasRef = useRef(null);
  const chartRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || monthly.length === 0) return undefined;

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let instance;
    try {
      const ctx = canvas.getContext?.("2d");
      if (!ctx) return undefined;

      instance = new Chart(ctx, {
        type: "bar",
        data: {
          labels: monthly.map((m) => m.month),
          datasets: [
            {
              label: "Billed (INR)",
              data: monthly.map((m) => Number(m.billed || 0)),
              backgroundColor: "#9CA3AF",
              borderRadius: 4,
            },
            {
              label: "Collected (INR)",
              data: monthly.map((m) => Number(m.collected || 0)),
              backgroundColor: "#EA580C",
              borderRadius: 4,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          animation: prefersReducedMotion ? false : { duration: 250 },
          plugins: {
            legend: {
              position: "bottom",
              labels: { color: "#111827" },
            },
          },
          scales: {
            x: {
              grid: { display: false },
              ticks: { color: "#4B5563" },
            },
            y: {
              beginAtZero: true,
              grid: { color: "#E5E7EB" },
              ticks: { color: "#4B5563" },
            },
          },
        },
      });
      chartRef.current = instance;
    } catch {
      // jsdom environments without full 2D canvas fall back silently while keeping tables intact
    }

    return () => {
      if (chartRef.current) {
        chartRef.current.destroy();
        chartRef.current = null;
      }
    };
  }, [monthly]);

  if (!monthly || monthly.length === 0) {
    return null;
  }

  return (
    <div className="card pgc-stat-card mb-4">
      <div className="card-header bg-white fw-semibold">Monthly Billed vs Collected Trend</div>
      <div className="card-body">
        <div style={{ height: "260px", position: "relative" }}>
          <canvas ref={canvasRef} aria-label="Monthly Revenue Chart" />
        </div>
      </div>
    </div>
  );
}
