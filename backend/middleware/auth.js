
const jwt = require("jsonwebtoken");
const pool = require("../db");

const authenticateToken = async (req, res, next) => {
  const authHeader = req.headers.authorization;

  if (!authHeader || !authHeader.startsWith("Bearer ")) {
    return res.status(401).json({
      message: "Authentication required",
    });
  }

  const token = authHeader.slice(7).trim();

  if (!token) {
    return res.status(401).json({
      message: "Authentication required",
    });
  }

  let decoded;

  try {
    decoded = jwt.verify(token, process.env.JWT_SECRET, {
      algorithms: ["HS256"],
    });
  } catch (error) {
    return res.status(401).json({
      message: "Invalid or expired token",
    });
  }

  if (!decoded.sub) {
    return res.status(401).json({
      message: "Invalid authentication token",
    });
  }

  try {
    const result = await pool.query(
      `SELECT id, role, is_active
       FROM public.users
       WHERE id = $1`,
      [decoded.sub]
    );

    if (result.rows.length === 0 || !result.rows[0].is_active) {
      return res.status(401).json({
        message: "Account is inactive or no longer exists",
      });
    }

    const user = result.rows[0];

    req.user = {
      id: user.id,
      role: user.role,
    };

    next();
  } catch (error) {
    console.error("Authentication database error:", error);

    return res.status(503).json({
      message: "Unable to verify account. Please try again.",
    });
  }
};

const authorizeRole = (...roles) => {
  return (req, res, next) => {
    if (!req.user || !roles.includes(req.user.role)) {
      return res.status(403).json({
        message: "Access denied",
      });
    }

    next();
  };
};

module.exports = {
  authenticateToken,
  authorizeRole,
};
