
import { useEffect, useMemo, useState } from "react";
import { useBlocker, useNavigate } from "react-router-dom";

const API_URL = "http://localhost:5000";

const CLOUDINARY_URL =
  "https://api.cloudinary.com/v1_1/dhhei2ult/image/upload";

const UPLOAD_PRESET = "ai_campus_uploads";

const MAX_IMAGE_SIZE = 10 * 1024 * 1024;

const ALLOWED_IMAGE_TYPES = [
  "image/jpeg",
  "image/png",
  "image/webp",
];

const ALLOWED_IMAGE_FORMATS = ["jpg", "jpeg", "png", "webp"];

function ReportIssue() {
  const navigate = useNavigate();

  const [description, setDescription] = useState("");
  const [location, setLocation] = useState("");
  const [image, setImage] = useState(null);
  const [message, setMessage] = useState("");
  const [messageType, setMessageType] = useState("");
  const [loading, setLoading] = useState(false);

  const hasUnsavedData = Boolean(
    description.trim() || location.trim() || image
  );

  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      hasUnsavedData &&
      !loading &&
      currentLocation.pathname !== nextLocation.pathname
  );

  useEffect(() => {
    if (blocker.state !== "blocked") return;

    const shouldLeave = window.confirm(
      "You have an unsaved report. Are you sure you want to leave this page?"
    );

    if (shouldLeave) {
      blocker.proceed();
    } else {
      blocker.reset();
    }
  }, [blocker]);

  useEffect(() => {
    if (!hasUnsavedData || loading) return undefined;

    const handleBeforeUnload = (event) => {
      event.preventDefault();
      event.returnValue = "";
    };

    window.addEventListener("beforeunload", handleBeforeUnload);

    return () => {
      window.removeEventListener("beforeunload", handleBeforeUnload);
    };
  }, [hasUnsavedData, loading]);

  const imagePreview = useMemo(
    () => (image ? URL.createObjectURL(image) : ""),
    [image]
  );

  useEffect(() => {
    return () => {
      if (imagePreview) {
        URL.revokeObjectURL(imagePreview);
      }
    };
  }, [imagePreview]);

  const handleImageChange = (event) => {
    const selectedImage = event.target.files?.[0] || null;

    if (!selectedImage) {
      setImage(null);
      return;
    }

    if (!ALLOWED_IMAGE_TYPES.includes(selectedImage.type)) {
      setMessage("Only JPG, PNG and WebP images are allowed.");
      setMessageType("error");
      event.target.value = "";
      setImage(null);
      return;
    }

    if (selectedImage.size > MAX_IMAGE_SIZE) {
      setMessage("Image size cannot exceed 10 MB.");
      setMessageType("error");
      event.target.value = "";
      setImage(null);
      return;
    }

    setImage(selectedImage);
    setMessage("");
    setMessageType("");
  };

  const handleRemoveImage = () => {
    setImage(null);

    const fileInput = document.getElementById("issue-image");

    if (fileInput) {
      fileInput.value = "";
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();

    const trimmedDescription = description.trim();
    const trimmedLocation = location.trim();

    if (!trimmedDescription) {
      setMessage("Please provide an issue description.");
      setMessageType("error");
      return;
    }

    if (trimmedDescription.length > 5000) {
      setMessage("Description cannot exceed 5000 characters.");
      setMessageType("error");
      return;
    }

    if (!trimmedLocation) {
      setMessage("Please enter the issue location.");
      setMessageType("error");
      return;
    }

    if (trimmedLocation.length > 255) {
      setMessage("Location cannot exceed 255 characters.");
      setMessageType("error");
      return;
    }

    if (!image) {
      setMessage("Please upload an issue photograph.");
      setMessageType("error");
      return;
    }

    if (!ALLOWED_IMAGE_TYPES.includes(image.type)) {
      setMessage("Only JPG, PNG and WebP images are allowed.");
      setMessageType("error");
      return;
    }

    if (image.size > MAX_IMAGE_SIZE) {
      setMessage("Image size cannot exceed 10 MB.");
      setMessageType("error");
      return;
    }

    const token = localStorage.getItem("token");

    if (!token) {
      setMessage("Your session has expired. Please log in again.");
      setMessageType("error");
      return;
    }

    try {
      setLoading(true);
      setMessage("");
      setMessageType("");

      setMessage("Uploading photograph...");
      setMessageType("info");

      const formData = new FormData();

      formData.append("file", image);
      formData.append("upload_preset", UPLOAD_PRESET);

      const uploadResponse = await fetch(CLOUDINARY_URL, {
        method: "POST",
        body: formData,
      });

      const uploadData = await uploadResponse.json();

      const validCloudinaryResponse =
        uploadResponse.ok &&
        typeof uploadData.secure_url === "string" &&
        typeof uploadData.public_id === "string" &&
        uploadData.resource_type === "image" &&
        ALLOWED_IMAGE_FORMATS.includes(
          String(uploadData.format).toLowerCase()
        ) &&
        Number(uploadData.bytes) <= MAX_IMAGE_SIZE &&
        (() => {
          try {
            const uploadedUrl = new URL(uploadData.secure_url);

            return (
              uploadedUrl.protocol === "https:" &&
              uploadedUrl.hostname === "res.cloudinary.com" &&
              uploadedUrl.pathname.startsWith(
                "/dhhei2ult/image/upload/"
              )
            );
          } catch {
            return false;
          }
        })();

      if (!validCloudinaryResponse) {
        throw new Error(
          uploadData.error?.message ||
            "Invalid image upload response. Please select another photograph."
        );
      }

      setMessage("Processing issue with AI...");
      setMessageType("info");

      const response = await fetch(`${API_URL}/api/issues`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          description: trimmedDescription,
          location: trimmedLocation,
          imageUrl: uploadData.secure_url,
          imagePublicId: uploadData.public_id,
        }),
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.message || "Issue submission failed.");
      }

      setDescription("");
      setLocation("");
      setImage(null);

      navigate("/my-issues", { replace: true });
    } catch (error) {
      console.error("Issue submission error:", error);

      setMessage(error.message || "Failed to submit issue.");
      setMessageType("error");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-100 flex justify-center p-6 relative">
      <div className="bg-white p-8 rounded-xl shadow-lg w-full max-w-2xl">
        <h1 className="text-3xl font-bold mb-3 text-center">
          Report Campus Issue
        </h1>

        <p className="text-gray-500 mb-6 text-center">
          Describe the issue clearly and include its location.
        </p>

        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label className="block font-medium mb-2">
              Issue Description
            </label>

            <textarea
              rows="6"
              placeholder="Describe the issue in detail..."
              className="w-full border border-gray-300 p-3 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              maxLength={5000}
              required
              disabled={loading}
            />

            <p className="text-sm text-gray-400 text-right mt-1">
              {description.length}/5000 characters
            </p>
          </div>

          <div>
            <label className="block font-medium mb-2">
              Issue Location
            </label>

            <input
              type="text"
              placeholder="e.g. CEG Library, Ground Floor"
              className="w-full border border-gray-300 p-3 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
              value={location}
              onChange={(event) => setLocation(event.target.value)}
              maxLength={255}
              required
              disabled={loading}
            />
          </div>

          <div>
            <label className="block font-medium mb-2">
              Issue Photograph
            </label>

            <input
              id="issue-image"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={handleImageChange}
              className="w-full border border-gray-300 p-3 rounded-lg"
              required={!image}
              disabled={loading}
            />

            <p className="text-sm text-gray-500 mt-1">
              JPG, PNG or WebP. Maximum file size: 10 MB.
              On supported mobile devices, you can choose a photograph
              from the gallery or use the camera.
            </p>

            {image && (
              <div className="mt-3">
                <p className="text-sm text-gray-600 mb-2">
                  Selected photograph: {image.name}
                </p>

                <img
                  src={imagePreview}
                  alt="Selected issue"
                  className="max-h-48 rounded-lg border object-contain"
                />

                <button
                  type="button"
                  onClick={handleRemoveImage}
                  disabled={loading}
                  className="block mt-2 text-sm text-red-600 hover:text-red-800 underline disabled:opacity-50"
                >
                  Remove photograph
                </button>

                <p className="text-xs text-gray-500 mt-1">
                  To replace it, select another photograph above.
                </p>
              </div>
            )}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-indigo-600 text-white p-3 rounded-lg font-semibold hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {loading ? "Please wait..." : "Submit Issue"}
          </button>
        </form>

        {message && (
          <div
            className={`mt-5 p-3 rounded-lg text-center font-medium ${
              messageType === "success"
                ? "bg-green-100 text-green-700"
                : messageType === "error"
                  ? "bg-red-100 text-red-700"
                  : "bg-blue-100 text-blue-700"
            }`}
          >
            {message}
          </div>
        )}
      </div>
    </div>
  );
}

export default ReportIssue;
