
import { useNavigate } from "react-router-dom";

function Navbar() {
  const token = localStorage.getItem("token");
  const role = localStorage.getItem("role");

  const navigate = useNavigate();

  const logout = () => {
    localStorage.removeItem("token");
    localStorage.removeItem("role");
    localStorage.removeItem("userId");

    navigate("/login", { replace: true });
  };

  if (!token) return null;

  return (
    <nav className="bg-blue-600 text-white px-6 py-4 flex items-center">
      <h1
        className="font-bold text-xl cursor-pointer"
        onClick={() =>
          navigate(role === "admin" ? "/dashboard" : "/report")
        }
      >
        AI Smart Campus
      </h1>

      <div className="flex gap-3 ml-6">
        {role === "student" && (
          <>
            <button
              onClick={() => navigate("/report")}
              className="bg-white text-blue-600 px-4 py-2 rounded"
            >
              Report Issue
            </button>

            <button
              onClick={() => navigate("/my-issues")}
              className="bg-white text-blue-600 px-4 py-2 rounded"
            >
              My Issues
            </button>
          </>
        )}

        {role === "admin" && (
          <button
            onClick={() => navigate("/dashboard")}
            className="bg-white text-blue-600 px-4 py-2 rounded"
          >
            Dashboard
          </button>
        )}
      </div>

      <div className="ml-auto flex gap-3">
        <button
          onClick={() => navigate("/profile")}
          className="bg-white text-blue-600 px-4 py-2 rounded"
        >
          Profile
        </button>

        <button
          onClick={logout}
          className="bg-red-500 px-4 py-2 rounded"
        >
          Logout
        </button>
      </div>
    </nav>
  );
}

export default Navbar;
