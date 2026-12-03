import { useEffect, useRef, useState } from "react";
import ChatMessage from "./ChatMessage";
import ChatInput from "./ChatInput";
import { sendChatMessage } from "../api";

function timeNow() {
  return new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function makeWelcome() {
  return {
    role: "assistant",
    content:
      "Hello! 👋 I'm TechBot, your AI shopping assistant. I'll ask a few quick questions and find the perfect gadget for you. What are you looking for today?",
    products: [],
    options: ["Laptops", "Phones", "Headphones", "Smartwatches", "Tablets", "Speakers", "TVs", "Cameras", "Accessories"],
    time: timeNow(),
  };
}

export default function Chatbot() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState(() => [makeWelcome()]);
  const [loading, setLoading] = useState(false);
  // A fresh session on every page load keeps the screen and the backend memory in sync
  const [sessionId, setSessionId] = useState(() => crypto.randomUUID());
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, isOpen]);

  async function handleSend(text) {
    const clean = text.trim();
    if (!clean || loading) return;

    setMessages((prev) => [...prev, { role: "user", content: clean, products: [], time: timeNow() }]);
    setLoading(true);

    try {
      const data = await sendChatMessage(clean, sessionId);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.reply,
          products: data.products || [],
          options: data.options || [],
          followUp: data.follow_up || null,
          time: timeNow(),
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Sorry, I couldn't reach the server. Is the backend running?",
          products: [],
          options: [],
          time: timeNow(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function handleNewChat() {
    setSessionId(crypto.randomUUID());
    setMessages([makeWelcome()]);
  }

  return (
    <>
      {!isOpen && (
        <button className="chat-toggle" onClick={() => setIsOpen(true)} aria-label="Open chat">
          💬
        </button>
      )}

      {isOpen && (
        <div className="chat-window">
          <div className="chat-header">
            <div>
              <div className="chat-title">🤖 TechBot</div>
              <div className="chat-subtitle">
                Your AI Shopping Assistant · <span className="online">● Online</span>
              </div>
            </div>
            <div>
              <button onClick={handleNewChat} title="New chat">↻</button>
              <button onClick={() => setIsOpen(false)} title="Close">✕</button>
            </div>
          </div>

          <div className="chat-messages">
            {messages.map((m, i) => (
              <ChatMessage
                key={i}
                message={m}
                isLast={i === messages.length - 1 && !loading}
                onOption={handleSend}
              />
            ))}

            {loading && (
              <div className="chat-row bot">
                <div className="chat-bubble typing">Typing...</div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          <ChatInput onSend={handleSend} disabled={loading} />
        </div>
      )}
    </>
  );
}