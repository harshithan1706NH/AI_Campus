
import {
  createBrowserRouter,
  Outlet,
  RouterProvider,
} from "react-router-dom";

import Navbar from "./components/Navbar";
import FloatingChatbot from "./pages/FloatingChatbot";

import Home from "./pages/Home";
import Login from "./pages/Login";
import Register from "./pages/Register";
import ReportIssue from "./pages/ReportIssue";
import MyIssues from "./pages/MyIssues";
import IssueDetails from "./pages/IssueDetails";
import AdminDashboard from "./pages/AdminDashboard";
import Profile from "./pages/Profile";
import Chatbot from "./pages/Chatbot";

import ProtectedRoute from "./components/ProtectedRoute";

function AppLayout() {
  const role = localStorage.getItem("role")?.toLowerCase();

  const isStudent = role === "student";

  return (
    <>
      <Navbar />
      <Outlet />

      {isStudent && <FloatingChatbot />}
    </>
  );
}

const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: "/", element: <Home /> },
      { path: "/login", element: <Login /> },
      { path: "/register", element: <Register /> },

      {
        path: "/report",
        element: (
          <ProtectedRoute roleRequired="student">
            <ReportIssue />
          </ProtectedRoute>
        ),
      },

      {
        path: "/my-issues",
        element: (
          <ProtectedRoute roleRequired="student">
            <MyIssues />
          </ProtectedRoute>
        ),
      },

      {
        path: "/my-issues/:id",
        element: (
          <ProtectedRoute roleRequired="student">
            <IssueDetails />
          </ProtectedRoute>
        ),
      },

      {
        path: "/dashboard",
        element: (
          <ProtectedRoute roleRequired="admin">
            <AdminDashboard />
          </ProtectedRoute>
        ),
      },

      {
        path: "/profile",
        element: (
          <ProtectedRoute>
            <Profile />
          </ProtectedRoute>
        ),
      },

      {
        path: "/chat",
        element: (
          <ProtectedRoute roleRequired="student">
            <Chatbot />
          </ProtectedRoute>
        ),
      },
    ],
  },
]);

function App() {
  return <RouterProvider router={router} />;
}

export default App;
