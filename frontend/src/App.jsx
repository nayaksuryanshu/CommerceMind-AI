import React, { useEffect, useRef, useState } from "react";
import { Link, Navigate, Route, Routes, useLocation, useNavigate, useParams } from "react-router-dom";
import { api, token } from "./api";

const rupee = (value) => `₹${Number(value || 0).toFixed(2)}`;
const CHECKOUT_KEY_STORAGE = "commerce_checkout_idempotency_key";

function getCheckoutKey() {
  let key = sessionStorage.getItem(CHECKOUT_KEY_STORAGE);
  if (!key) {
    key = crypto.randomUUID();
    sessionStorage.setItem(CHECKOUT_KEY_STORAGE, key);
  }
  return key;
}

function rotateCheckoutKey() {
  const key = crypto.randomUUID();
  sessionStorage.setItem(CHECKOUT_KEY_STORAGE, key);
  return key;
}

function Layout({ children, user, setUser }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const navigation = [
    { label: "Home", to: "/" },
    { label: "Shop", to: "/#catalog" },
    { label: "Shopping Cart", to: "/cart" },
    { label: "Orders", to: "/orders" },
    { label: "Payments", to: "/payments" },
    { label: "AI Assistant", to: "/assistant" },
    { label: "Profile", to: "/profile" },
  ];
  function isActive(to) {
    if (to === "/") return location.pathname === "/" && location.hash !== "#catalog";
    if (to === "/#catalog") {
      return (location.pathname === "/" && location.hash === "#catalog") || location.pathname.startsWith("/products/");
    }
    if (to === "/orders") return location.pathname === "/orders" || location.pathname.startsWith("/orders/");
    return location.pathname === to;
  }
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname, location.search, location.hash]);
  useEffect(() => {
    if (!menuOpen) return undefined;
    const previousOverflow = document.body.style.overflow;
    function closeOnEscape(event) {
      if (event.key === "Escape") setMenuOpen(false);
    }
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", closeOnEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", closeOnEscape);
    };
  }, [menuOpen]);
  function renderNavigation(className) {
    return navigation.map(({ label, to }) => (
      <Link
        key={label}
        to={to}
        className={`${className}${isActive(to) ? " active" : ""}`}
        aria-current={isActive(to) ? "page" : undefined}
        onClick={() => setMenuOpen(false)}
      >
        {label}
      </Link>
    ));
  }
  function logout() {
    setMenuOpen(false);
    localStorage.removeItem("commerce_token");
    setUser(null);
    navigate("/login");
  }
  return (
    <div>
      <header className="nav">
        <Link className="brand" to="/">CommerceMind <b>AI</b></Link>
        <nav className="desktop-nav" aria-label="Main navigation">
          {renderNavigation("nav-link")}
        </nav>
        <div className="nav-actions">
          <button
            type="button"
            className="menu-toggle"
            aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={menuOpen}
            aria-controls="mobile-navigation"
            onClick={() => setMenuOpen((open) => !open)}
          >
            <span />
            <span />
            <span />
          </button>
          {user && <button className="desktop-logout" onClick={logout}>Logout</button>}
        </div>
        {menuOpen && (
          <>
            <button
              type="button"
              className="nav-backdrop"
              aria-label="Close navigation menu"
              onClick={() => setMenuOpen(false)}
            />
            <nav className="mobile-nav" id="mobile-navigation" aria-label="Mobile navigation">
              {renderNavigation("mobile-nav-link")}
              {user && <button className="mobile-logout" onClick={logout}>Logout</button>}
            </nav>
          </>
        )}
      </header>
      <main>{children}</main>
      {location.pathname !== "/assistant" && location.pathname !== "/cart" && (
        <Link className="assistant-fab" to="/assistant" aria-label="Open AI Assistant">
          <span aria-hidden="true">✦</span> Ask AI
        </Link>
      )}
    </div>
  );
}

function Auth({ mode, setUser }) {
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  async function submit(event) {
    event.preventDefault();
    try {
      const body = await api(`/api/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify(mode === "register" ? form : { email: form.email, password: form.password }),
      });
      localStorage.setItem("commerce_token", body.access_token);
      setUser(await api("/api/me"));
      navigate("/");
    } catch (error) {
      if (error.status === 401) localStorage.removeItem("commerce_token");
      alert(error.message);
    }
  }
  return (
    <div className="auth-shell">
      <form className="auth-card" onSubmit={submit}>
        <p className="eyebrow">COMMERCEMIND AI</p>
        <h1>{mode === "login" ? "Welcome back" : "Create account"}</h1>
        {mode === "register" && <input placeholder="Full name" value={form.name} onChange={e => setForm({...form, name:e.target.value})} required />}
        <input type="email" placeholder="Email address" value={form.email} onChange={e => setForm({...form, email:e.target.value})} required />
        <input type="password" placeholder="Password" value={form.password} onChange={e => setForm({...form, password:e.target.value})} required />
        <button className="primary" type="submit">{mode === "login" ? "Sign in" : "Create account"}</button>
        <Link to={mode === "login" ? "/register" : "/login"}>{mode === "login" ? "Create a new account" : "Already have an account?"}</Link>
      </form>
    </div>
  );
}

function Profile({ user, setUser }) {
  const [form, setForm] = useState({
    name: user.name || "",
    phone: user.phone || "",
    address: user.address || "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    setForm({
      name: user.name || "",
      phone: user.phone || "",
      address: user.address || "",
    });
  }, [user]);
  async function submit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const updatedUser = await api("/api/me", {
        method: "PATCH",
        body: JSON.stringify(form),
      });
      setUser(updatedUser);
      setNotice("Profile saved.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  }
  return (
    <div className="page profile-page">
      <form className="profile-card" onSubmit={submit}>
        <p className="eyebrow">YOUR ACCOUNT</p>
        <h1>Profile</h1>
        <label>
          Name
          <input value={form.name} required onChange={(event) => setForm({ ...form, name: event.target.value })} />
        </label>
        <label>
          Email
          <input value={user.email} readOnly />
        </label>
        <label>
          Phone
          <input value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} />
        </label>
        <label>
          Address
          <textarea value={form.address} onChange={(event) => setForm({ ...form, address: event.target.value })} />
        </label>
        {error && <p role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        <button className="primary" type="submit" disabled={saving}>
          {saving ? "Saving..." : "Save profile"}
        </button>
      </form>
    </div>
  );
}

function Shop() {
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [categoryError, setCategoryError] = useState("");
  useEffect(() => {
    api("/api/categories")
      .then(setCategories)
      .catch((requestError) => setCategoryError(requestError.message));
  }, []);
  useEffect(() => {
    let active = true;
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (search.trim()) params.set("search", search.trim());
    setLoading(true);
    setError("");
    api(`/api/products?${params}`)
      .then((result) => {
        if (active) setProducts(result);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [category, search]);
  async function add(productId) {
    try { await api("/api/cart", { method: "POST", body: JSON.stringify({product_id: productId, quantity: 1}) }); alert("Added to cart"); }
    catch (error) { alert(error.message); }
  }
  return (
    <div className="page">
      <section className="hero">
        <div><p className="eyebrow">SMART SHOPPING</p><h1>Find what fits your life.</h1><p>Curated essentials, with an AI assistant that knows your history.</p></div>
      </section>
      <div className="toolbar">
        <input className="search" placeholder="Search products" value={search} onChange={e => setSearch(e.target.value)} />
        <select value={category} onChange={e => setCategory(e.target.value)}><option value="">All categories</option>{categories.map(c => <option key={c.id}>{c.name}</option>)}</select>
      </div>
      {categoryError && <p role="alert">Could not load categories: {categoryError}</p>}
      <div className="product-grid" id="catalog">
        {products.map(product => (
          <article className="product-card" key={product.id}>
            <Link to={`/products/${product.id}`}><img src={product.image_url} alt={product.name} /></Link>
            <div className="product-info"><p className="category">{product.category?.name}</p>{product.brand && <p>{product.brand}</p>}<h3>{product.name}</h3><strong>{rupee(product.price)}</strong></div>
            <button disabled={product.stock < 1 || product.is_discontinued} onClick={() => add(product.id)}>
              {product.stock < 1 ? "Out of stock" : "Add to cart"}
            </button>
          </article>
        ))}
      </div>
      {error && <p role="alert">{error}</p>}
      {loading && <p>Loading products...</p>}
      {!loading && !error && products.length === 0 && <p>{search.trim() || category ? "No products match your filters." : "The catalog is currently empty. Please try again later."}</p>}
    </div>
  );
}

function ProductDetail() {
  const [product, setProduct] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const { id } = useParams();
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setProduct(null);
    api(`/api/products/${id}`)
      .then((result) => { if (active) setProduct(result); })
      .catch((requestError) => { if (active) setError(requestError.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id]);
  async function add() {
    try {
      await api("/api/cart", { method:"POST", body:JSON.stringify({product_id:product.id, quantity:1}) });
      alert("Added to cart");
    } catch (requestError) {
      setError(requestError.message);
    }
  }
  if (loading) return <div className="page">Loading product...</div>;
  if (error || !product) return <div className="page" role="alert">{error || "Product not found."}</div>;
  return <div className="page detail"><img src={product.image_url} alt={product.name} /><div><p className="eyebrow">{product.category?.name}</p>{product.brand && <p>{product.brand}</p>}<h1>{product.name}</h1><p>{product.description}</p><strong className="price">{rupee(product.price)}</strong><button className="primary" disabled={product.stock < 1 || product.is_discontinued} onClick={add}>{product.stock < 1 ? "Out of stock" : "Add to cart"}</button>{error && <p role="alert">{error}</p>}</div></div>;
}

function Cart() {
  const [items, setItems] = useState([]);
  const [address, setAddress] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [checkoutKey, setCheckoutKey] = useState(getCheckoutKey);
  async function load() {
    try {
      setItems(await api("/api/cart"));
      setError("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => { load(); }, []);
  async function update(item, quantity) {
    setNotice("");
    try {
      await api(`/api/cart/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity }),
      });
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  }
  async function remove(id) {
    setNotice("");
    try {
      await api(`/api/cart/${id}`, {method:"DELETE"});
      await load();
    } catch (requestError) {
      setError(requestError.message);
    }
  }
  async function checkout() {
    if (!address.trim()) return setError("Enter a shipping address.");
    setSubmitting(true);
    setError("");
    try {
      const order = await api("/api/checkout", {
        method: "POST",
        headers: { "Idempotency-Key": checkoutKey },
        body: JSON.stringify({ shipping_address: address, payment_method: "simulated" }),
      });
      setCheckoutKey(rotateCheckoutKey());
      setAddress("");
      await load();
      setNotice(`Order #${order.id} placed with simulated payment.`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }
  const total = items.reduce((sum, item) => sum + Number(item.product.price) * item.quantity, 0);
  if (loading) return <div className="page">Loading cart...</div>;
  return <div className="page"><h1>Your cart</h1>{error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}{items.length === 0 ? <p>Your cart is empty.</p> : <div className="cart-layout"><div>{items.map(item => <article className="cart-row" key={item.id}><img src={item.product.image_url} alt={item.product.name} /><div><h3>{item.product.name}</h3><div className="quantity-control"><button aria-label={`Decrease ${item.product.name} quantity`} disabled={item.quantity <= 1} onClick={() => update(item, item.quantity - 1)}>−</button><span>Qty: {item.quantity}</span><button aria-label={`Increase ${item.product.name} quantity`} disabled={item.quantity >= item.product.stock} onClick={() => update(item, item.quantity + 1)}>+</button></div></div><strong>{rupee(item.product.price * item.quantity)}</strong><button onClick={() => remove(item.id)}>Remove</button></article>)}</div><aside className="summary"><h3>Checkout</h3><textarea placeholder="Shipping address" value={address} onChange={e=>setAddress(e.target.value)} /><p><span>Total</span><strong>{rupee(total)}</strong></p><button className="primary" disabled={submitting} onClick={checkout}>{submitting ? "Processing..." : "Place simulated order"}</button></aside></div>}</div>;
}

function Orders() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => { api("/api/orders").then(setOrders).catch(e => setError(e.message)).finally(() => setLoading(false)); }, []);
  return <div className="page"><h1>Order history</h1>{error && <p role="alert">{error}</p>}{loading ? <p>Loading orders...</p> : orders.length === 0 ? <p>No orders yet.</p> : <div className="table-list">{orders.map(order => <article className="info-card" key={order.id}><div><p className="eyebrow">ORDER #{order.id}</p><h3><Link to={`/orders/${order.id}`}>{rupee(order.total_amount)}</Link></h3></div><span className={`status ${order.status}`}>{order.status}</span><p>{new Date(order.created_at).toLocaleDateString()}</p></article>)}</div>}</div>;
}

function OrderDetail() {
  const { id } = useParams();
  const [order, setOrder] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api(`/api/orders/${id}`).then(setOrder).catch(e => setError(e.message));
  }, [id]);
  if (error) return <div className="page" role="alert">{error}</div>;
  if (!order) return <div className="page">Loading order...</div>;
  return <div className="page"><h1>Order #{order.id}</h1><p>Status: {order.status}</p><p>Placed {new Date(order.created_at).toLocaleString()}</p><p>Shipping address: {order.shipping_address}</p>{order.items.map(item => <article className="info-card" key={item.id}><div><h3>{item.product_name}</h3><p>Quantity: {item.quantity}</p></div><strong>{rupee(item.purchase_price * item.quantity)}</strong></article>)}<h2>Total {rupee(order.total_amount)}</h2><p>Tracking status is the latest status recorded by this store; carrier tracking is not available.</p></div>;
}

function Payments() {
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => { api("/api/payments").then(setPayments).catch(e => setError(e.message)).finally(() => setLoading(false)); }, []);
  return <div className="page"><h1>Payment history</h1>{error && <p role="alert">{error}</p>}{loading ? <p>Loading payments...</p> : payments.length === 0 ? <p>No payments yet.</p> : <div className="table-list">{payments.map(payment => <article className="info-card" key={payment.id}><div><p className="eyebrow">ORDER #{payment.order_id}</p><h3>{rupee(payment.amount)}</h3></div><span className={`status ${payment.status}`}>{payment.status} · {payment.method}</span><p>{new Date(payment.created_at).toLocaleDateString()}</p></article>)}</div>}</div>;
}

function Assistant() {
  const [conversations, setConversations] = useState([]);
  const [active, setActive] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showConversations, setShowConversations] = useState(false);
  const openRequest = useRef(0);
  async function open(id) {
    const requestId = ++openRequest.current;
    setShowConversations(false);
    setActive(id);
    setMessages([]);
    setError("");
    setLoading(false);
    try {
      const data = await api(`/api/conversations/${id}`);
      if (requestId === openRequest.current) setMessages(data.messages || []);
    } catch (requestError) {
      if (requestId === openRequest.current) setError(requestError.message);
    }
  }
  async function newChat() {
    const requestId = ++openRequest.current;
    try {
      const data = await api("/api/conversations", {method:"POST"});
      if (requestId !== openRequest.current) return;
      setConversations(current => [data, ...current]);
      setActive(data.id);
      setMessages([]);
      setError("");
      setLoading(false);
      setShowConversations(false);
    } catch (requestError) {
      setError(requestError.message);
    }
  }
  async function send(text = input) {
    if (!text.trim() || !active) return;
    const conversationId = active;
    const requestId = openRequest.current;
    setMessages(m => [...m, {role:"user", content:text}]); setInput(""); setLoading(true);
    setError("");
    try {
      const data = await api(`/api/chat/${conversationId}`, {method:"POST", body:JSON.stringify({message:text})});
      if (requestId === openRequest.current) setMessages(m => [...m, {role:"assistant", content:data.answer}]);
    } catch (requestError) {
      if (requestId === openRequest.current) setMessages(m => [...m, {role:"assistant", content:requestError.message}]);
    } finally {
      if (requestId === openRequest.current) setLoading(false);
    }
  }
  useEffect(() => {
    let activeRequest = true;
    async function load() {
      try {
        const list = await api("/api/conversations");
        if (!activeRequest) return;
        setConversations(list);
        if (list[0]) {
          await open(list[0].id);
        } else {
          await newChat();
        }
      } catch (requestError) {
        if (activeRequest) setError(requestError.message);
      }
    }
    load();
    return () => { activeRequest = false; };
  }, []);
  return (
    <div className={`assistant-layout${showConversations ? " show-conversations" : ""}`}>
      <aside className="chat-sidebar">
        <div className="chat-sidebar-mobile-heading">
          <strong>Conversations</strong>
          <button type="button" onClick={() => setShowConversations(false)}>Back to chat</button>
        </div>
        <button className="primary" onClick={newChat}>+ New chat</button>
        {conversations.map((conversation) => (
          <button
            key={conversation.id}
            className={conversation.id === active ? "chat-link active" : "chat-link"}
            onClick={() => open(conversation.id)}
          >
            {conversation.title}
          </button>
        ))}
      </aside>
      <section className="chat-panel">
        <div className="assistant-mobile-toolbar">
          <button type="button" onClick={() => setShowConversations(true)}>Chats</button>
          <strong>AI Assistant</strong>
          <button type="button" onClick={newChat}>+ New</button>
        </div>
        <div className="chat-messages">
          {error && <p role="alert">{error}</p>}
          {messages.length === 0 && (
            <div className="chat-empty">
              <p className="eyebrow">PERSONAL SHOPPING ASSISTANT</p>
              <h1>How can I help?</h1>
              <div className="suggestions">
                {["What products did I purchase recently?", "How much money have I spent this year?", "Where is my latest order?", "Which payments failed?"].map((question) => (
                  <button key={question} onClick={() => send(question)}>{question}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((message, index) => (
            <div key={index} className={`message ${message.role}`}>{message.content}</div>
          ))}
          {loading && <div className="message assistant">Thinking...</div>}
        </div>
        <form className="chat-input" onSubmit={(event) => { event.preventDefault(); send(); }}>
          <input
            placeholder="Ask about orders, purchases or payments..."
            aria-label="Message"
            value={input}
            onChange={(event) => setInput(event.target.value)}
          />
          <button type="submit" disabled={loading || !active}>Send</button>
        </form>
      </section>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  useEffect(() => {
    if (!token()) {
      setAuthLoading(false);
      return;
    }
    let active = true;
    api("/api/me")
      .then((profile) => {
        if (active) setUser(profile);
      })
      .catch((error) => {
        if (!active) return;
        if (error.status === 401) localStorage.removeItem("commerce_token");
        setUser(null);
      })
      .finally(() => {
        if (active) setAuthLoading(false);
      });
    return () => { active = false; };
  }, []);
  return (
    <Routes>
      <Route path="/login" element={<Auth mode="login" setUser={setUser} />} />
      <Route path="/register" element={<Auth mode="register" setUser={setUser} />} />
      <Route path="*" element={authLoading ? <div className="page">Checking your session...</div> : user ? <Layout user={user} setUser={setUser}><Routes><Route path="/" element={<Shop />} /><Route path="/products/:id" element={<ProductDetail />} /><Route path="/cart" element={<Cart />} /><Route path="/orders" element={<Orders />} /><Route path="/orders/:id" element={<OrderDetail />} /><Route path="/payments" element={<Payments />} /><Route path="/assistant" element={<Assistant />} /><Route path="/profile" element={<Profile user={user} setUser={setUser} />} /></Routes></Layout> : <Navigate to="/login" />} />
    </Routes>
  );
}
