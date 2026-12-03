import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai

load_dotenv(Path(__file__).resolve().parent / ".env")

key = os.getenv("GOOGLE_API_KEY", "")
model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

if not key or key.startswith("paste_") or key.startswith("your_"):
    raise SystemExit("GOOGLE_API_KEY is missing or still a placeholder in backend/.env")

client = genai.Client(api_key=key)

print("Flash models your key can see:")
for m in client.models.list():
    name = m.name.replace("models/", "")
    if "flash" in name:
        print("  ", name)

print(f"\nTesting model: {model}")
try:
    r = client.models.generate_content(
        model=model,
        contents="Say hello to a shopper in one short sentence.",
    )
    print("SUCCESS:", r.text)
except Exception as e:
    print("FAILED:", type(e).__name__, e)
    print("Pick a model name from the list above and put it in GEMINI_MODEL in .env")