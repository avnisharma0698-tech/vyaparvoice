"""Vyapar Voice - Flask backend.
 
Serves the single-page UI and a JSON API that executes voice/typed commands
and returns business data (sales, inventory, orders, reminders, reports).
"""
from datetime import datetime, date
 
from flask import Flask, jsonify, request, render_template
 
import db
from nlp import parse_command
 
app = Flask(__name__)
db.init_db()
 
 
# ------------------------------------------------------------------ helpers
 
def _today() -> str:
return date.today().isoformat()
 
 
def execute(parsed: dict) -> dict:
"""Run a parsed intent against the database, returning reply + data."""
intent = parsed["intent"]
p = parsed.get("params", {})
conn = db.connect()
 
try:
if intent == "add_inventory":
item = p["item"].lower()
row = conn.execute("SELECT * FROM inventory WHERE item=?", (item,)).fetchone()
if row:
conn.execute(
"UPDATE inventory SET quantity=quantity+?, unit=?, updated_at=? WHERE item=?",
(p["quantity"], p["unit"], db.now(), item),
)
else:
conn.execute(
"INSERT INTO inventory (item, quantity, unit, price, updated_at) VALUES (?,?,?,?,?)",
(item, p["quantity"], p["unit"], 0, db.now()),
)
conn.commit()
 
elif intent == "add_sale":
conn.execute(
"INSERT INTO sales (item, quantity, unit, amount, customer, created_at) VALUES (?,?,?,?,?,?)",
(p["item"], p["quantity"], p["unit"], p["amount"], p.get("customer"), db.now()),
)
# reduce stock if the item exists
row = conn.execute("SELECT * FROM inventory WHERE item=?", (p["item"],)).fetchone()
if row:
conn.execute("UPDATE inventory SET quantity=MAX(quantity-?,0), updated_at=? WHERE item=?",
(p["quantity"], db.now(), p["item"]))
if p.get("customer"):
conn.execute("INSERT OR IGNORE INTO customers (name, created_at) VALUES (?,?)",
(p["customer"], db.now()))
conn.commit()
 
elif intent == "add_purchase":
conn.execute(
"INSERT INTO purchases (item, quantity, unit, amount, supplier, created_at) VALUES (?,?,?,?,?,?)",
(p["item"], p["quantity"], p["unit"], p["amount"], p.get("supplier"), db.now()),
)
row = conn.execute("SELECT * FROM inventory WHERE item=?", (p["item"],)).fetchone()
if row:
conn.execute("UPDATE inventory SET quantity=quantity+?, updated_at=? WHERE item=?",
(p["quantity"], db.now(), p["item"]))
else:
conn.execute(
"INSERT INTO inventory (item, quantity, unit, price, updated_at) VALUES (?,?,?,?,?)",
(p["item"], p["quantity"], p["unit"], 0, db.now()),
)
conn.commit()
 
elif intent == "add_expense":
conn.execute("INSERT INTO expenses (description, amount, created_at) VALUES (?,?,?)",
(p["description"], p["amount"], db.now()))
conn.commit()
 
elif intent == "add_customer":
conn.execute("INSERT OR IGNORE INTO customers (name, phone, created_at) VALUES (?,?,?)",
(p["name"], p.get("phone"), db.now()))
if p.get("phone"):
conn.execute("UPDATE customers SET phone=? WHERE name=?", (p["phone"], p["name"]))
conn.commit()
 
elif intent == "add_order":
conn.execute(
"INSERT INTO orders (customer, item, quantity, amount, status, created_at) VALUES (?,?,?,?,?,?)",
(p.get("customer"), p["item"], p["quantity"], p.get("amount", 0), "new", db.now()),
)
conn.commit()
 
elif intent == "add_reminder":
conn.execute("INSERT INTO reminders (text, due_date, status, created_at) VALUES (?,?,?,?)",
(p["text"], p.get("due_date") or _today(), "pending", db.now()))
conn.commit()
finally:
conn.close()
 
return {"ok": True, "intent": intent, "reply": parsed["reply"],
"data": _data_for(intent)}
 
 
def _data_for(intent: str) -> dict:
"""Bundle the fresh data the UI should re-render after an action."""
conn = db.connect()
try:
out = {}
if intent in ("show_inventory", "add_inventory", "add_sale", "add_purchase"):
out["inventory"] = db.rows_to_dicts(
conn.execute("SELECT * FROM inventory ORDER BY item").fetchall())
if intent in ("show_sales", "add_sale", "report"):
today = _today()
out["sales"] = db.rows_to_dicts(
conn.execute("SELECT * FROM sales WHERE date(created_at)=? ORDER BY id DESC", (today,)).fetchall())
out["today_total"] = conn.execute(
"SELECT COALESCE(SUM(amount),0) v FROM sales WHERE date(created_at)=?", (today,)).fetchone()["v"]
if intent in ("show_orders", "add_order"):
out["orders"] = db.rows_to_dicts(
conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall())
if intent in ("show_reminders", "add_reminder"):
out["reminders"] = db.rows_to_dicts(
conn.execute("SELECT * FROM reminders ORDER BY (status='pending') DESC, id DESC").fetchall())
if intent in ("report", "add_sale", "add_expense", "add_purchase"):
out["stats"] = db.dashboard_stats()
return out
finally:
conn.close()
 
 
# ------------------------------------------------------------------ routes
 
@app.route("/")
def index():
return render_template("index.html")
 
 
@app.route("/api/command", methods=["POST"])
def api_command():
text = (request.get_json(silent=True) or {}).get("text", "")
parsed = parse_command(text)
result = execute(parsed)
result["transcript"] = text
result["stats"] = db.dashboard_stats()
return jsonify(result)
 
 
@app.route("/api/dashboard")
def api_dashboard():
return jsonify(db.dashboard_stats())
 
 
@app.route("/api/notifications")
def api_notifications():
"""New customer orders + due/pending reminders (for the bell + toasts)."""
conn = db.connect()
try:
orders = db.rows_to_dicts(conn.execute(
"SELECT * FROM orders WHERE status='new' ORDER BY id DESC").fetchall())
today = _today()
reminders = db.rows_to_dicts(conn.execute(
"SELECT * FROM reminders WHERE status='pending' AND due_date<=? ORDER BY due_date", (today,)).fetchall())
finally:
conn.close()
return jsonify({"orders": orders, "reminders": reminders,
"count": len(orders) + len(reminders)})
 
 
@app.route("/api/orders", methods=["GET", "POST"])
def api_orders():
conn = db.connect()
try:
if request.method == "POST":
b = request.get_json(silent=True) or {}
conn.execute(
"INSERT INTO orders (customer, item, quantity, amount, status, created_at) VALUES (?,?,?,?,?,?)",
(b.get("customer", "Walk-in"), b.get("item", "goods"), b.get("quantity", 1),
b.get("amount", 0), "new", db.now()))
conn.commit()
orders = db.rows_to_dicts(conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall())
finally:
conn.close()
return jsonify(orders)
 
 
@app.route("/api/orders/<int:oid>/seen", methods=["POST"])
def api_order_seen(oid):
conn = db.connect()
conn.execute("UPDATE orders SET status='delivered' WHERE id=?", (oid,))
conn.commit()
conn.close()
return jsonify({"ok": True})
 
 
@app.route("/api/reminders/<int:rid>/done", methods=["POST"])
def api_reminder_done(rid):
conn = db.connect()
conn.execute("UPDATE reminders SET status='done' WHERE id=?", (rid,))
conn.commit()
conn.close()
return jsonify({"ok": True})
 
 
@app.route("/api/inventory")
def api_inventory():
conn = db.connect()
data = db.rows_to_dicts(conn.execute("SELECT * FROM inventory ORDER BY item").fetchall())
conn.close()
return jsonify(data)
 
 
@app.route("/api/sales")
def api_sales():
conn = db.connect()
data = db.rows_to_dicts(conn.execute("SELECT * FROM sales ORDER BY id DESC LIMIT 50").fetchall())
conn.close()
return jsonify(data)
 
 
@app.route("/api/customers")
def api_customers():
conn = db.connect()
data = db.rows_to_dicts(conn.execute("SELECT * FROM customers ORDER BY name").fetchall())
conn.close()
return jsonify(data)
 
 
@app.route("/api/reminders")
def api_reminders():
conn = db.connect()
data = db.rows_to_dicts(conn.execute(
"SELECT * FROM reminders ORDER BY (status='pending') DESC, id DESC").fetchall())
conn.close()
return jsonify(data)
 
 
if __name__ == "__main__":
app.run(host="0.0.0.0", port=5050, debug=False)
