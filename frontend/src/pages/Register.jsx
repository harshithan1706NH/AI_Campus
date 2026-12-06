
import { useState } from "react";
import axios from "axios";
import { useNavigate } from "react-router-dom";

const API_URL = "http://localhost:5000";

function PasswordField({
  placeholder,
  value,
  onChange,
}) {
  const [visible, setVisible] = useState(false);

  return (
    <div className="relative">
      <input
        type={visible ? "text" : "password"}
        placeholder={placeholder}
        className="w-full border p-3 pr-12 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
        value={value}
        onChange={onChange}
        maxLength={8}
        required
      />

      <button
        type="button"
        onClick={() => setVisible((previous) => !previous)}
        className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-500 hover:text-gray-800 transition-colors"
        aria-label={visible ? "Hide password" : "Show password"}
        title={visible ? "Hide password" : "Show password"}
      >
        {visible ? (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M3 3l18 18" />
            <path d="M10.6 10.6a2 2 0 002.8 2.8" />
            <path d="M9.9 5.2A10.8 10.8 0 0112 5c5 0 9 5 9 7s-1.5 3.2-3.4 4.5" />
            <path d="M6.2 6.2C3.9 7.6 3 10 3 12c0 2 4 7 9 7 1.1 0 2.1-.2 3-.6" />
          </svg>
        ) : (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7z" />
            <circle cx="12" cy="12" r="3" />
          </svg>
        )}
      </button>
    </div>
  );
}

function Register() {
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [rollNumber, setRollNumber] = useState("");
  const [email, setEmail] = useState("");
  const [department, setDepartment] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const handleRegister = async (e) => {
    e.preventDefault();

    const normalizedRoll = rollNumber.trim();
    const normalizedEmail = email.trim().toLowerCase();

    if (!/^\d{10}$/.test(normalizedRoll)) {
      alert("Roll number must contain exactly 10 digits.");
      return;
    }

    const joiningYear = Number(normalizedRoll.substring(0, 4));

    if (joiningYear < 2023 || joiningYear > 2026) {
      alert("Joining year must be between 2023 and 2026.");
      return;
    }

    if (normalizedEmail !== `${normalizedRoll}@student.annauniv.edu`) {
      alert("Email must match your roll number.");
      return;
    }

    const passwordPattern =
      /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9])\S{8}$/;

    if (!passwordPattern.test(password)) {
      alert(
        "Password must be exactly 8 characters and contain uppercase, lowercase, number and special character."
      );
      return;
    }

    if (password !== confirmPassword) {
      alert("Passwords do not match.");
      return;
    }

    try {
      await axios.post(`${API_URL}/api/auth/register`, {
        full_name: name.trim(),
        roll_number: normalizedRoll,
        email: normalizedEmail,
        department,
        password,
      });

      alert("Registration successful. Please log in.");
      navigate("/login");
    } catch (error) {
      alert(error.response?.data?.message || "Registration failed");
      console.error(error);
    }
  };

  return (
    <div className="min-h-screen bg-gray-100 flex items-center justify-center py-8">
      <div className="bg-white p-8 rounded-xl shadow-lg w-full max-w-md">
        <h1 className="text-3xl font-bold text-center mb-6">
          AI Smart Campus
        </h1>

        <h2 className="text-xl text-center mb-6">
          Student Registration
        </h2>

        <form onSubmit={handleRegister} className="space-y-4">
          <input
            type="text"
            placeholder="Full Name"
            className="w-full border p-3 rounded-lg"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />

          <input
            type="text"
            placeholder="10-digit Roll Number"
            className="w-full border p-3 rounded-lg"
            value={rollNumber}
            onChange={(e) =>
              setRollNumber(e.target.value.replace(/\D/g, "").slice(0, 10))
            }
            maxLength={10}
            required
          />

          <input
            type="email"
            placeholder="College Email"
            className="w-full border p-3 rounded-lg"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />

          <select
            className="w-full border p-3 rounded-lg bg-white"
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            required
          >
            <option value="">Select Department</option>
            <option value="IT">Information Technology</option>
            <option value="CSE">Computer Science</option>
            <option value="EEE">Electrical and Electronics</option>
            <option value="ECE">Electronics and Communication</option>
            <option value="MECH">Mechanical</option>
          </select>

          <PasswordField
            placeholder="Password (exactly 8 characters)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />

          <PasswordField
            placeholder="Confirm Password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
          />

          <button
            type="submit"
            className="w-full bg-green-600 text-white p-3 rounded-lg hover:bg-green-700"
          >
            Register
          </button>
        </form>
      </div>
    </div>
  );
}

export default Register;
