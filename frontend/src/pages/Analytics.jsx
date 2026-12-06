
import React from "react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Cell,
} from "recharts";

const Analytics = ({ stats }) => {
  const data = [
    {
      name: "Pending",
      value: Number(stats?.pending ?? 0),
      color: "#EAB308",
    },
    {
      name: "In Progress",
      value: Number(stats?.progress ?? stats?.in_progress ?? 0),
      color: "#3B82F6",
    },
    {
      name: "Solved",
      value: Number(stats?.solved ?? stats?.resolved ?? 0),
      color: "#22C55E",
    },
  ];

  const maxValue = Math.max(...data.map((item) => item.value), 1);

  return (
    <div className="analytics-container">
      <h2>Issue Analytics</h2>

      <p style={{ color: "#64748b", fontSize: "13px" }}>
        Report distribution by status
      </p>

      <ResponsiveContainer width="100%" height={280}>
        <BarChart
          data={data}
          layout="vertical"
          margin={{ top: 10, right: 35, left: 15, bottom: 10 }}
          barCategoryGap="35%"
        >
          <CartesianGrid
            strokeDasharray="3 3"
            horizontal={false}
            stroke="#e5e7eb"
          />

          <XAxis
            type="number"
            allowDecimals={false}
            domain={[0, maxValue + 1]}
            tick={{ fill: "#64748b", fontSize: 12 }}
          />

          <YAxis
            type="category"
            dataKey="name"
            width={100}
            tick={{ fill: "#475569", fontSize: 13 }}
          />

          <Tooltip
            formatter={(value) => [value, "Reports"]}
            cursor={{ fill: "#f1f5f9" }}
          />

          <Bar dataKey="value" radius={[0, 6, 6, 0]} barSize={28}>
            {data.map((entry) => (
              <Cell key={entry.name} fill={entry.color} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
};

export default Analytics;
