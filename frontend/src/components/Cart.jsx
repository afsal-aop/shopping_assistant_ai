import { useCart } from "../CartContext";

const rupees = (n) => `₹${n.toLocaleString("en-IN")}`;

export default function Cart() {
  const { items, isOpen, closeCart, changeQty, removeFromCart, clearCart, total } = useCart();
  if (!isOpen) return null;

  return (
    <div className="cart-overlay" onClick={closeCart}>
      <aside className="cart-drawer" onClick={(e) => e.stopPropagation()}>
        <div className="cart-header">
          <h2>🛒 Your Cart</h2>
          <button onClick={closeCart} aria-label="Close cart">✕</button>
        </div>

        {items.length === 0 ? (
          <p className="cart-empty">Your cart is empty. Ask TechBot for recommendations!</p>
        ) : (
          <>
            <ul className="cart-list">
              {items.map((item) => (
                <li key={item.id} className="cart-item">
                  <div className="cart-item-info">
                    <strong>{item.name}</strong>
                    <span>{rupees(item.price)}</span>
                  </div>
                  <div className="cart-item-actions">
                    <button onClick={() => changeQty(item.id, -1)}>−</button>
                    <span>{item.qty}</span>
                    <button onClick={() => changeQty(item.id, 1)}>+</button>
                    <button className="remove" onClick={() => removeFromCart(item.id)}>🗑</button>
                  </div>
                </li>
              ))}
            </ul>

            <div className="cart-footer">
              <div className="cart-total">
                <span>Total</span>
                <strong>{rupees(total)}</strong>
              </div>
              <button className="checkout-btn" disabled>Checkout (coming in Stage 5)</button>
              <button className="clear-btn" onClick={clearCart}>Clear cart</button>
            </div>
          </>
        )}
      </aside>
    </div>
  );
}