
import { useEffect, useState } from "react";
import axios from "axios";
import { useNavigate, useParams } from "react-router-dom";

const API_URL = "http://localhost:5000";

function IssueDetails() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [issue, setIssue] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const fetchIssue = async () => {
      try {
        const token = localStorage.getItem("token");

        if (!token) {
          throw new Error("Please log in again.");
        }

        const response = await axios.get(
          `${API_URL}/api/issues/${id}`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        setIssue(response.data);
      } catch (err) {
        console.error("Failed to fetch issue:", err);

        setError(
          err.response?.data?.message ||
          err.message ||
          "Unable to load issue details."
        );
      } finally {
        setLoading(false);
      }
    };

    fetchIssue();
  }, [id]);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-100 p-8">
        Loading issue details...
      </div>
    );
  }

  if (error || !issue) {
    return (
      <div className="min-h-screen bg-gray-100 p-8">
        <p className="text-red-600 mb-4">
          {error || "Issue not found."}
        </p>

        <button
          onClick={() => navigate("/my-issues")}
          className="text-indigo-600 font-medium"
        >
          ← Back to My Issues
        </button>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-100 p-6 md:p-8">

      <div className="max-w-3xl mx-auto">

        <button
          onClick={() => navigate("/my-issues")}
          className="text-indigo-600 font-medium mb-6"
        >
          ← Back to My Issues
        </button>

        <div className="bg-white rounded-xl shadow-sm p-6 md:p-8">

          <div className="flex justify-between items-start gap-4 mb-6">

            <div>
              <h1 className="text-2xl font-bold">
                {issue.title || "Campus Issue"}
              </h1>

              <p className="text-sm text-gray-500 mt-2">
                Report ID: {issue.id}
              </p>
            </div>

            <span
              className={`px-3 py-1 rounded-full text-sm font-medium whitespace-nowrap ${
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

          {issue.image_url && (
            <img
              src={issue.image_url}
              alt="Reported campus issue"
              className="w-full max-h-96 object-contain bg-gray-50 rounded-lg mb-6"
            />
          )}

          <div className="space-y-5">

            <div>
              <h2 className="font-semibold text-gray-700 mb-1">
                Description
              </h2>

              <p className="text-gray-600 whitespace-pre-wrap">
                {issue.description}
              </p>
            </div>

            <div>
              <h2 className="font-semibold text-gray-700 mb-1">
                Location
              </h2>

              <p className="text-gray-600">
                {issue.location}
              </p>
            </div>

            <div>
              <h2 className="font-semibold text-gray-700 mb-2">
                Classification
              </h2>

              <div className="flex flex-wrap gap-2">

                {issue.category && (
                  <span className="bg-indigo-100 text-indigo-700 px-3 py-1 rounded-full text-sm">
                    {issue.category}
                  </span>
                )}

                {issue.severity && (
                  <span className="bg-orange-100 text-orange-700 px-3 py-1 rounded-full text-sm">
                    Severity: {issue.severity}
                  </span>
                )}

              </div>
            </div>

            <div>
              <h2 className="font-semibold text-gray-700 mb-1">
                Reported On
              </h2>

              <p className="text-gray-600">
                {new Date(issue.reported_at).toLocaleString()}
              </p>
            </div>

            {issue.status === "Solved" && issue.resolved_at && (
              <div>
                <h2 className="font-semibold text-green-700 mb-1">
                  Resolved On
                </h2>

                <p className="text-green-700">
                  {new Date(issue.resolved_at).toLocaleString()}
                </p>
              </div>
            )}

          </div>

        </div>
      </div>
    </div>
  );
}

export default IssueDetails;
