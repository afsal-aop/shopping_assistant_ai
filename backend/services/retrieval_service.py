from typing import Optional

from services.product_service import _load_json

FAQS = _load_json("faqs.json")


def find_faq(text: str) -> Optional[dict]:
    """Return the FAQ whose keywords appear most often in the message."""
    text = text.lower() + " "
    best_faq, best_score = None, 0
    for faq in FAQS:
        score = sum(1 for kw in faq["keywords"] if kw in text)
        if score > best_score:
            best_faq, best_score = faq, score
    return best_faq if best_score > 0 else None