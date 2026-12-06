
import { useEffect, useState } from "react";
import axios from "axios";
import { useNavigate } from "react-router-dom";

const API_URL = "http://localhost:5000";

function Profile() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const navigate = useNavigate();

  useEffect(() => {
    const fetchProfile = async () => {
      try {
        const token = localStorage.getItem("token");

        if (!token) {
          navigate("/login", { replace: true });
          return;
        }

        const response = await axios.get(
          `${API_URL}/api/auth/me`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        setUser(response.data.user);
      } catch (err) {
        console.error("Profile fetch error:", err);

        if (err.response?.status === 401) {
          localStorage.removeItem("token");
          localStorage.removeItem("role");
          localStorage.removeItem("userId");

          navigate("/login", { replace: true });
          return;
        }

        setError(
          err.response?.data?.message ||
          "Unable to load profile."
        );
      } finally {
        setLoading(false);
      }
    };

    fetchProfile();
  }, [navigate]);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-100 p-8">
        Loading profile...
      </div>
    );
  }

  if (error || !user) {
    return (
      <div className="min-h-screen bg-gray-100 p-8">
        <p className="text-red-600">
          {error || "Profile information unavailable."}
        </p>
      </div>
    );
  }

  const details = [
    { label: "Full Name", value: user.full_name },
    { label: "Email Address", value: user.email },
    { label: "Role", value: user.role },
    ...(user.roll_number
      ? [{ label: "Roll Number", value: user.roll_number }]
      : []),
    ...(user.department
      ? [{ label: "Department", value: user.department }]
      : []),
  ];

  return (
    <div className="min-h-screen bg-gray-100 p-6 md:p-10">
      <div className="max-w-2xl mx-auto">

        <h1 className="text-3xl font-bold mb-2">
          My Profile
        </h1>

        <p className="text-gray-500 mb-8">
          View your registered account information.
        </p>

        <div className="bg-white rounded-xl shadow-sm p-6 md:p-8">

          <div className="flex items-center gap-4 mb-8">
            <div className="w-16 h-16 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center text-2xl font-bold">
              {user.full_name?.charAt(0)?.toUpperCase() || "U"}
            </div>

            <div>
              <h2 className="text-xl font-bold">
                {user.full_name}
              </h2>

              <p className="text-gray-500 text-sm capitalize">
                {user.role}
              </p>
            </div>
          </div>

          <div className="divide-y">
            {details.map((detail) => (
              <div
                key={detail.label}
                className="py-4 flex flex-col sm:flex-row sm:justify-between gap-1"
              >
                <span className="text-gray-500">
                  {detail.label}
                </span>

                <span className="font-medium text-gray-800">
                  {detail.value}
                </span>
              </div>
            ))}
          </div>

          <p className="text-sm text-gray-400 mt-6">
            Profile information is read-only.
          </p>

        </div>
      </div>
    </div>
  );
}

export default Profile;
