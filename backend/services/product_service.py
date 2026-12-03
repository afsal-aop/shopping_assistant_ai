import json
import re
from pathlib import Path
from typing import Dict, List, Optional

# services -> backend -> project root
BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"


def _load_json(filename: str):
    with open(DATA_DIR / filename, "r", encoding="utf-8") as f:
        return json.load(f)


# Loaded once when the server starts. In Stage 3 this becomes SQLite.
PRODUCTS: List[dict] = _load_json("products.json")

# The order matters a little: the first category whose word appears wins.
CATEGORY_KEYWORDS = {
    "laptop": ["laptop", "laptops", "notebook", "notebooks"],
    "phone": ["phone", "phones", "mobile", "mobiles", "smartphone", "smartphones", "iphone"],
    "headphones": ["headphone", "headphones", "earphone", "earphones", "earbuds", "earbud", "headset", "neckband"],
    "smartwatch": ["smartwatch", "smartwatches", "watch", "watches", "fitnessband"],
    "tablet": ["tablet", "tablets", "ipad", "ipads"],
    "speaker": ["speaker", "speakers", "soundbar", "soundbars"],
    "tv": ["tv", "tvs", "television", "televisions"],
    "camera": ["camera", "cameras", "dslr", "mirrorless", "gopro"],
    "accessory": [
        "accessory", "accessories", "powerbank", "bank", "charger", "chargers",
        "mouse", "keyboard", "keyboards", "webcam", "backpack", "ssd", "case",
    ],
}

# Basic color words the chatbot understands. "gray" and "grey" are treated the same.
COLOR_WORDS = [
    "black", "white", "silver", "grey", "gray", "blue", "red", "green",
    "pink", "gold", "purple", "yellow", "orange", "cream", "navy",
]

# Understands: "under 50000", "below ₹50,000", "up to 30k", "max 1 lakh", "budget 20000"
BUDGET_PATTERN = re.compile(
    r"(?:under|below|less than|within|upto|up to|max|maximum|budget(?: of| is)?)"
    r"\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\s*(k|thousand|lakh|lakhs)?",
    re.IGNORECASE,
)


def tokenize(text: str) -> set:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _norm_color(text: str) -> str:
    return text.lower().replace("gray", "grey")


def detect_category(text: str) -> Optional[str]:
    tokens = tokenize(text)
    for category, words in CATEGORY_KEYWORDS.items():
        if tokens & set(words):
            return category
    return None


def detect_brand(text: str) -> Optional[str]:
    """Finds a brand name written anywhere in the text (also multi-word brands)."""
    lowered = text.lower()
    brands = sorted({p["brand"] for p in PRODUCTS}, key=len, reverse=True)
    for brand in brands:
        if re.search(r"\b" + re.escape(brand.lower()) + r"\b", lowered):
            return brand
    return None


def detect_color(text: str) -> Optional[str]:
    tokens = tokenize(text)
    for color in COLOR_WORDS:
        if color in tokens:
            return _norm_color(color)
    return None


def parse_budget(text: str) -> Optional[int]:
    match = BUDGET_PATTERN.search(text)
    if not match:
        return None
    try:
        value = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    unit = (match.group(2) or "").lower()
    if unit in ("k", "thousand"):
        value *= 1000
    elif unit in ("lakh", "lakhs"):
        value *= 100000
    return int(value)


def ram_gb(product: dict) -> int:
    """'16 GB' -> 16. Returns 0 when the product has no RAM spec."""
    match = re.search(r"(\d+)", str(product.get("specs", {}).get("RAM", "")))
    return int(match.group(1)) if match else 0


def _search_text(product: dict) -> str:
    parts = [
        product["name"],
        product["brand"],
        product["category"],
        product.get("type", ""),
        product["description"],
    ]
    parts += [str(v) for v in product.get("specs", {}).values()]
    return " ".join(parts).lower()


def search_products(
    category: Optional[str] = None,
    max_price: Optional[int] = None,
    brand: Optional[str] = None,
    limit: Optional[int] = None,
    in_stock_only: bool = False,
    min_ram_gb: Optional[int] = None,
    sort: str = "cheapest",
    keywords: Optional[List[str]] = None,
    color: Optional[str] = None,
    product_type: Optional[str] = None,
) -> List[dict]:
    wanted_color = _norm_color(color) if color else None
    wanted_type = product_type.lower().strip() if product_type else None

    results = []
    for p in PRODUCTS:
        if category and p["category"] != category:
            continue
        if brand and p["brand"].lower() != brand.lower():
            continue
        if max_price is not None and p["price"] > max_price:
            continue
        if in_stock_only and p["stock"] <= 0:
            continue
        if min_ram_gb is not None and ram_gb(p) < min_ram_gb:
            continue
        if wanted_color and not any(
            wanted_color in _norm_color(c) for c in p.get("colors", [])
        ):
            continue
        if wanted_type and wanted_type not in p.get("type", "").lower():
            continue
        results.append(p)

    # Keywords (like "gaming" or "noise cancelling") don't remove products,
    # they only move better matches to the top.
    words = [k.lower() for k in (keywords or [])]

    def keyword_score(p: dict) -> int:
        text = _search_text(p)
        # whole-word match, so "anc" does not match "cancellation"
        return sum(1 for w in words if re.search(r"\b" + re.escape(w) + r"\b", text))

    if sort == "most_expensive":
        results.sort(key=lambda p: (-keyword_score(p), -p["price"]))
    else:
        results.sort(key=lambda p: (-keyword_score(p), p["price"]))

    return results[:limit] if limit else results


def get_product(product_id: int) -> Optional[dict]:
    for p in PRODUCTS:
        if p["id"] == product_id:
            return p
    return None


def catalogue_summary() -> Dict[str, List[str]]:
    """{'laptop': ['2-in-1', 'budget', ...], ...} (used to teach the AI what we sell)."""
    summary: Dict[str, set] = {}
    for p in PRODUCTS:
        summary.setdefault(p["category"], set()).add(p.get("type", ""))
    return {cat: sorted(t for t in types if t) for cat, types in sorted(summary.items())}