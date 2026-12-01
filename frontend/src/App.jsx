import React, { useEffect, useState } from "react";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "./api";

const rupee = (value) => `₹${Number(value || 0).toFixed(2)}`;

function Layout({ children, user, setUser }) {
  const navigate = useNavigate();
  function logout() {
    localStorage.removeItem("commerce_token");
    setUser(null);
    navigate("/login");
  }
  return (
    <div>
      <header className="nav">
        <Link className="brand" to="/">CommerceMind <b>AI</b></Link>
        <nav>
          <Link to="/">Shop</Link>
          <Link to="/orders">Orders</Link>
          <Link to="/payments">Payments</Link>
          <Link to="/assistant">Assistant</Link>
        </nav>
        <div className="nav-actions">
          <Link to="/cart" className="icon-link">Cart</Link>
          {user ? <button onClick={logout}>Logout</button> : <Link to="/login">Login</Link>}
        </div>
      </header>
      <main>{children}</main>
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

function Shop() {
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  useEffect(() => {
    api("/api/categories").then(setCategories).catch(() => {});
  }, []);
  useEffect(() => {
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (search) params.set("search", search);
    api(`/api/products?${params}`).then(setProducts).catch(() => {});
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
      <div className="product-grid">
        {products.map(product => (
          <article className="product-card" key={product.id}>
            <Link to={`/products/${product.id}`}><img src={product.image_url} alt={product.name} /></Link>
            <div className="product-info"><p className="category">{product.category?.name}</p><h3>{product.name}</h3><strong>{rupee(product.price)}</strong></div>
            <button onClick={() => add(product.id)}>Add to cart</button>
          </article>
        ))}
      </div>
    </div>
  );
}

function ProductDetail() {
  const [product, setProduct] = useState(null);
  const id = window.location.pathname.split("/").pop();
  useEffect(() => { api(`/api/products/${id}`).then(setProduct).catch(() => {}); }, [id]);
  async function add() {
    await api("/api/cart", { method:"POST", body:JSON.stringify({product_id:product.id, quantity:1}) });
    alert("Added to cart");
  }
  if (!product) return <div className="page">Loading...</div>;
  return <div className="page detail"><img src={product.image_url} alt={product.name} /><div><p className="eyebrow">{product.category?.name}</p><h1>{product.name}</h1><p>{product.description}</p><strong className="price">{rupee(product.price)}</strong><button className="primary" onClick={add}>Add to cart</button></div></div>;
}

function Cart() {
  const [items, setItems] = useState([]);
  const [address, setAddress] = useState("");
  function load() { api("/api/cart").then(setItems).catch(() => {}); }
  useEffect(load, []);
  async function remove(id) { await api(`/api/cart/${id}`, {method:"DELETE"}); load(); }
  async function checkout() {
    if (!address) return alert("Enter a shipping address");
    await api("/api/checkout", { method:"POST", body:JSON.stringify({shipping_address:address}) });
    alert("Order placed");
    load();
  }
  const total = items.reduce((sum, item) => sum + Number(item.product.price) * item.quantity, 0);
  return <div className="page"><h1>Your cart</h1>{items.length === 0 ? <p>Your cart is empty.</p> : <div className="cart-layout"><div>{items.map(item => <article className="cart-row" key={item.id}><img src={item.product.image_url} /><div><h3>{item.product.name}</h3><p>Qty: {item.quantity}</p></div><strong>{rupee(item.product.price * item.quantity)}</strong><button onClick={() => remove(item.id)}>Remove</button></article>)}</div><aside className="summary"><h3>Checkout</h3><textarea placeholder="Shipping address" value={address} onChange={e=>setAddress(e.target.value)} /><p><span>Total</span><strong>{rupee(total)}</strong></p><button className="primary" onClick={checkout}>Place simulated order</button></aside></div>}</div>;
}

function Orders() {
  const [orders, setOrders] = useState([]);
  useEffect(() => { api("/api/orders").then(setOrders).catch(() => {}); }, []);
  return <div className="page"><h1>Order history</h1><div className="table-list">{orders.map(order => <article className="info-card" key={order.id}><div><p className="eyebrow">ORDER #{order.id}</p><h3>{rupee(order.total_amount)}</h3></div><span className={`status ${order.status}`}>{order.status}</span><p>{new Date(order.created_at).toLocaleDateString()}</p></article>)}</div></div>;
}

function Payments() {
  const [payments, setPayments] = useState([]);
  useEffect(() => { api("/api/payments").then(setPayments).catch(() => {}); }, []);
  return <div className="page"><h1>Payment history</h1><div className="table-list">{payments.map(payment => <article className="info-card" key={payment.id}><div><p className="eyebrow">ORDER #{payment.order_id}</p><h3>{rupee(payment.amount)}</h3></div><span className={`status ${payment.status}`}>{payment.status}</span><p>{new Date(payment.created_at).toLocaleDateString()}</p></article>)}</div></div>;
}

function Assistant() {
  const [conversations, setConversations] = useState([]);
  const [active, setActive] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  async function load() { const list = await api("/api/conversations"); setConversations(list); if (!active && list[0]) open(list[0].id); }
  async function open(id) { setActive(id); const data = await api(`/api/conversations/${id}`); setMessages(data.messages || []); }
  async function newChat() { const data = await api("/api/conversations", {method:"POST"}); setActive(data.id); setMessages([]); load(); }
  async function send(text = input) {
    if (!text.trim() || !active) return;
    setMessages(m => [...m, {role:"user", content:text}]); setInput(""); setLoading(true);
    try { const data = await api(`/api/chat/${active}`, {method:"POST", body:JSON.stringify({message:text})}); setMessages(m => [...m, {role:"assistant", content:data.answer}]); }
    catch (error) { setMessages(m => [...m, {role:"assistant", content:error.message}]); }
    setLoading(false);
  }
  useEffect(() => { load(); }, []);
  return <div className="assistant-layout"><aside className="chat-sidebar"><button className="primary" onClick={newChat}>+ New chat</button>{conversations.map(c => <button key={c.id} className={c.id === active ? "chat-link active" : "chat-link"} onClick={()=>open(c.id)}>{c.title}</button>)}</aside><section className="chat-panel"><div className="chat-messages">{messages.length === 0 && <div className="chat-empty"><p className="eyebrow">PERSONAL SHOPPING ASSISTANT</p><h1>How can I help?</h1><div className="suggestions">{["What products did I purchase recently?","How much money have I spent this year?","Where is my latest order?","Which payments failed?"].map(q => <button key={q} onClick={()=>send(q)}>{q}</button>)}</div></div>} {messages.map((m,i)=><div key={i} className={`message ${m.role}`}>{m.content}</div>)}{loading && <div className="message assistant">Thinking...</div>}</div><form className="chat-input" onSubmit={e=>{e.preventDefault(); send();}}><input placeholder="Ask about orders, purchases or payments..." value={input} onChange={e=>setInput(e.target.value)} /><button type="submit">Send</button></form></section></div>;
}

export default function App() {
  const [user, setUser] = useState(null);
  useEffect(() => {
    api("/api/me")
      .then(setUser)
      .catch((error) => {
        if (error.status === 401) localStorage.removeItem("commerce_token");
        setUser(null);
      });
  }, []);
  return (
    <Routes>
      <Route path="/login" element={<Auth mode="login" setUser={setUser} />} />
      <Route path="/register" element={<Auth mode="register" setUser={setUser} />} />
      <Route path="*" element={user ? <Layout user={user} setUser={setUser}><Routes><Route path="/" element={<Shop />} /><Route path="/products/:id" element={<ProductDetail />} /><Route path="/cart" element={<Cart />} /><Route path="/orders" element={<Orders />} /><Route path="/payments" element={<Payments />} /><Route path="/assistant" element={<Assistant />} /></Routes></Layout> : <Navigate to="/login" />} />
    </Routes>
  );
}
