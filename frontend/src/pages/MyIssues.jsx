
import { useEffect, useMemo, useState } from "react";
import axios from "axios";
import { useNavigate } from "react-router-dom";

const API_URL = "http://localhost:5000";

function MyIssues() {
  const [issues, setIssues] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeFilter, setActiveFilter] = useState("All");

  const navigate = useNavigate();

  useEffect(() => {
    const fetchMyIssues = async () => {
      try {
        const token = localStorage.getItem("token");

        if (!token) {
          throw new Error("Please log in again.");
        }

        const res = await axios.get(
          `${API_URL}/api/issues/student/me`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        setIssues(Array.isArray(res.data) ? res.data : []);
      } catch (err) {
        console.error("Failed to fetch issues:", err);

        setError(
          err.response?.data?.message ||
          err.message ||
          "Unable to load your reports."
        );
      } finally {
        setLoading(false);
      }
    };

    fetchMyIssues();
  }, []);

  const stats = useMemo(
    () => ({
      All: issues.length,
      Pending: issues.filter((i) => i.status === "Pending").length,
      "In Progress": issues.filter(
        (i) => i.status === "In Progress"
      ).length,
      Solved: issues.filter((i) => i.status === "Solved").length,
    }),
    [issues]
  );

  const filteredIssues = useMemo(() => {
    if (activeFilter === "All") return issues;

    return issues.filter(
      (issue) => issue.status === activeFilter
    );
  }, [issues, activeFilter]);

  const statStyles = {
    All: "border-indigo-500",
    Pending: "border-yellow-500",
    "In Progress": "border-blue-500",
    Solved: "border-green-500",
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-100 p-8">
        Loading your reports...
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen bg-gray-100 p-8">
        <p className="text-red-600">{error}</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-100 p-6 md:p-8">

      <div className="max-w-7xl mx-auto">

        <h1 className="text-3xl font-bold mb-2">
          My Issues
        </h1>

        <p className="text-gray-500 mb-8">
          Track the status of the issues you have reported.
        </p>

        {/* Statistics */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">

          {Object.entries(stats).map(([label, count]) => (
            <button
              key={label}
              onClick={() => setActiveFilter(label)}
              className={`bg-white p-5 rounded-xl shadow-sm border-l-4 text-left transition hover:shadow-md ${
                statStyles[label]
              } ${
                activeFilter === label
                  ? "ring-2 ring-indigo-400"
                  : ""
              }`}
            >
              <p className="text-gray-500 text-sm">
                {label === "All" ? "All Reports" : label}
              </p>

              <p className="text-3xl font-bold mt-2">
                {count}
              </p>
            </button>
          ))}

        </div>

        {/* Report list heading */}
        <div className="flex justify-between items-center mb-5">
          <h2 className="text-xl font-semibold">
            {activeFilter === "All"
              ? "All Reports"
              : `${activeFilter} Reports`}
          </h2>

          <span className="text-sm text-gray-500">
            {filteredIssues.length} reports
          </span>
        </div>

        {/* Reports */}
        {filteredIssues.length === 0 ? (
          <div className="bg-white rounded-xl shadow-sm p-10 text-center">
            <h3 className="text-lg font-semibold text-gray-700">
              {issues.length === 0
                ? "No issues reported yet."
                : "No reports in this category."}
            </h3>

            <p className="text-gray-500 mt-2">
              {issues.length === 0
                ? "Your submitted reports will appear here."
                : "Select another statistic to view your reports."}
            </p>

            {issues.length === 0 && (
              <button
                onClick={() => navigate("/report")}
                className="mt-5 bg-indigo-600 text-white px-5 py-2 rounded-lg hover:bg-indigo-700"
              >
                Report an Issue
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">

            {filteredIssues.map((issue) => (
              <button
                key={issue.id}
                onClick={() =>
                  navigate(`/my-issues/${issue.id}`)
                }
                className="bg-white rounded-xl shadow-sm p-5 text-left hover:shadow-md transition border border-gray-100"
              >

                <div className="flex gap-4">

                  {issue.image_url && (
                    <img
                      src={issue.image_url}
                      alt="Reported issue"
                      className="w-24 h-24 object-cover rounded-lg flex-shrink-0"
                    />
                  )}

                  <div className="flex-1 min-w-0">

                    <h3 className="text-lg font-bold mb-2 truncate">
                      {issue.title || "Campus Issue"}
                    </h3>

                    <p className="text-sm text-gray-500 mb-2">
                      Location: {issue.location}
                    </p>

                    <span
                      className={`inline-block px-3 py-1 rounded-full text-xs font-medium ${
                        issue.status === "Solved"
                          ? "bg-green-100 text-green-700"
                          : issue.status === "In Progress"
                          ? "bg-blue-100 text-blue-700"
                          : "bg-yellow-100 text-yellow-700"
                      }`}
                    >
                      {issue.status}
                    </span>

                  </div>
                </div>

                <p className="text-sm text-gray-500 mt-4">
                  Reported:{" "}
                  {new Date(issue.reported_at).toLocaleString()}
                </p>

                <p className="text-indigo-600 text-sm font-medium mt-3">
                  View Details →
                </p>

              </button>
            ))}

          </div>
        )}

      </div>
    </div>
  );
}

export default MyIssues;
