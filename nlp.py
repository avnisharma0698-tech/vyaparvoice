"""Vyapar Voice - Natural Language Processing engine.
 
Turns a spoken/typed sentence into a structured intent + entities that the
backend can execute, e.g.
 
"Add 5 units of rice to inventory"
-> {"intent": "add_inventory",
"params": {"item": "rice", "quantity": 5, "unit": "units"}}
 
The parser is deliberately rule/keyword based so the prototype works fully
offline. It is isolated behind `parse_command()`, so it can later be swapped
for an LLM / spaCy intent classifier without touching the rest of the app.
"""
import re
from datetime import date, timedelta
 
# --------------------------------------------------------------- vocabulary
 
NUMBER_WORDS = {
"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
"seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
"fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
"hundred": 100, "thousand": 1000,
}
 
UNIT_WORDS = [
"units", "unit", "kgs", "kg", "kilograms", "kilogram", "grams", "gram",
"litres", "litre", "liters", "liter", "pieces", "piece", "pcs", "pc",
"boxes", "box", "packets", "packet", "bottles", "bottle", "dozens",
"dozen", "bags", "bag", "cartons", "carton", "tins", "tin", "quintals",
]
 
MONTHS = {
"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
"july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
"december": 12, "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6,
"jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
 
WEEKDAYS = {
"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
"friday": 4, "saturday": 5, "sunday": 6,
}
 
# words removed when trying to isolate an item name
STOPWORDS = {
"add", "put", "update", "increase", "restock", "record", "new", "sold",
"sell", "sale", "sold", "purchased", "purchase", "bought", "buy", "order",
"ordered", "to", "in", "into", "the", "a", "an", "of", "for", "from",
"inventory", "stock", "shop", "store", "godown", "please", "unit", "units",
"qty", "quantity", "rupees", "rs", "amount", "customer", "supplier",
"my", "and", "today", "yesterday", "tomorrow", "at", "on", "with", "about",
"me", "remind", "reminder", "expense", "expenses", "spent", "paid", "pay",
}
 
DATE_PATTERNS = [
r"day after tomorrow", r"tomorrow", r"today", r"tonight",
r"in\s+\d+\s+days?", r"after\s+\d+\s+days?", r"next\s+week",
r"next\s+month", r"next\s+\w+day",
r"on\s+\d{1,2}(?:st|nd|rd|th)?\s+\w+",
r"\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?",
]
 
 
# --------------------------------------------------------------- utilities
 
def _find_number(text: str):
"""Return (value, text_without_number, raw) - digits first, then words."""
m = re.search(r"\b(\d+(?:\.\d+)?)\b", text)
if m:
cleaned = (text[:m.start()] + " " + text[m.end():]).strip()
return float(m.group(1)), cleaned, m.group(1)
for word, val in NUMBER_WORDS.items():
m = re.search(r"\b" + word + r"\b", text)
if m:
cleaned = (text[:m.start()] + " " + text[m.end():]).strip()
return float(val), cleaned, word
return None, text, None
 
 
def _find_unit(text: str):
for u in UNIT_WORDS:
m = re.search(r"\b" + re.escape(u) + r"\b", text)
if m:
cleaned = (text[:m.start()] + " " + text[m.end():]).strip()
return u, cleaned
return None, text
 
 
def _clean_item(*chunks) -> str:
words = []
for ch in chunks:
for w in re.split(r"\s+", ch.lower()):
w = w.strip(".,!?")
if w and w not in STOPWORDS and not w.isdigit():
words.append(w)
return " ".join(words).strip()
 
 
def _amount(text: str):
"""Find a money amount like 'for 300', 'rs 500', '300 rupees'."""
for pat in (r"(?:for|rs|rupees|amount|of)\s*(\d+(?:\.\d+)?)",
r"(\d+(?:\.\d+)?)\s*(?:rupees|rs)"):
m = re.search(pat, text)
if m:
return float(m.group(1))
return None
 
 
def parse_date(text: str):
"""Return (iso_date, label, text_without_date_phrase)."""
t = text.lower()
today = date.today()
 
def strip(phrase):
return re.sub(phrase, " ", text, flags=re.IGNORECASE).strip()
 
if "day after tomorrow" in t:
return (today + timedelta(days=2)).isoformat(), "day after tomorrow", strip("day after tomorrow")
if re.search(r"\btomorrow\b", t):
return (today + timedelta(days=1)).isoformat(), "tomorrow", strip(r"\btomorrow\b")
if re.search(r"\btoday\b", t):
return today.isoformat(), "today", strip(r"\btoday\b")
if re.search(r"\btonight\b", t):
return today.isoformat(), "tonight", strip(r"\btonight\b")
 
m = re.search(r"(?:in|after)\s+(\d+)\s+days?", t)
if m:
d = int(m.group(1))
return (today + timedelta(days=d)).isoformat(), f"in {d} days", strip(m.group(0))
 
if re.search(r"\bnext\s+week\b", t):
return (today + timedelta(days=7)).isoformat(), "next week", strip(r"next\s+week")
if re.search(r"\bnext\s+month\b", t):
return (today + timedelta(days=30)).isoformat(), "next month", strip(r"next\s+month")
 
for wd, idx in WEEKDAYS.items():
if re.search(r"\b(?:next\s+)?" + wd + r"\b", t):
delta = (idx - today.weekday()) % 7 or 7
return (today + timedelta(days=delta)).isoformat(), f"next {wd}", strip(r"(?:next\s+)?" + wd)
 
m = re.search(r"on\s+(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)", t)
if m and m.group(2) in MONTHS:
d, mo = int(m.group(1)), MONTHS[m.group(2)]
yr = today.year + (1 if (mo, d) < (today.month, today.day) else 0)
try:
return date(yr, mo, d).isoformat(), m.group(0), strip(re.escape(m.group(0)))
except ValueError:
pass
 
m = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", t)
if m:
d, mo = int(m.group(1)), int(m.group(2))
yr = int(m.group(3)) if m.group(3) else today.year
if yr < 100:
yr += 2000
try:
return date(yr, mo, d).isoformat(), m.group(0), strip(re.escape(m.group(0)))
except ValueError:
pass
 
return None, None, text
 
 
def _has(t: str, *words) -> bool:
return any(re.search(r"\b" + re.escape(w) + r"\b", t) for w in words)
 
 
# --------------------------------------------------------------- parser
 
def parse_command(text: str) -> dict:
"""Parse a sentence into {intent, params, reply}."""
if not text or not text.strip():
return _unknown("")
 
t = text.lower().strip()
due_iso, due_label, text_no_date = parse_date(text)
 
# ---- reminders
if _has(t, "remind", "reminder"):
# Keep the task text intact; only strip the command words and the date.
body = text_no_date
body = re.sub(r"^\s*(please\s+)?(remind me|set a reminder|reminder|remind)\b", "", body, flags=re.IGNORECASE)
body = re.sub(r"^\s*(to|for|about|that)\s+", "", body, flags=re.IGNORECASE)
task = body.strip(" .,!?").strip()
if not task:
task = "your task"
label = due_label or "today"
return {
"intent": "add_reminder",
"params": {"text": task, "due_date": due_iso, "due_label": label},
"reply": f"Okay, I will remind you to {task} {label}.",
}
 
if _has(t, "reminder", "reminders") and _has(t, "show", "list", "my", "what", "view", "pending"):
return {"intent": "show_reminders", "params": {},
"reply": "Here are your reminders."}
 
# ---- customer order notification
if _has(t, "order", "orders"):
if _has(t, "show", "list", "new", "view", "any", "pending") and not _has(t, "from"):
return {"intent": "show_orders", "params": {}, "reply": "Here are your orders."}
if _has(t, "from", "order"):
qty, rest, _ = _find_number(text)
unit, rest = _find_unit(rest)
m = re.search(r"\bfrom\s+([a-z]+)", t)
customer = m.group(1).title() if m else None
if customer:
rest = re.sub(r"\bfrom\s+" + customer.lower() + r"\b", " ", rest, flags=re.IGNORECASE)
item = _clean_item(rest) or "goods"
return {
"intent": "add_order",
"params": {"customer": customer or "Walk-in", "item": item,
"quantity": qty or 1, "unit": unit or "units"},
"reply": f"New order recorded: {qty or 1:g} {unit or 'units'} {item}"
+ (f" from {customer}." if customer else "."),
}
 
# ---- inventory
if _has(t, "inventory", "stock"):
if _has(t, "show", "list", "check", "view", "what", "how", "my"):
return {"intent": "show_inventory", "params": {},
"reply": "Here is your current inventory."}
qty, rest, _ = _find_number(text)
unit, rest = _find_unit(rest)
item = _clean_item(rest)
if item:
return {
"intent": "add_inventory",
"params": {"item": item, "quantity": qty or 1, "unit": unit or "units"},
"reply": f"Added {qty or 1:g} {unit or 'units'} of {item} to inventory.",
}
 
if _has(t, "add", "put", "restock", "update") and _has(t, "to", "in", "into"):
qty, rest, _ = _find_number(text)
unit, rest = _find_unit(rest)
item = _clean_item(rest)
if item and qty is not None:
return {
"intent": "add_inventory",
"params": {"item": item, "quantity": qty, "unit": unit or "units"},
"reply": f"Added {qty:g} {unit or 'units'} of {item} to inventory.",
}
 
# ---- sales
if _has(t, "sale", "sales", "sold", "revenue", "turnover"):
if _has(t, "show", "list", "today", "view", "what", "how", "report", "my"):
if not _has(t, "sold", "sell"):
return {"intent": "show_sales", "params": {},
"reply": "Here are your sales."}
qty, rest, _ = _find_number(re.sub(r"(?:for|rs|rupees|amount)\s*\d+", " ", text))
unit, rest = _find_unit(rest)
amount = _amount(text)
m = re.search(r"\b(?:to|from)\s+([a-z]+)", t)
customer = m.group(1).title() if m else None
if customer:
rest = re.sub(r"\b(?:to|from)\s+" + customer.lower() + r"\b", " ", rest, flags=re.IGNORECASE)
item = _clean_item(rest)
if item:
return {
"intent": "add_sale",
"params": {"item": item, "quantity": qty or 1, "unit": unit or "units",
"amount": amount or 0, "customer": customer},
"reply": f"Recorded sale of {qty or 1:g} {unit or 'units'} {item}"
+ (f" for {amount:g} rupees" if amount else "")
+ (f" to {customer}." if customer else "."),
}
 
# ---- purchases
if _has(t, "purchase", "purchased", "bought", "buy"):
qty, rest, _ = _find_number(re.sub(r"(?:for|rs|rupees|amount)\s*\d+", " ", text))
unit, rest = _find_unit(rest)
amount = _amount(text)
m = re.search(r"\bfrom\s+([a-z]+)", t)
supplier = m.group(1).title() if m else None
if supplier:
rest = re.sub(r"\bfrom\s+" + supplier.lower() + r"\b", " ", rest, flags=re.IGNORECASE)
item = _clean_item(rest)
if item:
return {
"intent": "add_purchase",
"params": {"item": item, "quantity": qty or 1, "unit": unit or "units",
"amount": amount or 0, "supplier": supplier},
"reply": f"Recorded purchase of {qty or 1:g} {unit or 'units'} {item}"
+ (f" for {amount:g} rupees" if amount else "")
+ (f" from {supplier}." if supplier else "."),
}
 
# ---- expenses
if _has(t, "expense", "expenses", "spent", "spend", "paid"):
amount = _amount(t) or _find_number(t)[0]
m = re.search(r"(?:for|on|expense|spent|paid)\s+(.+)", t)
desc = _clean_item(m.group(1)) if m else "expense"
desc = re.sub(r"\b\d+(?:\.\d+)?\b", "", desc).strip() or "expense"
if amount:
return {
"intent": "add_expense",
"params": {"description": desc, "amount": amount},
"reply": f"Recorded expense of {amount:g} rupees for {desc}.",
}
 
# ---- customers
if _has(t, "customer", "client"):
phone = re.search(r"\b(\d{10})\b", text)
body = re.sub(r".*?customer\b", " ", text, flags=re.IGNORECASE)
body = re.sub(r"\b(phone|number|mobile|no)\b.*", " ", body, flags=re.IGNORECASE)
name = _clean_item(body).title()
if name:
return {
"intent": "add_customer",
"params": {"name": name, "phone": phone.group(1) if phone else None},
"reply": f"Customer {name} added" + (f" with phone {phone.group(1)}." if phone else "."),
}
 
# ---- reports
if _has(t, "report", "summary", "profit", "business", "dashboard", "overview"):
return {"intent": "report", "params": {},
"reply": "Here is your business summary."}
 
# ---- greetings / help
if _has(t, "hello", "hi", "hey", "namaste"):
return {"intent": "greeting", "params": {},
"reply": "Namaste! I am Vyapar Voice. Ask me about sales, stock, or set a reminder."}
if _has(t, "help", "what can you do", "commands"):
return {"intent": "help", "params": {}, "reply": HELP_TEXT}
 
return _unknown(text)
 
 
HELP_TEXT = (
"You can say things like: add 5 units of rice to inventory, "
"sold 2 rice for 300, show today's sales, "
"remind me to pay the supplier tomorrow, or show business report."
)
 
 
def _unknown(text: str) -> dict:
return {
"intent": "unknown",
"params": {"text": text},
"reply": "Sorry, I did not understand that. " + HELP_TEXT,
}
