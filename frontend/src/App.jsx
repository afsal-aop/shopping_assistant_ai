import { useEffect, useState } from "react";
import ProductCard from "./components/ProductCard";
import Chatbot from "./components/Chatbot";
import Cart from "./components/Cart";
import { useCart } from "./CartContext";
import { getProducts } from "./api";

const LABELS = {
  all: "All",
  laptop: "Laptops",
  phone: "Phones",
  headphones: "Headphones",
  smartwatch: "Smartwatches",
  tablet: "Tablets",
  speaker: "Speakers",
  tv: "TVs",
  camera: "Cameras",
  accessory: "Accessories",
};

export default function App() {
  const [products, setProducts] = useState([]);
  const [error, setError] = useState("");
  const [category, setCategory] = useState("all");
  const { count, openCart } = useCart();

  useEffect(() => {
    getProducts()
      .then(setProducts)
      .catch(() => setError("Could not load products. Is the backend running?"));
  }, []);

  const categories = ["all", ...new Set(products.map((p) => p.category))];
  const visible = category === "all" ? products : products.filter((p) => p.category === category);

  return (
    <div className="app">
      <header className="navbar">
        <div className="logo">⚡ TechStore</div>
        <nav>
          <a href="#products">Products</a>
          <a href="#about">About</a>
          <button className="cart-btn" onClick={openCart}>
            🛒 Cart ({count})
          </button>
        </nav>
      </header>

      <section className="hero">
        <h1>Find the perfect gadget</h1>
        <p>Laptops, phones, audio, wearables, TVs and more. Ask our AI assistant for help!</p>
      </section>

      <main id="products" className="container">
        <h2>Our Products ({visible.length})</h2>
        {error && <p className="error">{error}</p>}

        <div className="filter-bar">
          {categories.map((c) => (
            <button key={c} className={c === category ? "active" : ""} onClick={() => setCategory(c)}>
              {LABELS[c] || c}
            </button>
          ))}
        </div>

        <div className="product-grid">
          {visible.map((p) => (
            <ProductCard key={p.id} product={p} />
          ))}
        </div>
      </main>

      <footer id="about" className="footer">
        © 2026 TechStore (demo project)
      </footer>

      <Cart />
      <Chatbot />
    </div>
  );
}