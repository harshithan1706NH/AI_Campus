
import { useCallback, useEffect, useState } from "react";
import axios from "axios";
import Analytics from "./Analytics";

const API_URL = "http://localhost:5000";

const STATUSES = ["Pending", "In Progress", "Solved"];
const PRIORITIES = ["Critical", "High", "Medium", "Low"];

function AdminDashboard() {
  const [issues, setIssues] = useState([]);

  const [stats, setStats] = useState({
    total_reports: 0,
    pending: 0,
    in_progress: 0,
    solved: 0,
    unread: 0,
  });

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [sort, setSort] = useState("newest");

  const [selectedIssue, setSelectedIssue] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");

  const [draftStatus, setDraftStatus] = useState("");
  const [draftPriority, setDraftPriority] = useState("");

  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState("");
  const [saveError, setSaveError] = useState(false);

  const token = localStorage.getItem("token");

  const getHeaders = () => ({
    Authorization: `Bearer ${token}`,
  });

  // ------------------------------------------
  // FETCH DASHBOARD STATISTICS
  // ------------------------------------------

  const fetchStats = useCallback(async () => {
    const response = await axios.get(
      `${API_URL}/api/issues/admin/stats`,
      {
        headers: getHeaders(),
      }
    );

    setStats(response.data);
  }, [token]);

  // ------------------------------------------
  // FETCH REPORTS
  // ------------------------------------------

  const fetchIssues = useCallback(async () => {
    const response = await axios.get(
      `${API_URL}/api/issues/admin`,
      {
        headers: getHeaders(),
        params: {
          search: search.trim(),
          status: statusFilter,
          priority: priorityFilter,
          sort,
        },
      }
    );

    setIssues(
      Array.isArray(response.data) ? response.data : []
    );
  }, [token, search, statusFilter, priorityFilter, sort]);

  // ------------------------------------------
  // REFRESH DASHBOARD
  // ------------------------------------------

  const refreshDashboard = useCallback(async () => {
    try {
      setError("");

      await Promise.all([
        fetchStats(),
        fetchIssues(),
      ]);
    } catch (err) {
      console.error("Dashboard fetch error:", err);

      setError(
        err.response?.data?.message ||
          "Unable to load the admin dashboard."
      );
    } finally {
      setLoading(false);
    }
  }, [fetchStats, fetchIssues]);

  useEffect(() => {
    refreshDashboard();
  }, [refreshDashboard]);

  // Refresh every 30 seconds.
  useEffect(() => {
    const interval = setInterval(() => {
      refreshDashboard();
    }, 30000);

    return () => clearInterval(interval);
  }, [refreshDashboard]);

  // ------------------------------------------
  // OPEN REPORT DETAILS
  // ------------------------------------------

  const openIssueDetails = async (issueId) => {
    try {
      setSelectedIssue(null);
      setDetailLoading(true);
      setDetailError("");
      setSaveMessage("");

      const response = await axios.get(
        `${API_URL}/api/issues/${issueId}`,
        {
          headers: getHeaders(),
        }
      );

      const issue = response.data;

      setSelectedIssue(issue);
      setDraftStatus(issue.status);
      setDraftPriority(issue.priority || "");

      // The backend marks this report as viewed.
      await Promise.all([
        fetchStats(),
        fetchIssues(),
      ]);
    } catch (err) {
      console.error("Issue details error:", err);

      setDetailError(
        err.response?.data?.message ||
          "Unable to load issue details."
      );
    } finally {
      setDetailLoading(false);
    }
  };

  const closeDetails = () => {
    setSelectedIssue(null);
    setDetailError("");
    setSaveMessage("");
    setSaveError(false);
  };

  // ------------------------------------------
  // SAVE STATUS AND PRIORITY ATOMICALLY
  // ------------------------------------------

  const saveChanges = async () => {
    if (!selectedIssue) return;

    const statusChanged =
      draftStatus !== selectedIssue.status;

    const priorityChanged =
      draftPriority !== (selectedIssue.priority || "");

    if (!statusChanged && !priorityChanged) {
      setSaveMessage("There are no changes to save.");
      setSaveError(false);
      return;
    }

    // Priority must be assigned before saving an unclassified report.
    if (!draftPriority || !PRIORITIES.includes(draftPriority)) {
      setSaveMessage("Please select a priority before saving.");
      setSaveError(true);
      return;
    }

    if (
      statusChanged &&
      !window.confirm(
        `Change status from "${selectedIssue.status}" to "${draftStatus}"?`
      )
    ) {
      return;
    }

    try {
      setSaving(true);
      setSaveMessage("");
      setSaveError(false);

      const response = await axios.put(
        `${API_URL}/api/issues/${selectedIssue.id}/admin-update`,
        {
          status: draftStatus,
          priority: draftPriority,
        },
        {
          headers: getHeaders(),
        }
      );

      const updatedIssue = response.data.issue;

      setSelectedIssue((previousIssue) => ({
        ...previousIssue,
        ...updatedIssue,
      }));

      setDraftStatus(updatedIssue.status);
      setDraftPriority(updatedIssue.priority);

      setSaveMessage("Changes saved successfully.");
      setSaveError(false);

      await refreshDashboard();
    } catch (err) {
      console.error("Save changes error:", err);

      setSaveMessage(
        err.response?.data?.message ||
          "Unable to save changes."
      );

      setSaveError(true);

      await refreshDashboard();
    } finally {
      setSaving(false);
    }
  };

  // ------------------------------------------
  // STYLE HELPERS
  // ------------------------------------------

  const getStatusStyle = (status) => {
    switch (status) {
      case "Solved":
        return "bg-green-100 text-green-700";

      case "In Progress":
        return "bg-blue-100 text-blue-700";

      default:
        return "bg-yellow-100 text-yellow-700";
    }
  };

  const getPriorityStyle = (priority) => {
    switch (priority) {
      case "Critical":
        return "bg-red-100 text-red-700";

      case "High":
        return "bg-orange-100 text-orange-700";

      case "Medium":
        return "bg-yellow-100 text-yellow-700";

      case "Low":
        return "bg-green-100 text-green-700";

      default:
        return "bg-gray-100 text-gray-600";
    }
  };

  // ------------------------------------------
  // STATISTICS
  // ------------------------------------------

  const statCards = [
    {
      label: "Total Reports",
      value: stats.total_reports,
      style: "border-indigo-500",
    },
    {
      label: "Pending",
      value: stats.pending,
      style: "border-yellow-500",
    },
    {
      label: "In Progress",
      value: stats.in_progress,
      style: "border-blue-500",
    },
    {
      label: "Solved",
      value: stats.solved,
      style: "border-green-500",
    },
    {
      label: "New / Unread",
      value: stats.unread,
      style: "border-red-500",
    },
  ];

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-100 p-8">
        Loading admin dashboard...
      </div>
    );
  }

  // ------------------------------------------
  // MAIN DASHBOARD
  // ------------------------------------------

  return (
    <div className="min-h-screen bg-gray-100 p-6 md:p-8">
      <div className="max-w-7xl mx-auto">

        <h1 className="text-3xl font-bold mb-2">
          Admin Dashboard
        </h1>

        <p className="text-gray-500 mb-8">
          Monitor and manage campus issue reports.
        </p>

        {error && (
          <div className="bg-red-100 text-red-700 p-3 rounded-lg mb-6">
            {error}
          </div>
        )}

        {/* DETAIL ERROR */}

        {detailError && (
          <div className="bg-red-100 text-red-700 p-3 rounded-lg mb-6">
            {detailError}
            <button
              onClick={() => setDetailError("")}
              className="ml-3 underline"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* STATISTICS */}

        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4 mb-8">
          {statCards.map((card) => (
            <div
              key={card.label}
              className={`bg-white rounded-xl shadow-sm p-5 border-l-4 ${card.style}`}
            >
              <p className="text-sm text-gray-500">
                {card.label}
              </p>

              <p className="text-3xl font-bold mt-2">
                {card.value ?? 0}
              </p>
            </div>
          ))}
        </div>

        {/* ANALYTICS */}

        <div className="mb-8">
          <Analytics
            stats={{
              pending: stats.pending,
              progress: stats.in_progress,
              resolved: stats.solved,
            }}
          />
        </div>

        {/* FILTERS */}

        <div className="bg-white rounded-xl shadow-sm p-5 mb-6">

          <h2 className="text-xl font-semibold mb-4">
            Manage Reports
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">

            <input
              type="text"
              placeholder="Search title or location..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="border border-gray-300 rounded-lg p-3 w-full"
            />

            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="border border-gray-300 rounded-lg p-3 w-full"
            >
              <option value="">All Statuses</option>

              {STATUSES.map((status) => (
                <option key={status} value={status}>
                  {status}
                </option>
              ))}
            </select>

            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
              className="border border-gray-300 rounded-lg p-3 w-full"
            >
              <option value="">All Priorities</option>

              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {priority}
                </option>
              ))}
            </select>

            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="border border-gray-300 rounded-lg p-3 w-full"
            >
              <option value="newest">Newest First</option>
              <option value="priority">
                Highest Priority First
              </option>
            </select>

          </div>
        </div>

        {/* REPORT LIST */}

        <div className="bg-white rounded-xl shadow-sm overflow-hidden">

          <div className="p-5 border-b flex justify-between items-center">
            <h2 className="text-xl font-semibold">
              Issue Reports
            </h2>

            <span className="text-sm text-gray-500">
              {issues.length} reports
            </span>
          </div>

          {issues.length === 0 ? (
            <div className="p-10 text-center text-gray-500">
              No reports found for the selected filters.
            </div>
          ) : (
            <div className="divide-y">

              {issues.map((issue) => (
                <button
                  key={issue.id}
                  onClick={() => openIssueDetails(issue.id)}
                  className="w-full text-left p-5 hover:bg-gray-50 transition"
                >

                  <div className="flex flex-col md:flex-row gap-4">

                    {issue.image_url && (
                      <img
                        src={issue.image_url}
                        alt="Reported issue"
                        className="w-full md:w-28 h-28 object-cover rounded-lg"
                      />
                    )}

                    <div className="flex-1 min-w-0">

                      <div className="flex flex-wrap items-center gap-2 mb-2">

                        <h3 className="font-bold text-lg">
                          {issue.title || "Campus Issue"}
                        </h3>

                        {!issue.is_viewed_by_admin && (
                          <span
                            className="w-2.5 h-2.5 bg-green-500 rounded-full"
                            title="Unread report"
                          />
                        )}

                      </div>

                      <p className="text-sm text-gray-600 mb-2">
                        {issue.description}
                      </p>

                      <p className="text-sm text-gray-500 mb-3">
                        Location: {issue.location}
                      </p>

                      <div className="flex flex-wrap gap-2">

                        <span
                          className={`px-3 py-1 rounded-full text-xs ${getStatusStyle(issue.status)}`}
                        >
                          {issue.status}
                        </span>

                        <span
                          className={`px-3 py-1 rounded-full text-xs ${getPriorityStyle(issue.priority)}`}
                        >
                          {issue.priority
                            ? `${issue.priority} Priority`
                            : "AI Classification Pending"}
                        </span>

                        {issue.category && (
                          <span className="px-3 py-1 rounded-full text-xs bg-indigo-100 text-indigo-700">
                            {issue.category}
                          </span>
                        )}

                      </div>

                      <p className="text-xs text-gray-400 mt-3">
                        Reported:{" "}
                        {new Date(issue.reported_at).toLocaleString()}
                      </p>

                    </div>

                    <div className="text-indigo-600 font-medium self-center whitespace-nowrap">
                      View Details →
                    </div>

                  </div>

                </button>
              ))}

            </div>
          )}

        </div>
      </div>

      {/* DETAIL LOADING */}

      {detailLoading && (
        <div className="fixed inset-0 z-40 bg-black/40 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl p-6">
            Loading report details...
          </div>
        </div>
      )}

      {/* ISSUE DETAIL MODAL */}

      {selectedIssue && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">

          <div className="bg-white rounded-xl shadow-xl w-full max-w-3xl max-h-[90vh] overflow-y-auto">

            {/* MODAL HEADER */}

            <div className="p-6 border-b flex justify-between items-center">

              <div>
                <h2 className="text-2xl font-bold">
                  Report Details
                </h2>

                <p className="text-sm text-gray-500 mt-1">
                  {selectedIssue.id}
                </p>
              </div>

              <button
                onClick={closeDetails}
                className="text-gray-500 hover:text-black text-2xl"
                aria-label="Close report details"
              >
                ×
              </button>

            </div>

            <div className="p-6 space-y-6">

              {/* STUDENT INFORMATION */}

              <section>
                <h3 className="font-semibold text-lg mb-3">
                  Student Information
                </h3>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">

                  <p>
                    <span className="text-gray-500">Name: </span>
                    {selectedIssue.student_name || "N/A"}
                  </p>

                  <p>
                    <span className="text-gray-500">Roll Number: </span>
                    {selectedIssue.roll_number || "N/A"}
                  </p>

                  <p>
                    <span className="text-gray-500">Email: </span>
                    {selectedIssue.student_email || "N/A"}
                  </p>

                  <p>
                    <span className="text-gray-500">Department: </span>
                    {selectedIssue.department || "N/A"}
                  </p>

                </div>
              </section>

              <hr />

              {/* ISSUE INFORMATION */}

              <section>
                <h3 className="font-semibold text-lg mb-3">
                  Issue Information
                </h3>

                <h4 className="font-bold text-xl mb-2">
                  {selectedIssue.title || "Campus Issue"}
                </h4>

                {selectedIssue.image_url && (
                  <img
                    src={selectedIssue.image_url}
                    alt="Reported campus issue"
                    className="w-full max-h-80 object-contain bg-gray-50 rounded-lg mb-4"
                  />
                )}

                <p className="text-gray-700 whitespace-pre-wrap mb-4">
                  {selectedIssue.description}
                </p>

                <p className="text-sm text-gray-600 mb-2">
                  <strong>Location:</strong>{" "}
                  {selectedIssue.location}
                </p>

                <p className="text-sm text-gray-600">
                  <strong>Reported:</strong>{" "}
                  {new Date(
                    selectedIssue.reported_at
                  ).toLocaleString()}
                </p>

                {selectedIssue.status === "Solved" &&
                  selectedIssue.resolved_at && (
                    <p className="text-sm text-green-700 mt-2">
                      <strong>Resolved:</strong>{" "}
                      {new Date(
                        selectedIssue.resolved_at
                      ).toLocaleString()}
                    </p>
                  )}
              </section>

              <hr />

              {/* AI CLASSIFICATION */}

              <section>
                <h3 className="font-semibold text-lg mb-3">
                  AI Classification
                </h3>

                <div className="flex flex-wrap gap-3">

                  <span className="bg-indigo-100 text-indigo-700 px-3 py-2 rounded-lg text-sm">
                    Category:{" "}
                    {selectedIssue.category || "Pending"}
                  </span>

                  <span className="bg-orange-100 text-orange-700 px-3 py-2 rounded-lg text-sm">
                    Severity:{" "}
                    {selectedIssue.severity || "Pending"}
                  </span>

                  <span
                    className={`px-3 py-2 rounded-lg text-sm ${getPriorityStyle(selectedIssue.priority)}`}
                  >
                    Priority:{" "}
                    {selectedIssue.priority || "Not assigned"}
                  </span>

                </div>

                {(!selectedIssue.category || !selectedIssue.severity) && (
                  <p className="text-xs text-gray-500 mt-2">
                    AI classification has not completed for this report.
                    You can assign its priority manually below.
                  </p>
                )}
              </section>

              <hr />

              {/* STATUS AND PRIORITY MANAGEMENT */}

              <section>
                <h3 className="font-semibold text-lg mb-4">
                  Manage Report
                </h3>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">

                  {/* STATUS */}

                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Status
                    </label>

                    <select
                      value={draftStatus}
                      onChange={(e) =>
                        setDraftStatus(e.target.value)
                      }
                      disabled={
                        selectedIssue.status === "Solved" ||
                        saving
                      }
                      className="w-full border border-gray-300 rounded-lg p-3 disabled:bg-gray-100"
                    >
                      {STATUSES.map((status) => {
                        const allowed =
                          status === selectedIssue.status ||
                          (
                            selectedIssue.status === "Pending" &&
                            ["In Progress", "Solved"].includes(status)
                          ) ||
                          (
                            selectedIssue.status === "In Progress" &&
                            status === "Solved"
                          );

                        if (!allowed) return null;

                        return (
                          <option key={status} value={status}>
                            {status}
                          </option>
                        );
                      })}
                    </select>

                    {selectedIssue.status === "Solved" && (
                      <p className="text-xs text-gray-500 mt-1">
                        Solved reports cannot be reopened.
                      </p>
                    )}
                  </div>

                  {/* PRIORITY */}

                  <div>
                    <label className="block text-sm font-medium mb-2">
                      Priority
                    </label>

                    <select
                      value={draftPriority || ""}
                      onChange={(e) =>
                        setDraftPriority(e.target.value)
                      }
                      disabled={saving}
                      className="w-full border border-gray-300 rounded-lg p-3 disabled:bg-gray-100"
                    >
                      <option value="" disabled>
                        Select Priority
                      </option>

                      {PRIORITIES.map((priority) => (
                        <option key={priority} value={priority}>
                          {priority}
                        </option>
                      ))}
                    </select>
                  </div>

                </div>

                {/* SAVE FEEDBACK */}

                {saveMessage && (
                  <p
                    className={`text-sm mt-4 ${
                      saveError
                        ? "text-red-600"
                        : "text-indigo-600"
                    }`}
                  >
                    {saveMessage}
                  </p>
                )}

                {/* SAVE BUTTON */}

                <button
                  onClick={saveChanges}
                  disabled={saving}
                  className="mt-5 w-full bg-indigo-600 text-white p-3 rounded-lg font-semibold hover:bg-indigo-700 disabled:opacity-50"
                >
                  {saving ? "Saving Changes..." : "Save Changes"}
                </button>

              </section>

            </div>
          </div>
        </div>
      )}

    </div>
  );
}

export default AdminDashboard;
