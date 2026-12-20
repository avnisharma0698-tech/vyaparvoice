/* Vyapar Voice - frontend logic
* Handles speech-to-text (Web Speech API), text-to-speech replies,
* sending commands to the backend, rendering business data, and
* surfacing order + reminder notifications.
*/
const $ = (id) => document.getElementById(id);
const money = (n) => "\u20B9" + Number(n || 0).toLocaleString("en-IN");
 
/* --------------------------------------------------------------- chat */
function addBubble(role, text) {
const chat = $("chat");
const el = document.createElement("div");
el.className = "bubble " + role;
el.textContent = text;
chat.appendChild(el);
chat.scrollTop = chat.scrollHeight;
}
 
function speak(text) {
if (!("speechSynthesis" in window)) return;
const u = new SpeechSynthesisUtterance(text);
u.lang = "en-IN";
u.rate = 1.0;
window.speechSynthesis.cancel();
window.speechSynthesis.speak(u);
}
 
/* --------------------------------------------------------------- stats */
function renderStats(s) {
if (!s) return;
$("statSales").textContent = money(s.today_sales);
$("statSalesCount").textContent = s.today_sale_count + " bills";
$("statItems").textContent = s.inventory_items;
$("statUnits").textContent = Number(s.stock_units) + " units";
$("statReminders").textContent = s.pending_reminders;
$("statOrders").textContent = s.new_orders;
$("statCustomers").textContent = s.customers;
$("statExpenses").textContent = money(s.today_expenses);
}
 
/* --------------------------------------------------------------- table */
const COLUMNS = {
inventory: [
["item", "Item"], ["quantity", "Quantity"], ["unit", "Unit"],
["price", "Price (\u20B9)"], ["updated_at", "Updated"],
],
sales: [
["item", "Item"], ["quantity", "Qty"], ["unit", "Unit"],
["amount", "Amount (\u20B9)"], ["customer", "Customer"], ["created_at", "Time"],
],
orders: [
["customer", "Customer"], ["item", "Item"], ["quantity", "Qty"],
["amount", "Amount (\u20B9)"], ["status", "Status"], ["created_at", "Time"], ["_action", ""],
],
reminders: [
["text", "Task"], ["due_date", "Due"], ["status", "Status"], ["_action", ""],
],
customers: [
["name", "Name"], ["phone", "Phone"], ["balance", "Balance (\u20B9)"],
],
};
 
let activeTab = "inventory";
 
async function loadTab(tab) {
activeTab = tab;
document.querySelectorAll(".tab").forEach(t =>
t.classList.toggle("active", t.dataset.tab === tab));
 
const rows = await fetch("/api/" + tab).then(r => r.json());
const cols = COLUMNS[tab];
 
$("dataHead").innerHTML = "<tr>" + cols.map(c => `<th>${c[1]}</th>`).join("") + "</tr>";
 
if (!rows.length) {
$("dataBody").innerHTML = `<tr><td class="empty" colspan="${cols.length}">No records yet.</td></tr>`;
return;
}
 
$("dataBody").innerHTML = rows.map(row => {
const tds = cols.map(([key]) => {
if (key === "_action") return "<td>" + actionButton(tab, row) + "</td>";
let val = row[key];
if (key === "created_at" && val) val = String(val).replace("T", " ").slice(5, 16);
if (key === "status" && val) return `<td><span class="pill ${val}">${val}</span></td>`;
if (val === null || val === undefined) val = "-";
return `<td>${val}</td>`;
}).join("");
return `<tr>${tds}</tr>`;
}).join("");
}
 
function actionButton(tab, row) {
if (tab === "orders" && row.status === "new")
return `<button class="mini" onclick="markDelivered(${row.id})">Mark delivered</button>`;
if (tab === "reminders" && row.status === "pending")
return `<button class="mini" onclick="markDone(${row.id})">Done</button>`;
return "";
}
 
async function markDelivered(id) {
await fetch(`/api/orders/${id}/seen`, { method: "POST" });
await refresh();
}
async function markDone(id) {
await fetch(`/api/reminders/${id}/done`, { method: "POST" });
await refresh();
}
 
/* --------------------------------------------------------------- commands */
async function sendCommand(text) {
if (!text || !text.trim()) return;
addBubble("user", text);
$("cmdInput").value = "";
 
const res = await fetch("/api/command", {
method: "POST",
headers: { "Content-Type": "application/json" },
body: JSON.stringify({ text }),
}).then(r => r.json());
 
addBubble("bot", res.reply);
speak(res.reply);
renderStats(res.stats);
 
// If the command queried/updated a specific domain, jump to that tab.
const tabFor = {
show_inventory: "inventory", add_inventory: "inventory",
show_sales: "sales", add_sale: "sales",
show_orders: "orders", add_order: "orders",
show_reminders: "reminders", add_reminder: "reminders",
add_customer: "customers",
}[res.intent];
if (tabFor) await loadTab(tabFor);
await checkNotifications();
}
 
/* --------------------------------------------------------------- notifications */
const seenOrders = new Set();
const seenReminders = new Set();
let booted = false;
 
function toast(kind, title, body) {
const el = document.createElement("div");
el.className = "toast " + kind;
el.innerHTML = `<strong>${title}</strong>${body}`;
$("toasts").appendChild(el);
setTimeout(() => el.remove(), 6000);
}
 
async function checkNotifications(force) {
const n = await fetch("/api/notifications").then(r => r.json());
$("notifBadge").textContent = n.count;
$("notifBadge").style.display = n.count ? "block" : "none";
 
n.orders.forEach(o => {
if (!seenOrders.has(o.id)) {
seenOrders.add(o.id);
if (booted || force) toast("order", "New Order Received",
`${o.quantity} ${o.item} from ${o.customer || "Walk-in"} — ${money(o.amount)}`);
}
});
n.reminders.forEach(r => {
if (!seenReminders.has(r.id)) {
seenReminders.add(r.id);
if (booted || force) toast("reminder", "Reminder", `${r.text} (due ${r.due_date})`);
}
});
booted = true;
}
 
/* --------------------------------------------------------------- voice */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
let recog = null, listening = false;
 
function setListening(on) {
listening = on;
$("micBtn").classList.toggle("listening", on);
$("micStatus").textContent = on ? "Listening... speak now" : "Tap to speak";
}
 
if (SR) {
recog = new SR();
recog.lang = "en-IN";
recog.interimResults = false;
recog.continuous = false;
recog.onresult = (e) => sendCommand(e.results[0][0].transcript);
recog.onerror = (e) => { setListening(false); $("micStatus").textContent = "Mic error: " + e.error; };
recog.onend = () => setListening(false);
}
 
$("micBtn").addEventListener("click", () => {
if (!recog) {
addBubble("bot", "Voice input isn't supported in this browser. Please type your command below.");
return;
}
if (listening) { recog.stop(); return; }
try { recog.start(); setListening(true); } catch (_) {}
});
 
/* --------------------------------------------------------------- wiring */
$("cmdForm").addEventListener("submit", (e) => {
e.preventDefault();
sendCommand($("cmdInput").value);
});
 
document.querySelectorAll(".tab").forEach(t =>
t.addEventListener("click", () => loadTab(t.dataset.tab)));
 
document.querySelectorAll(".chip").forEach(c =>
c.addEventListener("click", () => sendCommand(c.dataset.cmd)));
 
$("notifBtn").addEventListener("click", () => checkNotifications(true));
 
$("simulateBtn").addEventListener("click", async () => {
const demo = [
{ customer: "Ramesh", item: "rice", quantity: 10, amount: 600 },
{ customer: "Sita", item: "cooking oil", quantity: 2, amount: 280 },
{ customer: "Arun", item: "sugar", quantity: 5, amount: 225 },
{ customer: "Meena", item: "tea powder", quantity: 1, amount: 320 },
][Math.floor(Math.random() * 4)];
await fetch("/api/orders", {
method: "POST", headers: { "Content-Type": "application/json" },
body: JSON.stringify(demo),
});
await checkNotifications(true);
await refresh();
await loadTab("orders");
});
 
async function refresh() {
renderStats(await fetch("/api/dashboard").then(r => r.json()));
await loadTab(activeTab);
}
 
/* --------------------------------------------------------------- boot */
(async function init() {
await refresh();
await checkNotifications();
setInterval(() => checkNotifications(), 10000);
})();
