
import os
from dotenv import load_dotenv

load_dotenv()

# API keys
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")

# Groq model
MODEL = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-20b"
)

# Agent configuration
MAX_TURNS = 2
MAX_OUTPUT_TOKENS = 3072

# Termination word
TERMINATION_WORD = "stop"

# Validate API keys
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY not found. Check your .env file.")

if not TAVILY_API_KEY:
    raise ValueError("TAVILY_API_KEY not found. Check your .env file.")
