
const express = require("express");
const axios = require("axios");
const pool = require("../db");
const cloudinary = require("../config/cloudinary");

const {
  authenticateToken,
  authorizeRole,
} = require("../middleware/auth");

const router = express.Router();

const ML_API_URL =
  "https://harshi17-campus-ml.hf.space";

const GROQ_API_URL =
  "https://api.groq.com/openai/v1/chat/completions";

const VALID_CATEGORIES = [
  "Electrical",
  "Network",
  "Water & Plumbing",
  "Cleanliness",
  "Infrastructure",
  "Furniture & Equipment",
  "Safety & Security",
];

const VALID_SEVERITIES = ["Low", "Medium", "High"];

const VALID_PRIORITIES = ["Critical", "High", "Medium", "Low"];

const VALID_STATUSES = ["Pending", "In Progress", "Solved"];

const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

// --------------------------------------------------
// COMMON HELPERS
// --------------------------------------------------

const isValidUUID = (id) => UUID_REGEX.test(id);

// Verify that the supplied URL and public ID refer to the same image
// inside this project's Cloudinary account.
const isValidCloudinaryImage = (imageUrl, imagePublicId) => {
  if (
    typeof imageUrl !== "string" ||
    typeof imagePublicId !== "string" ||
    !imageUrl.trim() ||
    !imagePublicId.trim() ||
    imagePublicId !== imagePublicId.trim()
  ) {
    return false;
  }

  try {
    const parsedUrl = new URL(imageUrl);

    if (
      parsedUrl.protocol !== "https:" ||
      parsedUrl.hostname !== "res.cloudinary.com" ||
      parsedUrl.port ||
      parsedUrl.username ||
      parsedUrl.password ||
      parsedUrl.search ||
      parsedUrl.hash
    ) {
      return false;
    }

    const uploadPrefix = "/dhhei2ult/image/upload/";

    if (!parsedUrl.pathname.startsWith(uploadPrefix)) {
      return false;
    }

    const pathAfterUpload = decodeURIComponent(
      parsedUrl.pathname.slice(uploadPrefix.length)
    );

    const pathSegments = pathAfterUpload.split("/");

    const versionIndex = pathSegments.findIndex((segment) =>
      /^v\d+$/.test(segment)
    );

    if (
      versionIndex === -1 ||
      versionIndex === pathSegments.length - 1
    ) {
      return false;
    }

    const publicIdWithExtension = pathSegments
      .slice(versionIndex + 1)
      .join("/");

    const publicId = publicIdWithExtension.replace(
      /\.(jpg|jpeg|png|webp)$/i,
      ""
    );

    return (
      publicId.length > 0 &&
      publicId === imagePublicId &&
      !publicId.includes("\\")
    );
  } catch {
    return false;
  }
};

const findValidValue = (value, allowedValues) => {
  if (typeof value !== "string") return null;

  return (
    allowedValues.find(
      (item) => item.toLowerCase() === value.trim().toLowerCase()
    ) || null
  );
};

// --------------------------------------------------
// GROQ: GENERATE ISSUE TITLE
// Falls back to description if Groq fails.
// --------------------------------------------------

const generateTitle = async (description) => {
  try {
    const response = await axios.post(
      GROQ_API_URL,
      {
        model: "llama-3.3-70b-versatile",
        messages: [
          {
            role: "system",
            content:
              "Generate only a concise issue title of at most 12 words. Do not include explanations or quotation marks.",
          },
          {
            role: "user",
            content: description,
          },
        ],
        temperature: 0,
      },
      {
        headers: {
          Authorization: `Bearer ${process.env.GROQ_API_KEY}`,
          "Content-Type": "application/json",
        },
        timeout: 15000,
      }
    );

    const title = response.data.choices?.[0]?.message?.content?.trim();

    if (title) {
      return title.slice(0, 150);
    }
  } catch (error) {
    console.error("Groq title generation failed:", {
      status: error.response?.status,
      message: error.message,
    });
  }

  return description
    .trim()
    .split(/\s+/)
    .slice(0, 12)
    .join(" ")
    .slice(0, 150);
};

// --------------------------------------------------
// ML: CATEGORY AND SEVERITY PREDICTION
// Uses the Gradio queue API.
// ML does not block report submission.
// --------------------------------------------------

const predictIssue = async (imageUrl, description) => {
  const hfToken = process.env.HF_TOKEN?.trim();
  const authHeaders = hfToken ? { Authorization: `Bearer ${hfToken}` } : {};

  const queueResponse = await axios.post(
    `${ML_API_URL}/gradio_api/call/predict`,
    {
      data: [imageUrl, description],
    },
    {
      timeout: 45000,
      headers: {
        "Content-Type": "application/json",
        ...authHeaders,
      },
    }
  );

  const eventId = queueResponse.data?.event_id;

  if (!eventId) {
    throw new Error("ML service did not return an event ID.");
  }

  const resultResponse = await axios.get(
    `${ML_API_URL}/gradio_api/call/predict/${encodeURIComponent(eventId)}`,
    {
      responseType: "text",
      timeout: 120000,
      headers: {
        Accept: "text/event-stream",
        ...authHeaders,
      },
    }
  );

  const eventStream =
    typeof resultResponse.data === "string"
      ? resultResponse.data
      : String(resultResponse.data ?? "");

  const events = eventStream
    .split(/\r?\n\r?\n/)
    .filter((event) => event.trim());

  const completeEvent = events.find((event) =>
    /^event:\s*complete\s*$/m.test(event)
  );

  const errorEvent = events.find((event) =>
    /^event:\s*error\s*$/m.test(event)
  );

  if (!completeEvent) {
    const errorData = errorEvent
      ?.split(/\r?\n/)
      .find((line) => line.startsWith("data:"))
      ?.slice(5)
      .trim();

    throw new Error(
      errorData || "ML prediction did not complete successfully."
    );
  }

  const dataLine = completeEvent
    .split(/\r?\n/)
    .find((line) => line.startsWith("data:"));

  if (!dataLine) {
    throw new Error("ML service returned an empty prediction event.");
  }

  let predictionData;

  try {
    predictionData = JSON.parse(dataLine.slice(5).trim());
  } catch {
    throw new Error("ML service returned invalid JSON.");
  }

  if (
    !Array.isArray(predictionData) ||
    !predictionData[0] ||
    typeof predictionData[0] !== "object"
  ) {
    throw new Error("ML service returned an invalid prediction format.");
  }

  return predictionData[0];
};

// --------------------------------------------------
// BACKGROUND ML CLASSIFICATION
// Runs after the report has been saved.
// --------------------------------------------------

const classifyIssueInBackground = async (
  issueId,
  imageUrl,
  description
) => {
  try {
    console.log(
      `Starting ML classification for issue ${issueId}`
    );

    const prediction = await predictIssue(
      imageUrl,
      description
    );

    const category = findValidValue(
      prediction?.category,
      VALID_CATEGORIES
    );

    const severity = findValidValue(
      prediction?.severity,
      VALID_SEVERITIES
    );

    if (!category || !severity) {
      console.error(
        `Invalid ML prediction for issue ${issueId}:`,
        prediction
      );
      return;
    }

    const predictedPriority =
      severity === "High"
        ? "High"
        : severity === "Medium"
          ? "Medium"
          : "Low";

    const result = await pool.query(
      `UPDATE public.issues
       SET
         category = $1,
         severity = $2,
         priority = COALESCE(priority, $3),
         updated_at = NOW()
       WHERE id = $4`,
      [
        category,
        severity,
        predictedPriority,
        issueId,
      ]
    );

    if (result.rowCount === 0) {
      console.error(
        `Issue ${issueId} was not found during ML update.`
      );
      return;
    }

    console.log(
      `ML classification completed for issue ${issueId}:`,
      {
        category,
        severity,
        priority: predictedPriority,
      }
    );
  } catch (error) {
    console.error(
      `Background ML classification failed for issue ${issueId}:`,
      {
        status: error.response?.status,
        message: error.message,
        response: error.response?.data,
      }
    );
  }
};

// --------------------------------------------------
// STUDENT: SUBMIT ISSUE
// POST /api/issues
// Saves the report even if ML is unavailable.
// Deletes the Cloudinary image if database saving fails.
// --------------------------------------------------

router.post(
  "/",
  authenticateToken,
  authorizeRole("STUDENT"),
  async (req, res) => {
    let client;

    // Track the image only after URL/public ID validation.
    let uploadedImagePublicId = null;

    // Prevent deleting an image after a successful commit.
    let issueSaved = false;

    try {
      const {
        description,
        location,
        imageUrl,
        imagePublicId,
      } = req.body;

      // Validate mandatory fields.
      if (
        typeof description !== "string" ||
        !description.trim() ||
        typeof location !== "string" ||
        !location.trim() ||
        typeof imageUrl !== "string" ||
        !imageUrl.trim() ||
        typeof imagePublicId !== "string" ||
        !imagePublicId.trim()
      ) {
        return res.status(400).json({
          message:
            "Description, location and photograph are required.",
        });
      }

      if (
        description.trim().length > 5000 ||
        location.trim().length > 255
      ) {
        return res.status(400).json({
          message:
            "Description or location exceeds the allowed length.",
        });
      }

      // Validate that the Cloudinary URL and public ID match.
      if (!isValidCloudinaryImage(imageUrl, imagePublicId)) {
        return res.status(400).json({
          message: "Invalid Cloudinary image URL or public ID.",
        });
      }

      // Only a validated image ID is eligible for cleanup.
      uploadedImagePublicId = imagePublicId;

      // Generate title. Groq failure has a fallback.
      const title = await generateTitle(description.trim());

      // Save the report without waiting for ML.
      client = await pool.connect();

      await client.query("BEGIN");

      const issueResult = await client.query(
        `INSERT INTO public.issues (
          student_id,
          title,
          description,
          location,
          image_url,
          image_public_id,
          category,
          severity,
          priority,
          status,
          is_viewed_by_admin
        )
        VALUES (
          $1, $2, $3, $4, $5, $6,
          NULL, NULL, NULL, 'Pending', FALSE
        )
        RETURNING *`,
        [
          req.user.id,
          title,
          description.trim(),
          location.trim(),
          imageUrl,
          imagePublicId,
        ]
      );

      const issue = issueResult.rows[0];

      // Record initial status history.
      await client.query(
        `INSERT INTO public.issue_status_history (
          issue_id,
          previous_status,
          new_status,
          changed_by_user_id,
          actor_type
        )
        VALUES ($1, NULL, 'Pending', NULL, 'SYSTEM')`,
        [issue.id]
      );

      await client.query("COMMIT");

      // The database transaction has succeeded.
      issueSaved = true;

      // Release the connection before background processing.
      client.release();
      client = null;

      // Respond to the student immediately.
      res.status(201).json({
        message: "Issue submitted successfully.",
        issue,
        classificationStatus: "PENDING",
      });

      // Run ML separately. It cannot undo the saved report.
      setImmediate(() => {
        classifyIssueInBackground(
          issue.id,
          imageUrl,
          description.trim()
        );
      });

    } catch (error) {
      if (client) {
        await client.query("ROLLBACK").catch(() => {});
      }

      console.error("Issue submission error:", error);

      // Delete the uploaded image if the database transaction failed.
      if (uploadedImagePublicId && !issueSaved) {
        try {
          const deletionResult = await cloudinary.uploader.destroy(
            uploadedImagePublicId,
            {
              resource_type: "image",
              invalidate: true,
            }
          );

          console.log(
            "Cloudinary cleanup result:",
            deletionResult.result
          );
        } catch (cleanupError) {
          console.error(
            "Cloudinary image cleanup failed:",
            cleanupError.message
          );
        }
      }

      if (!res.headersSent) {
        return res.status(500).json({
          message: "Issue submission failed. Please try again.",
        });
      }
    } finally {
      if (client) {
        client.release();
      }
    }
  }
);

// --------------------------------------------------
// STUDENT: GET OWN REPORTS
// GET /api/issues/student/me
// --------------------------------------------------

router.get(
  "/student/me",
  authenticateToken,
  authorizeRole("STUDENT"),
  async (req, res) => {
    try {
      const result = await pool.query(
        `SELECT *
         FROM public.issues
         WHERE student_id = $1
         ORDER BY reported_at DESC`,
        [req.user.id]
      );

      return res.json(result.rows);
    } catch (error) {
      console.error("Student reports error:", error);

      return res.status(500).json({
        message: "Error fetching your reports.",
      });
    }
  }
);

// --------------------------------------------------
// ADMIN: DASHBOARD STATISTICS
// GET /api/issues/admin/stats
// --------------------------------------------------

router.get(
  "/admin/stats",
  authenticateToken,
  authorizeRole("ADMIN"),
  async (req, res) => {
    try {
      const result = await pool.query(`
        SELECT
          COUNT(*)::INT AS total_reports,
          COUNT(*) FILTER (
            WHERE status = 'Pending'
          )::INT AS pending,
          COUNT(*) FILTER (
            WHERE status = 'In Progress'
          )::INT AS in_progress,
          COUNT(*) FILTER (
            WHERE status = 'Solved'
          )::INT AS solved,
          COUNT(*) FILTER (
            WHERE is_viewed_by_admin = FALSE
          )::INT AS unread
        FROM public.issues
      `);

      return res.json(result.rows[0]);
    } catch (error) {
      console.error("Dashboard statistics error:", error);

      return res.status(500).json({
        message: "Error fetching dashboard statistics.",
      });
    }
  }
);

// --------------------------------------------------
// ADMIN: GET ALL REPORTS
// GET /api/issues/admin
// Supports search, status, priority and sorting.
// --------------------------------------------------

router.get(
  "/admin",
  authenticateToken,
  authorizeRole("ADMIN"),
  async (req, res) => {
    try {
      const { status, priority, search, sort } = req.query;

      let query = `
        SELECT
          i.*,
          u.full_name AS student_name,
          u.roll_number,
          u.email AS student_email,
          u.department
        FROM public.issues i
        JOIN public.users u ON i.student_id = u.id
        WHERE 1 = 1
      `;

      const values = [];

      if (status && status !== "All") {
        if (!VALID_STATUSES.includes(status)) {
          return res.status(400).json({
            message: "Invalid status filter.",
          });
        }

        values.push(status);
        query += ` AND i.status = $${values.length}`;
      }

      if (priority && priority !== "All") {
        if (!VALID_PRIORITIES.includes(priority)) {
          return res.status(400).json({
            message: "Invalid priority filter.",
          });
        }

        values.push(priority);
        query += ` AND i.priority = $${values.length}`;
      }

      if (search && search.trim()) {
        values.push(`%${search.trim()}%`);

        query += `
          AND (
            i.title ILIKE $${values.length}
            OR i.location ILIKE $${values.length}
          )
        `;
      }

      if (sort === "priority") {
        query += `
          ORDER BY
            CASE i.priority
              WHEN 'Critical' THEN 1
              WHEN 'High' THEN 2
              WHEN 'Medium' THEN 3
              WHEN 'Low' THEN 4
              ELSE 5
            END ASC,
            i.reported_at DESC
        `;
      } else {
        query += ` ORDER BY i.reported_at DESC`;
      }

      const result = await pool.query(query, values);

      return res.json(result.rows);
    } catch (error) {
      console.error("Admin reports error:", error);

      return res.status(500).json({
        message: "Error fetching admin reports.",
      });
    }
  }
);

// --------------------------------------------------
// ADMIN: UPDATE STATUS AND PRIORITY ATOMICALLY
// PUT /api/issues/:id/admin-update
// --------------------------------------------------

router.put(
  "/:id/admin-update",
  authenticateToken,
  authorizeRole("ADMIN"),
  async (req, res) => {
    const { id } = req.params;
    const { status, priority } = req.body;

    if (!isValidUUID(id)) {
      return res.status(400).json({
        message: "Invalid report ID.",
      });
    }

    if (!VALID_STATUSES.includes(status)) {
      return res.status(400).json({
        message: "Invalid status.",
      });
    }

    if (!VALID_PRIORITIES.includes(priority)) {
      return res.status(400).json({
        message: "Invalid priority.",
      });
    }

    let client;

    try {
      client = await pool.connect();

      await client.query("BEGIN");

      const currentResult = await client.query(
        `SELECT *
         FROM public.issues
         WHERE id = $1
         FOR UPDATE`,
        [id]
      );

      if (currentResult.rows.length === 0) {
        await client.query("ROLLBACK");

        return res.status(404).json({
          message: "Report not found.",
        });
      }

      const currentIssue = currentResult.rows[0];
      const previousStatus = currentIssue.status;
      const statusChanged = status !== previousStatus;

      const allowedTransitions = {
        Pending: ["In Progress", "Solved"],
        "In Progress": ["Solved"],
        Solved: [],
      };

      if (
        statusChanged &&
        !allowedTransitions[previousStatus].includes(status)
      ) {
        await client.query("ROLLBACK");

        return res.status(400).json({
          message: `Cannot change status from ${previousStatus} to ${status}.`,
        });
      }

      const updatedResult = await client.query(
        `UPDATE public.issues
         SET
           status = $1::VARCHAR,
           priority = $2::VARCHAR,
           resolved_at = CASE
             WHEN $1::VARCHAR = 'Solved'::VARCHAR
             THEN COALESCE(resolved_at, NOW())
             ELSE NULL
           END,
           updated_at = NOW()
         WHERE id = $3
         RETURNING *`,
        [status, priority, id]
      );

      if (statusChanged) {
        await client.query(
          `INSERT INTO public.issue_status_history (
            issue_id,
            previous_status,
            new_status,
            changed_by_user_id,
            actor_type
          )
          VALUES ($1, $2, $3, $4, 'ADMIN')`,
          [id, previousStatus, status, req.user.id]
        );
      }

      await client.query("COMMIT");

      return res.json({
        message: "Report changes saved successfully.",
        issue: updatedResult.rows[0],
      });
    } catch (error) {
      if (client) {
        await client.query("ROLLBACK").catch(() => {});
      }

      console.error("Admin report update error:", error);

      return res.status(500).json({
        message: "Unable to save report changes.",
      });
    } finally {
      if (client) client.release();
    }
  }
);

// --------------------------------------------------
// ADMIN: UPDATE STATUS
// PUT /api/issues/:id/status
// Retained for compatibility.
// --------------------------------------------------

router.put(
  "/:id/status",
  authenticateToken,
  authorizeRole("ADMIN"),
  async (req, res) => {
    const { id } = req.params;
    const { status } = req.body;

    if (!isValidUUID(id)) {
      return res.status(400).json({
        message: "Invalid report ID.",
      });
    }

    if (!VALID_STATUSES.includes(status)) {
      return res.status(400).json({
        message: "Invalid status.",
      });
    }

    let client;

    try {
      client = await pool.connect();

      await client.query("BEGIN");

      const currentResult = await client.query(
        `SELECT status
         FROM public.issues
         WHERE id = $1
         FOR UPDATE`,
        [id]
      );

      if (currentResult.rows.length === 0) {
        await client.query("ROLLBACK");

        return res.status(404).json({
          message: "Report not found.",
        });
      }

      const previousStatus = currentResult.rows[0].status;

      const allowedTransitions = {
        Pending: ["In Progress", "Solved"],
        "In Progress": ["Solved"],
        Solved: [],
      };

      if (!allowedTransitions[previousStatus].includes(status)) {
        await client.query("ROLLBACK");

        return res.status(400).json({
          message: `Cannot change status from ${previousStatus} to ${status}.`,
        });
      }

      const updatedResult = await client.query(
        `UPDATE public.issues
         SET
           status = $1,
           resolved_at = CASE
             WHEN $1 = 'Solved' THEN NOW()
             ELSE NULL
           END,
           updated_at = NOW()
         WHERE id = $2
         RETURNING *`,
        [status, id]
      );

      await client.query(
        `INSERT INTO public.issue_status_history (
          issue_id,
          previous_status,
          new_status,
          changed_by_user_id,
          actor_type
        )
        VALUES ($1, $2, $3, $4, 'ADMIN')`,
        [id, previousStatus, status, req.user.id]
      );

      await client.query("COMMIT");

      return res.json({
        message: "Status updated successfully.",
        issue: updatedResult.rows[0],
      });
    } catch (error) {
      if (client) {
        await client.query("ROLLBACK").catch(() => {});
      }

      console.error("Status update error:", error);

      return res.status(500).json({
        message: "Status update failed.",
      });
    } finally {
      if (client) client.release();
    }
  }
);

// --------------------------------------------------
// ADMIN: UPDATE PRIORITY
// PUT /api/issues/:id/priority
// --------------------------------------------------

router.put(
  "/:id/priority",
  authenticateToken,
  authorizeRole("ADMIN"),
  async (req, res) => {
    try {
      const { id } = req.params;
      const { priority } = req.body;

      if (!isValidUUID(id)) {
        return res.status(400).json({
          message: "Invalid report ID.",
        });
      }

      if (!VALID_PRIORITIES.includes(priority)) {
        return res.status(400).json({
          message: "Invalid priority.",
        });
      }

      const result = await pool.query(
        `UPDATE public.issues
         SET
           priority = $1,
           updated_at = NOW()
         WHERE id = $2
         RETURNING *`,
        [priority, id]
      );

      if (result.rows.length === 0) {
        return res.status(404).json({
          message: "Report not found.",
        });
      }

      return res.json({
        message: "Priority updated successfully.",
        issue: result.rows[0],
      });
    } catch (error) {
      console.error("Priority update error:", error);

      return res.status(500).json({
        message: "Priority update failed.",
      });
    }
  }
);

// --------------------------------------------------
// GET INDIVIDUAL REPORT
// GET /api/issues/:id
//
// Admin opening a report marks it as viewed.
// Students can only access their own reports.
// --------------------------------------------------

router.get(
  "/:id",
  authenticateToken,
  async (req, res) => {
    try {
      const { id } = req.params;

      if (!isValidUUID(id)) {
        return res.status(400).json({
          message: "Invalid report ID.",
        });
      }

      let result;

      if (req.user.role === "ADMIN") {
        result = await pool.query(
          `SELECT
             i.*,
             u.full_name AS student_name,
             u.roll_number,
             u.email AS student_email,
             u.department
           FROM public.issues i
           JOIN public.users u ON i.student_id = u.id
           WHERE i.id = $1`,
          [id]
        );

        if (result.rows.length === 0) {
          return res.status(404).json({
            message: "Report not found.",
          });
        }

        await pool.query(
          `UPDATE public.issues
           SET is_viewed_by_admin = TRUE
           WHERE id = $1`,
          [id]
        );

        return res.json({
          ...result.rows[0],
          is_viewed_by_admin: true,
        });
      }

      if (req.user.role === "STUDENT") {
        result = await pool.query(
          `SELECT *
           FROM public.issues
           WHERE id = $1 AND student_id = $2`,
          [id, req.user.id]
        );

        if (result.rows.length === 0) {
          return res.status(404).json({
            message: "Report not found.",
          });
        }

        return res.json(result.rows[0]);
      }

      return res.status(403).json({
        message: "Access denied.",
      });
    } catch (error) {
      console.error("Single report error:", error);

      return res.status(500).json({
        message: "Error fetching report details.",
      });
    }
  }
);

module.exports = router;
