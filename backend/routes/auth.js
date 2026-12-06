
const express = require("express");
const bcrypt = require("bcryptjs");
const jwt = require("jsonwebtoken");
const pool = require("../db");
const { authenticateToken } = require("../middleware/auth");

const router = express.Router();

const DEPARTMENTS = ["IT", "CSE", "EEE", "ECE", "MECH"];

// ==========================================
// STUDENT REGISTRATION
// ==========================================

router.post("/register", async (req, res) => {
  try {
    const {
      full_name,
      roll_number,
      email,
      department,
      password,
    } = req.body;

    if (!full_name || !roll_number || !email || !department || !password) {
      return res.status(400).json({
        message: "All fields are required",
      });
    }

    if (!/^\d{10}$/.test(roll_number)) {
      return res.status(400).json({
        message: "Roll number must contain exactly 10 digits",
      });
    }

    const joiningYear = Number(roll_number.substring(0, 4));

    if (joiningYear < 2023 || joiningYear > 2026) {
      return res.status(400).json({
        message: "Invalid joining year",
      });
    }

    if (email !== `${roll_number}@student.annauniv.edu`) {
      return res.status(400).json({
        message: "Email must match your roll number",
      });
    }

    if (!DEPARTMENTS.includes(department)) {
      return res.status(400).json({
        message: "Invalid department",
      });
    }

    if (
      password.length !== 8 ||
      !/[a-z]/.test(password) ||
      !/[A-Z]/.test(password) ||
      !/[0-9]/.test(password) ||
      !/[^A-Za-z0-9]/.test(password) ||
      /\s/.test(password)
    ) {
      return res.status(400).json({
        message:
          "Password must be exactly 8 characters with uppercase, lowercase, number and special character, without spaces",
      });
    }

    const existing = await pool.query(
      `SELECT id
       FROM public.users
       WHERE email = $1 OR roll_number = $2`,
      [email, roll_number]
    );

    if (existing.rows.length > 0) {
      return res.status(409).json({
        message: "Email or roll number already registered",
      });
    }

    const passwordHash = await bcrypt.hash(password, 10);

    const result = await pool.query(
      `INSERT INTO public.users
       (full_name, roll_number, email, password_hash, department, role)
       VALUES ($1, $2, $3, $4, $5, 'STUDENT')
       RETURNING id, full_name, roll_number, email, department, role`,
      [
        full_name.trim(),
        roll_number,
        email,
        passwordHash,
        department,
      ]
    );

    const user = result.rows[0];

    return res.status(201).json({
      message: "Registration successful",
      user: {
        id: user.id,
        name: user.full_name,
        email: user.email,
        roll_number: user.roll_number,
        department: user.department,
        role: user.role.toLowerCase(),
      },
    });
  } catch (error) {
    console.error("Registration error:", error);

    if (error.code === "23505") {
      return res.status(409).json({
        message: "Email or roll number already registered",
      });
    }

    return res.status(500).json({
      message: "Registration failed",
    });
  }
});

// ==========================================
// LOGIN
// ==========================================

router.post("/login", async (req, res) => {
  try {
    const { email, password } = req.body;

    if (!email || !password) {
      return res.status(400).json({
        message: "Email and password are required",
      });
    }

    const result = await pool.query(
      `SELECT id, full_name, email, password_hash, role,
              roll_number, department, is_active
       FROM public.users
       WHERE email = $1`,
      [email.toLowerCase()]
    );

    if (result.rows.length === 0) {
      return res.status(401).json({
        message: "Invalid email or password",
      });
    }

    const user = result.rows[0];

    if (!user.is_active) {
      return res.status(403).json({
        message: "Account is inactive",
      });
    }

    const isMatch = await bcrypt.compare(
      password,
      user.password_hash
    );

    if (!isMatch) {
      return res.status(401).json({
        message: "Invalid email or password",
      });
    }

    const token = jwt.sign(
      {
        role: user.role,
      },
      process.env.JWT_SECRET,
      {
        subject: user.id,
        expiresIn: "1d",
      }
    );

    return res.json({
      message: "Login successful",
      token,
      role: user.role.toLowerCase(),
      userId: user.id,
      user: {
        id: user.id,
        name: user.full_name,
        email: user.email,
        roll_number: user.roll_number,
        department: user.department,
        role: user.role.toLowerCase(),
      },
    });
  } catch (error) {
    console.error("Login error:", error);

    return res.status(500).json({
      message: "Login failed",
    });
  }
});

// ==========================================
// GET LOGGED-IN USER PROFILE
// ==========================================

router.get("/me", authenticateToken, async (req, res) => {
  try {
    const result = await pool.query(
      `SELECT id, full_name, email, roll_number,
              department, role, created_at
       FROM public.users
       WHERE id = $1 AND is_active = true`,
      [req.user.id]
    );

    if (result.rows.length === 0) {
      return res.status(404).json({
        message: "User account not found or inactive",
      });
    }

    const user = result.rows[0];

    return res.json({
      user: {
        id: user.id,
        full_name: user.full_name,
        email: user.email,
        roll_number: user.roll_number,
        department: user.department,
        role: user.role.toLowerCase(),
        created_at: user.created_at,
      },
    });
  } catch (error) {
    console.error("Profile fetch error:", error);

    return res.status(500).json({
      message: "Unable to retrieve profile",
    });
  }
});

module.exports = router;
