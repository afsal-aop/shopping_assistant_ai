"""
The guided shopping conversation.

Flow: understand message -> update the customer's "need" -> either ask the next
question (with option buttons) or recommend products.
"""
import logging
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

from services import gemini_service, product_service, retrieval_service
from services.enrich_service import enrich_all
from services.gemini_service import ALL_TYPES, DIRECT_REPLY_INTENTS, Understanding

logger = logging.getLogger("techbot.flow")

CATEGORY_LABELS = {
    "laptop": "laptops",
    "phone": "phones",
    "headphones": "headphones",
    "smartwatch": "smartwatches",
    "tablet": "tablets",
    "speaker": "speakers",
    "tv": "TVs",
    "camera": "cameras",
    "accessory": "accessories",
}

HELP_TEXT = (
    "I can help you find laptops, phones, headphones, smartwatches, tablets, speakers, "
    "TVs, cameras and accessories, and answer questions about delivery, returns, "
    "payments and warranty. Try: \"Show me laptops under 50000\"."
)

GREETING_WORDS = {"hi", "hello", "hey", "hii", "hola", "namaste"}
THANKS_WORDS = {"thanks", "thank", "thx"}
BYE_WORDS = {"bye", "goodbye"}
SKIP_WORDS = {"any", "anything", "skip", "whatever", "either"}
SKIP_PHRASES = ("no preference", "doesn't matter", "doesnt matter", "don't care", "dont care", "no limit", "open to")
DETAIL_WORDS = {"which", "compare", "comparison", "better", "best", "cheaper", "battery", "this", "that", "it", "one", "these"}
START_OVER_KEYS = {"start over", "reset", "new search", "restart"}

SLOT_ORDER = ["budget", "brand", "type"]  # the order the bot asks its questions
MAX_RESULTS = 3
ANY_LABELS = {"budget": "No budget limit", "brand": "Any brand", "type": "Any type"}

# Buttons shown after products are recommended. "Compare these" is not listed here
# on purpose: it goes to Gemini like normal typing.
POST_ACTIONS = {
    "change budget": {"ask_slot": "budget"},
    "start over": {"reset": True},
}


# ---------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------
def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def format_price(value) -> str:
    s = str(int(value))
    if len(s) <= 3:
        return f"₹{s}"
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return f"₹{head},{tail}"


def label_of(category: Optional[str]) -> str:
    return CATEGORY_LABELS.get(category, "products")


def _nice(x: int) -> int:
    """Round a price UP to a friendly number (1899 -> 2000)."""
    if x < 1000:
        step = 100
    elif x < 5000:
        step = 500
    elif x < 20000:
        step = 1000
    elif x < 100000:
        step = 5000
    else:
        step = 10000
    return int(-(-x // step) * step)


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def categories_available() -> List[str]:
    present = set(product_service.catalogue_summary().keys())
    return [c for c in CATEGORY_LABELS if c in present]


def category_labels() -> List[str]:
    return [_cap(CATEGORY_LABELS[c]) for c in categories_available()]


def _category_lookup() -> Dict[str, str]:
    return {CATEGORY_LABELS[c].lower(): c for c in categories_available()}


# ---------------------------------------------------------------
# Session (memory of one chat)
# ---------------------------------------------------------------
def new_need() -> dict:
    return {
        "category": None,
        "product_type": None,
        "brands": [],
        "color": None,
        "max_price": None,
        "min_ram_gb": None,
        "keywords": [],
        "sort": None,
    }


def new_session() -> dict:
    return {
        "history": [],
        "need": new_need(),
        "asked": [],          # questions already asked: "budget", "brand", "type"
        "pending": None,      # the question waiting for an answer + its buttons
        "last_shown_ids": [],
    }


def _mark(session: dict, slot: str):
    if slot not in session["asked"]:
        session["asked"].append(slot)


def _clear_slot(session: dict, slot: str):
    need = session["need"]
    if slot == "budget":
        need["max_price"] = None
    elif slot == "brand":
        need["brands"] = []
    elif slot == "type":
        need["product_type"] = None


def _shown_products(session: dict) -> List[dict]:
    items = (product_service.get_product(i) for i in session["last_shown_ids"])
    return [p for p in items if p]


def set_category(session: dict, category: str):
    need = session["need"]
    if need["category"] and need["category"] != category:
        session["need"] = need = new_need()  # a different category = a new search
        session["asked"] = []
    need["category"] = category


def merge_understanding(session: dict, u: Understanding):
    """Copy what the customer just said into the remembered 'need'."""
    if u.category:
        set_category(session, u.category)
    need = session["need"]

    if u.max_price is not None:
        need["max_price"] = u.max_price
        _mark(session, "budget")
    if u.brands:
        need["brands"] = u.brands
        _mark(session, "brand")
    if u.product_type:
        need["product_type"] = u.product_type
        _mark(session, "type")
    if u.color:
        need["color"] = u.color
    if u.min_ram_gb:
        need["min_ram_gb"] = u.min_ram_gb
    if u.keywords:
        need["keywords"] = list(dict.fromkeys(need["keywords"] + u.keywords))[:6]
    if u.sort:
        need["sort"] = u.sort
    for slot in u.skip_slots:
        _clear_slot(session, slot)
        _mark(session, slot)


def apply_action(session: dict, action: dict):
    """Apply a tapped button."""
    if "category" in action:
        set_category(session, action["category"])
    need = session["need"]
    if "skip" in action:
        _clear_slot(session, action["skip"])
        _mark(session, action["skip"])
    if "max_price" in action:
        need["max_price"] = action["max_price"]
        _mark(session, "budget")
    if "brands" in action:
        need["brands"] = action["brands"]
        _mark(session, "brand")
    if "product_type" in action:
        need["product_type"] = action["product_type"]
        _mark(session, "type")
    if "ask_slot" in action:
        slot = action["ask_slot"]
        _clear_slot(session, slot)
        if slot in session["asked"]:
            session["asked"].remove(slot)


# ---------------------------------------------------------------
# Question options (buttons) built from the REAL catalogue
# ---------------------------------------------------------------
def options_for(slot: str, need: dict) -> Optional[Tuple[List[str], Dict[str, dict]]]:
    """Returns (button labels, label -> action) or None if the question makes no sense."""
    pool = product_service.search_products(category=need["category"], in_stock_only=True)

    if slot == "budget":
        prices = sorted(p["price"] for p in pool)
        if len(prices) < 2:
            return None
        caps = sorted({_nice(prices[min(len(prices) - 1, int(len(prices) * q))]) for q in (0.25, 0.5, 0.75)})
        labels = [f"Under {format_price(c)}" for c in caps]
        mapping = {lab.lower(): {"max_price": c} for lab, c in zip(labels, caps)}
        labels.append(ANY_LABELS["budget"])
        mapping[ANY_LABELS["budget"].lower()] = {"skip": "budget"}
        return labels, mapping

    if need["max_price"] is not None:
        pool = [p for p in pool if p["price"] <= need["max_price"]]

    if slot == "brand":
        counts = Counter(p["brand"] for p in pool)
        if len(counts) <= 1:
            return None
        top = sorted(counts, key=lambda b: (-counts[b], b))[:5]
        mapping = {b.lower(): {"brands": [b]} for b in top}
        labels = list(top) + [ANY_LABELS["brand"]]
        mapping[ANY_LABELS["brand"].lower()] = {"skip": "brand"}
        return labels, mapping

    if slot == "type":
        if need["brands"]:
            wanted = {_alnum(b) for b in need["brands"]}
            pool = [p for p in pool if _alnum(p["brand"]) in wanted]
        counts = Counter(p["type"].lower() for p in pool if p.get("type"))
        if len(counts) <= 1:
            return None
        top = sorted(counts, key=lambda t: (-counts[t], t))[:6]
        labels = [_cap(t) for t in top]
        mapping = {_cap(t).lower(): {"product_type": t} for t in top}
        labels.append(ANY_LABELS["type"])
        mapping[ANY_LABELS["type"].lower()] = {"skip": "type"}
        return labels, mapping

    return None


def _slot_resolved(slot: str, need: dict, asked: List[str]) -> bool:
    has_value = {
        "budget": need["max_price"] is not None,
        "brand": bool(need["brands"]),
        "type": bool(need["product_type"]),
    }[slot]
    return has_value or slot in asked


def next_step(session: dict, force: bool) -> Tuple[str, Optional[str]]:
    need = session["need"]
    if not need["category"]:
        # "Apple products under 30000" has enough info to search every category
        if need["brands"] and need["max_price"] is not None:
            return "recommend", None
        return "ask", "category"
    if force:
        return "recommend", None
    for slot in SLOT_ORDER:
        if _slot_resolved(slot, need, session["asked"]):
            continue
        if options_for(slot, need) is None:
            _mark(session, slot)  # question not useful for this category
            continue
        return "ask", slot
    return "recommend", None


# ---------------------------------------------------------------
# Building the response
# ---------------------------------------------------------------
def _result(intent, reply, source, products=None, options=None, follow_up=None) -> dict:
    return {
        "intent": intent,
        "reply": reply,
        "products": enrich_all(products or []),
        "options": options or [],
        "follow_up": follow_up,
        "source": source,
    }


def _set_post_options(session: dict, labels: List[str]):
    session["pending"] = {
        "slot": None,
        "labels": labels,
        "options": {l.lower(): POST_ACTIONS[l.lower()] for l in labels if l.lower() in POST_ACTIONS},
    }


def reset_turn(session: dict) -> dict:
    session["need"] = new_need()
    session["asked"] = []
    session["pending"] = None
    session["last_shown_ids"] = []
    return _result("reset", "No problem, let's start fresh! 😊 What are you looking for today?",
                   "buttons", options=category_labels())


def ask_turn(session: dict, slot: str, source: str) -> dict:
    need = session["need"]

    if slot == "category":
        session["pending"] = {"slot": "category", "labels": category_labels(), "options": {}}
        reply = "Sure, I'd love to help! 😊 What kind of product are you looking for?"
        return _result("ask_category", reply, source, options=category_labels())

    first_question = not session["asked"]
    label = label_of(need["category"])
    labels, mapping = options_for(slot, need)
    _mark(session, slot)
    session["pending"] = {"slot": slot, "labels": labels, "options": mapping}

    if slot == "budget":
        opener = f"Sure! I'd be happy to help you find the right {label}. " if first_question else "Got it! "
        reply = f"{opener}What is your budget range?"
    elif slot == "brand":
        examples = [l for l in labels if l != ANY_LABELS["brand"]][:3]
        reply = f"Great! Which brand do you prefer? For example, {', '.join(examples)}, or are you open to any brand?"
    else:
        reply = f"Perfect! One more thing: what type of {label} are you looking for?"
    return _result(f"ask_{slot}", reply, source, options=labels)


# ---------------------------------------------------------------
# Searching and recommending
# ---------------------------------------------------------------
RELAX_STEPS = [set(), {"color"}, {"color", "type"}, {"color", "type", "ram"}, {"color", "type", "ram", "brand"}]


def _search(need: dict, relax: set) -> List[dict]:
    # With a budget: show the best products that fit (closest to the budget first).
    sort = need["sort"] or ("most_expensive" if need["max_price"] is not None else "cheapest")
    results = product_service.search_products(
        category=need["category"],
        max_price=need["max_price"],
        limit=None,
        in_stock_only=True,
        min_ram_gb=None if "ram" in relax else need["min_ram_gb"],
        sort=sort,
        keywords=need["keywords"],
        color=None if "color" in relax else need["color"],
        product_type=None if "type" in relax else need["product_type"],
    )
    if need["brands"] and "brand" not in relax:
        wanted = {_alnum(b) for b in need["brands"]}
        results = [p for p in results if _alnum(p["brand"]) in wanted]
    return results


def find_products(need: dict) -> Tuple[List[dict], List[str]]:
    """Strict search first, then relax color, type, RAM and brand one by one."""
    for relax in RELAX_STEPS:
        found = _search(need, relax)
        if found:
            dropped = []
            if "color" in relax and need["color"]:
                dropped.append(f"the {need['color']} color")
            if "type" in relax and need["product_type"]:
                dropped.append(f"the {need['product_type']} type")
            if "ram" in relax and need["min_ram_gb"]:
                dropped.append(f"{need['min_ram_gb']} GB RAM")
            if "brand" in relax and need["brands"]:
                dropped.append("brand " + " / ".join(need["brands"]))
            return found, dropped
    return [], []


def _pick(results: List[dict], limit: int, brands: List[str]) -> List[dict]:
    """Take the top results. If the customer named several brands, show each brand."""
    if len(brands) < 2:
        return results[:limit]
    picked, seen = [], set()
    for p in results:
        b = _alnum(p["brand"])
        if b not in seen:
            picked.append(p)
            seen.add(b)
        if len(picked) >= limit:
            return picked
    for p in results:
        if p not in picked:
            picked.append(p)
        if len(picked) >= limit:
            break
    return picked


def profile_text(need: dict) -> str:
    parts = [label_of(need["category"]) if need["category"] else "any product"]
    if need["max_price"] is not None:
        parts.append(f"budget up to {format_price(need['max_price'])}")
    if need["brands"]:
        parts.append("brand: " + " or ".join(need["brands"]))
    if need["product_type"]:
        parts.append(f"type: {need['product_type']}")
    if need["color"]:
        parts.append(f"color: {need['color']}")
    if need["min_ram_gb"]:
        parts.append(f"at least {need['min_ram_gb']} GB RAM")
    if need["keywords"]:
        parts.append("wants: " + ", ".join(need["keywords"]))
    return "; ".join(parts)


def write_reply_or_default(text, products, mode, profile, default, source) -> str:
    """Ask Gemini to explain the products. If that fails, use a plain sentence."""
    if source == "rules" or not gemini_service.is_configured():
        return default
    try:
        return gemini_service.write_product_reply(text, products, mode, profile)
    except Exception as e:
        logger.warning("Gemini explain step failed (%s: %s)", type(e).__name__, e)
        return default


def _join(items: List[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def recommend_turn(session: dict, text: str, source: str) -> dict:
    need = session["need"]
    profile = profile_text(need)
    found, dropped = find_products(need)
    explicit_sort = need["sort"] in ("cheapest", "most_expensive")
    products = _pick(found, 1 if explicit_sort else MAX_RESULTS, need["brands"])
    need["sort"] = None  # "cheapest" only applies to this one answer

    if not products:
        labels = (["Change budget"] if need["max_price"] is not None else []) + ["Start over"]
        _set_post_options(session, labels)
        reply = (
            f"Sorry, I couldn't find any in-stock products for: {profile}. "
            "Would you like to change your budget or start a new search?"
        )
        return _result("product_search", reply, source, options=labels)

    session["last_shown_ids"] = [p["id"] for p in products]
    default = "Based on your preferences, I've found some great options for you! ✨"
    reply = write_reply_or_default(text, products, "search", profile, default, source)
    if dropped:
        reply = f"I couldn't find an exact match for {_join(dropped)}, so here are the closest options. " + reply

    labels = (["Compare these"] if len(products) > 1 else []) + ["Change budget", "Start over"]
    _set_post_options(session, labels)
    follow_up = (
        "Would you like to know more about any of these products or add one to your cart?"
        if len(products) > 1
        else "Would you like to know more about this product or add it to your cart?"
    )
    return _result("product_search", reply, source, products=products, options=labels, follow_up=follow_up)


def detail_turn(u: Understanding, text: str, session: dict, source: str) -> dict:
    shown = _shown_products(session)
    if not shown:
        return _result("clarify", "I haven't shown you any products yet. What are you looking for?",
                       source, options=category_labels())
    # Only allow ids that were really shown. Never trust AI-made ids.
    wanted = [p for p in shown if p["id"] in u.product_ids] or shown
    profile = profile_text(session["need"])
    default = "Here are the details of the products you asked about:"
    reply = write_reply_or_default(text, wanted, "detail", profile, default, source)
    labels = ["Change budget", "Start over"]
    _set_post_options(session, labels)
    return _result("product_detail", reply, source, products=wanted, options=labels)


def direct_turn(session: dict, intent: str, reply: str, source: str) -> dict:
    """Greeting / thanks / FAQ / general: answer, and keep the open question's buttons."""
    pending = session.get("pending")
    if pending and pending.get("labels"):
        options = pending["labels"]
    elif not session["need"]["category"]:
        options = category_labels()
    else:
        options = []
    return _result(intent, reply, source, options=options)


def advance(session: dict, text: str, source: str, force: bool = False) -> dict:
    step, slot = next_step(session, force)
    if step == "ask":
        return ask_turn(session, slot, source)
    return recommend_turn(session, text, source)


# ---------------------------------------------------------------
# PLAN B: understand a message with simple rules (when Gemini fails)
# ---------------------------------------------------------------
_NUMBER = re.compile(r"(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)\s*(k|thousand|lakhs?)?", re.IGNORECASE)


def loose_budget(text: str) -> Optional[int]:
    """'around 2000', '2k', '₹2,000' -> number"""
    for m in _NUMBER.finditer(text):
        try:
            value = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = (m.group(2) or "").lower()
        if unit in ("k", "thousand"):
            value *= 1000
        elif unit.startswith("lakh"):
            value *= 100000
        if value >= 100:
            return int(value)
    return None


def detect_brands(text: str) -> List[str]:
    found = []
    for brand in sorted({p["brand"] for p in product_service.PRODUCTS}):
        name = re.escape(brand.lower()).replace(r"\-", r"[\s-]?")
        # (?!...) stops "noise cancelling" from being read as the brand "Noise"
        pattern = rf"(?<![a-z0-9]){name}(?![a-z0-9])(?!\s*(?:cancel|reduc|isolat))"
        if re.search(pattern, text):
            found.append(brand)
    return found


def _detect_type(text: str) -> Optional[str]:
    for t in sorted(ALL_TYPES, key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(t)}(?![a-z])", text):
            return t
    return None


def understand_rules(text: str, session: dict) -> Understanding:
    lowered = text.lower()
    tokens = product_service.tokenize(lowered)
    pending_slot = (session.get("pending") or {}).get("slot")
    shown = _shown_products(session)

    category = product_service.detect_category(lowered)
    brands = detect_brands(lowered)
    color = product_service.detect_color(lowered)
    max_price = product_service.parse_budget(lowered)
    if max_price is None and pending_slot == "budget":
        max_price = loose_budget(lowered)
    product_type = _detect_type(lowered)

    if not category and not brands:
        if len(tokens) <= 3 and tokens & GREETING_WORDS:
            return Understanding(intent="greeting", reply="Hello! 👋 Welcome to TechStore. What are you looking for today?").clean()
        if tokens & THANKS_WORDS:
            return Understanding(intent="thanks", reply="You're welcome! Anything else I can help with?").clean()
        if tokens & BYE_WORDS:
            return Understanding(intent="bye", reply="Goodbye! Happy shopping! 😊").clean()

    faq = retrieval_service.find_faq(lowered)
    if faq:
        return Understanding(intent="faq", reply=faq["answer"]).clean()

    has_filters = bool(category or brands or max_price is not None or product_type or color)
    skip = []
    if pending_slot in SLOT_ORDER and not has_filters and (
        tokens & SKIP_WORDS or any(p in lowered for p in SKIP_PHRASES)
    ):
        skip = [pending_slot]

    if shown and not category and max_price is None and not skip and tokens & DETAIL_WORDS:
        ids = [p["id"] for p in shown if p["brand"] in brands] if brands else []
        return Understanding(intent="product_detail", product_ids=ids or [p["id"] for p in shown]).clean()

    if has_filters or skip:
        return Understanding(
            intent="product_search",
            category=category,
            product_type=product_type,
            brands=brands,
            color=color,
            max_price=max_price,
            skip_slots=skip,
            sort="cheapest" if "cheapest" in tokens else None,
        ).clean()

    return Understanding(intent="general", reply="I'm not sure I understood that. " + HELP_TEXT).clean()


# ---------------------------------------------------------------
# PLAN A: Gemini understands the message (falls back to Plan B)
# ---------------------------------------------------------------
def understand_message(text: str, session: dict) -> Tuple[Understanding, str]:
    if gemini_service.is_configured():
        try:
            u = gemini_service.understand(
                message=text,
                history=session["history"][-6:],
                need=session["need"],
                pending_slot=(session.get("pending") or {}).get("slot"),
                shown_products=_shown_products(session),
                faqs=retrieval_service.FAQS,
            )
            print(f"[gemini] understood: {u.model_dump()}")
            return u, "gemini"
        except Exception as e:
            logger.warning("Gemini failed (%s: %s). Using rule-based fallback.", type(e).__name__, e)
    return understand_rules(text, session), "rules"


def process_understanding(u: Understanding, text: str, session: dict, source: str) -> dict:
    has_filters = bool(u.max_price or u.brands or u.product_type or u.skip_slots or u.category or u.color)
    # A short answer like "around 2000" must never be treated as small talk
    if u.intent == "general" and has_filters:
        u.intent = "product_search"

    if u.intent in DIRECT_REPLY_INTENTS:
        return direct_turn(session, u.intent, u.reply or HELP_TEXT, source)
    if u.intent == "reset":
        return reset_turn(session)
    if u.intent == "product_detail":
        return detail_turn(u, text, session, source)

    merge_understanding(session, u)
    return advance(session, text, source, force=u.wants_results_now)


# ---------------------------------------------------------------
# The one function chat.py calls
# ---------------------------------------------------------------
def handle_turn(text: str, session: dict) -> dict:
    key = _norm(text)
    pending = session.get("pending") or {}

    # 1) Tapped buttons (and exact button texts) are handled without any AI call
    action = (pending.get("options") or {}).get(key)
    if action is None and key in START_OVER_KEYS:
        action = {"reset": True}
    if action is None and key in _category_lookup():
        action = {"category": _category_lookup()[key]}

    if action is not None:
        if action.get("reset"):
            return reset_turn(session)
        apply_action(session, action)
        return advance(session, text, "buttons")

    # 2) Everything typed freely goes through Gemini (or the rules)
    u, source = understand_message(text, session)
    return process_understanding(u, text, session, source)
