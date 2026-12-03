import { useState } from "react";
import { API_URL } from "../api";
import { useCart } from "../CartContext";

const EMOJI = {
  laptop: "💻",
  phone: "📱",
  headphones: "🎧",
  smartwatch: "⌚",
  tablet: "📲",
  speaker: "🔊",
  tv: "📺",
  camera: "📷",
  accessory: "🔌",
};

function formatReviews(n) {
  if (!n) return "";
  return n >= 1000 ? `${(n / 1000).toFixed(1)}K` : `${n}`;
}

function imageSrc(image) {
  return /^https?:\/\//.test(image) ? image : `${API_URL}/images/${image}`;
}

function ProductImage({ product }) {
  const [failed, setFailed] = useState(false);
  if (product.image && !failed) {
    return <img src={imageSrc(product.image)} alt={product.name} onError={() => setFailed(true)} />;
  }
  return <span>{EMOJI[product.category] || "🛒"}</span>;
}

function AddToCartButton({ product }) {
  const { addToCart } = useCart();
  const [added, setAdded] = useState(false);
  const soldOut = product.stock <= 0;

  function handleClick() {
    addToCart(product);
    setAdded(true);
    setTimeout(() => setAdded(false), 1500);
  }

  return (
    <button className={`add-btn ${added ? "added" : ""}`} onClick={handleClick} disabled={soldOut}>
      {soldOut ? "Out of stock" : added ? "✓ Added" : "🛒 Add to Cart"}
    </button>
  );
}

export default function ProductCard({ product, compact = false }) {
  const specs = Object.entries(product.specs || {}).slice(0, 4);
  const colors = (product.colors || []).slice(0, 4);

  const rating = product.rating ? (
    <p className="rating">
      <span className="star">★</span> {product.rating}
      {product.reviews ? <span className="reviews"> ({formatReviews(product.reviews)} reviews)</span> : null}
    </p>
  ) : null;

  return (
    <div className={`product-card ${compact ? "compact" : ""}`}>
      <div className="product-image">
        <ProductImage product={product} />
      </div>

      <div className="product-info">
        <h3>{product.name}</h3>
        <p className="brand">
          {product.brand}
          {product.type ? ` · ${product.type}` : ""}
        </p>
        {rating}
        <p className="price">₹{product.price.toLocaleString("en-IN")}</p>

        <p className="desc">{product.description}</p>

        {!compact && (
          <>
            <ul className="specs">
              {specs.map(([key, value]) => (
                <li key={key}>
                  <strong>{key}:</strong> {value}
                </li>
              ))}
            </ul>
            {colors.length > 0 && <p className="colors">🎨 {colors.join(", ")}</p>}
            <p className={product.stock > 0 ? "stock in" : "stock out"}>
              {product.stock > 0 ? "In stock" : "Out of stock"}
            </p>
          </>
        )}

        <AddToCartButton product={product} />
      </div>
    </div>
  );
}