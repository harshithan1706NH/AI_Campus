import { useState } from "react";
import axios from "axios";
import { API_URL } from "../config/api";

function Chatbot() {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([
    {
      sender: "bot",
      text: "Hello! I am your Campus Assistant. How can I help you today?",
    },
  ]);

  const [loading, setLoading] = useState(false);

  const sendMessage = async () => {
    const currentMessage = message.trim();
    if (!currentMessage || loading) return;

    const token = localStorage.getItem("token");

    if (!token) {
      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text: "Your session has expired. Please log in again.",
        },
      ]);
      return;
    }

    const userMessage = {
      sender: "user",
      text: currentMessage,
    };

    const updatedMessages = [...messages, userMessage];
    setMessages(updatedMessages);
    setMessage("");

    try {
      setLoading(true);

      const conversation = updatedMessages
        .slice(-10)
        .map((item) => ({
          role: item.sender === "user" ? "user" : "assistant",
          content: item.text,
        }));

      const res = await axios.post(
        `${API_URL}/api/chat`,
        {
          messages: conversation,
        },
        {
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          timeout: 35000,
        }
      );

      const botMessage = {
        sender: "bot",
        text: res.data.reply,
      };

      setMessages((prev) => [...prev, botMessage]);

    } catch (error) {
      console.log(error);

      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text:
            error.response?.data?.message ||
            "Sorry, something went wrong.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-6 bg-gray-100 min-h-screen">

      <div className="max-w-3xl mx-auto bg-white rounded-xl shadow">

        <div className="bg-indigo-600 text-white p-4 rounded-t-xl">
          <h1 className="text-xl font-bold">
            Campus Assistant
          </h1>
        </div>

        <div className="h-[500px] overflow-y-auto p-4 space-y-3">

          {messages.map((msg, index) => (
            <div
              key={index}
              className={`p-3 rounded-lg max-w-[80%]
              ${
                msg.sender === "user"
                  ? "bg-indigo-100 ml-auto"
                  : "bg-gray-200"
              }`}
            >
              {msg.text}
            </div>
          ))}

          {loading && (
            <div className="bg-gray-200 p-3 rounded-lg w-fit">
              Typing...
            </div>
          )}

        </div>

        <div className="flex gap-2 p-4 border-t">

          <input
            type="text"
            value={message}
            onChange={(e) =>
              setMessage(e.target.value)
            }
            placeholder="Ask something..."
            className="flex-1 border rounded-lg p-3"
          />

          <button
            onClick={sendMessage}
            className="bg-indigo-600 text-white px-6 rounded-lg"
          >
            Send
          </button>

        </div>

      </div>

    </div>
  );
}

export default Chatbot;