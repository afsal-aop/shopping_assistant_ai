from dotenv import load_dotenv

load_dotenv()  # must run BEFORE the imports below

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from routes import chat, products
from services.product_service import DATA_DIR

app = FastAPI(title="TechStore Chatbot API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

IMAGES_DIR = DATA_DIR / "product_images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/images", StaticFiles(directory=str(IMAGES_DIR)), name="images")

app.include_router(chat.router)
app.include_router(products.router)


@app.get("/")
def health_check():
    return {"status": "ok", "message": "TechStore chatbot API is running"}