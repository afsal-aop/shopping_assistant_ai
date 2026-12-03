"""Adds rating, review count and image filename to a product before it is sent to the website."""
from typing import List

from services.product_service import DATA_DIR

IMAGES_DIR = DATA_DIR / "product_images"
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def enrich_product(product: dict) -> dict:
    item = dict(product)
    pid = int(item["id"])

    # Sample values, always the same for the same product.
    # Put real "rating" and "reviews" in products.json to override them.
    if "rating" not in item:
        item["rating"] = round(3.9 + ((pid * 37) % 11) / 10, 1)  # 3.9 to 4.9
    if "reviews" not in item:
        item["reviews"] = 150 + (pid * 7919) % 9000

    # If data/product_images/<id>.jpg (or png/webp) exists, use it automatically
    if not item.get("image"):
        for ext in IMAGE_EXTENSIONS:
            if (IMAGES_DIR / f"{pid}{ext}").exists():
                item["image"] = f"{pid}{ext}"
                break
    return item


def enrich_all(products: List[dict]) -> List[dict]:
    return [enrich_product(p) for p in products]