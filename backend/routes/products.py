from typing import List, Optional

from fastapi import APIRouter, HTTPException

from services import product_service
from services.enrich_service import enrich_all, enrich_product

router = APIRouter(tags=["products"])


@router.get("/products")
def list_products(category: Optional[str] = None, max_price: Optional[int] = None) -> List[dict]:
    return enrich_all(product_service.search_products(category=category, max_price=max_price))


@router.get("/products/{product_id}")
def get_product(product_id: int):
    product = product_service.get_product(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return enrich_product(product)