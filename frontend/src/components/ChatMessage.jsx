import ProductCard from "./ProductCard";

export default function ChatMessage({ message, isLast, onOption }) {
  const isUser = message.role === "user";

  return (
    <>
      <div className={`chat-row ${isUser ? "user" : "bot"}`}>
        <div className="chat-bubble">{message.content}</div>

        {message.products && message.products.length > 0 && (
          <div className="chat-products">
            {message.products.map((p) => (
              <ProductCard key={p.id} product={p} compact />
            ))}
          </div>
        )}

        {message.time && <span className="chat-time">{message.time}</span>}
      </div>

      {message.followUp && (
        <div className="chat-row bot">
          <div className="chat-bubble">{message.followUp}</div>
        </div>
      )}

      {/* Option buttons are shown only under the newest bot message */}
      {isLast && message.options && message.options.length > 0 && (
        <div className="chips">
          {message.options.map((option) => (
            <button key={option} onClick={() => onOption(option)}>
              {option}
            </button>
          ))}
        </div>
      )}
    </>
  );
}