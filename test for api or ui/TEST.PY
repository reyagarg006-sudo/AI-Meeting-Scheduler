import os
from dotenv import load_dotenv
from google import genai

# LOAD ENV FILE
load_dotenv()

# DEBUG (IMPORTANT)
print("API KEY:", os.getenv("GEMINI_API_KEY"))

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

for m in client.models.list():
    print(m.name)