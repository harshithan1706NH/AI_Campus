
import { useState } from "react";
import axios from "axios";

const API_URL = "http://localhost:5000";

export default function FloatingChatbot() {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content: "Hi! I'm your Campus Assistant. How can I help you?",
    },
  ]);

  const sendMessage = async () => {
    const current = message.trim();

    if (!current || loading) return;

    const token = localStorage.getItem("token");

    if (!token) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Your session has expired. Please log in again.",
        },
      ]);
      return;
    }

    const updatedMessages = [
      ...messages,
      { role: "user", content: current },
    ];

    setMessages(updatedMessages);
    setMessage("");
    setLoading(true);

    try {
      const conversation = updatedMessages
        .filter((item) =>
          ["user", "assistant"].includes(item.role)
        )
        .slice(-10)
        .map(({ role, content }) => ({ role, content }));

      const response = await axios.post(
        `${API_URL}/api/chat`,
        { messages: conversation },
        {
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          timeout: 35000,
        }
      );

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: response.data.reply,
        },
      ]);
    } catch (error) {
      const errorMessage =
        error.response?.data?.message ||
        "Unable to connect to the Campus Assistant.";

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: errorMessage,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <button
        onClick={() => setOpen((prev) => !prev)}
        aria-label="Open Campus Assistant"
        style={{
          position: "fixed",
          bottom: "20px",
          right: "20px",
          width: "60px",
          height: "60px",
          borderRadius: "50%",
          backgroundColor: "#4f46e5",
          color: "white",
          fontSize: "24px",
          border: "none",
          cursor: "pointer",
          zIndex: 9999,
          boxShadow: "0 4px 12px rgba(0,0,0,0.2)",
        }}
      >
        {open ? "×" : "💬"}
      </button>

      {open && (
        <div
          style={{
            position: "fixed",
            bottom: "95px",
            right: "20px",
            width: "340px",
            height: "440px",
            maxWidth: "calc(100vw - 30px)",
            maxHeight: "calc(100vh - 120px)",
            backgroundColor: "white",
            border: "1px solid #ddd",
            borderRadius: "12px",
            display: "flex",
            flexDirection: "column",
            overflow: "hidden",
            zIndex: 9999,
            boxShadow: "0 8px 30px rgba(0,0,0,0.15)",
          }}
        >
          <div
            style={{
              background: "#4f46e5",
              color: "white",
              padding: "15px",
              fontWeight: "600",
            }}
          >
            Campus Assistant
            <div style={{ fontSize: "12px", opacity: 0.85 }}>
              Powered by AI
            </div>
          </div>

          <div
            style={{
              flex: 1,
              padding: "12px",
              overflowY: "auto",
              background: "#f9fafb",
            }}
          >
            {messages.map((item, index) => (
              <div
                key={index}
                style={{
                  display: "flex",
                  justifyContent:
                    item.role === "user" ? "flex-end" : "flex-start",
                  marginBottom: "10px",
                }}
              >
                <div
                  style={{
                    maxWidth: "85%",
                    padding: "9px 12px",
                    borderRadius: "10px",
                    background:
                      item.role === "user" ? "#dbeafe" : "#e5e7eb",
                    color: "#111827",
                    fontSize: "14px",
                    whiteSpace: "pre-wrap",
                    overflowWrap: "anywhere",
                  }}
                >
                  {item.content}
                </div>
              </div>
            ))}

            {loading && (
              <div style={{ color: "#6b7280", fontSize: "13px" }}>
                Campus Assistant is typing...
              </div>
            )}
          </div>

          <form
            onSubmit={(event) => {
              event.preventDefault();
              sendMessage();
            }}
            style={{
              display: "flex",
              padding: "10px",
              borderTop: "1px solid #e5e7eb",
              gap: "6px",
            }}
          >
            <input
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Ask something..."
              maxLength={2000}
              disabled={loading}
              style={{
                flex: 1,
                minWidth: 0,
                padding: "10px",
                border: "1px solid #d1d5db",
                borderRadius: "7px",
                outline: "none",
              }}
            />

            <button
              type="submit"
              disabled={loading || !message.trim()}
              style={{
                padding: "8px 12px",
                background: "#4f46e5",
                color: "white",
                border: "none",
                borderRadius: "7px",
                cursor: "pointer",
                opacity: loading || !message.trim() ? 0.5 : 1,
              }}
            >
              Send
            </button>
          </form>
        </div>
      )}
    </>
  );
}
