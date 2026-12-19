"""Central settings for the Blogger Agent.

Everything that can change between runs lives here or in the `.env` file.
A beginner can safely edit the keyword lists below without touching the
rest of the code.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent

# Load variables from .env. Real environment variables (for example GitHub
# Actions secrets) take priority over values in the file.
load_dotenv(BASE_DIR / ".env")

OUTPUT_DIR = BASE_DIR / "output"
USED_TOPICS_FILE = BASE_DIR / "used_topics.json"
TOKEN_FILE = BASE_DIR / "token.json"
CLIENT_SECRET_FILE = BASE_DIR / "client_secret.json"

# Odd-numbered posts include this link; even-numbered posts do not.
PORTFOLIO_URL = "https://divya-sharma-portfolio-nine.vercel.app"

# ---------------------------------------------------------------------------
# Required settings
# ---------------------------------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
DEFAULT_GROQ_MODEL = "qwen/qwen3.8-27b"
RETIRED_GROQ_MODELS = {
    "llama-3.3-70b-versatile": DEFAULT_GROQ_MODEL,
}
GROQ_MODEL = os.getenv("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL
GROQ_MODEL = RETIRED_GROQ_MODELS.get(GROQ_MODEL, GROQ_MODEL)
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
BLOG_ID = os.getenv("BLOG_ID", "").strip()

NICHE = (
    os.getenv("NICHE", "").strip()
    or "AI tools, technology news, and student career tips for an Indian audience"
)

# Optional Google Custom Search settings. The app works without these.
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
GOOGLE_CX = os.getenv("GOOGLE_CX", "").strip()

# ---------------------------------------------------------------------------
# Topic discovery
# ---------------------------------------------------------------------------
TRENDS_GEO = os.getenv("TRENDS_GEO", "IN").strip() or "IN"

# Google Trends daily trending RSS (no API key needed).
TRENDS_RSS_URL = f"https://trends.google.com/trending/rss?geo={TRENDS_GEO}"

# Google News top stories for India. The Hindi feed is used only if the
# English feed cannot be loaded, so a normal run stays lightweight.
NEWS_RSS_URL = "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en"
NEWS_HINDI_RSS_URL = "https://news.google.com/rss?hl=hi-IN&gl=IN&ceid=IN:hi"
NEWS_SEARCH_URL = "https://news.google.com/rss/search"

# Only this many Google News keyword searches are allowed per run.
MAX_SEARCHES_PER_RUN = 2

# Edit this list to change what counts as a "niche" trending topic.
# Matching is case-insensitive and whole-word based.
NICHE_KEYWORDS = [
    # AI and emerging tech
    "ai",
    "artificial intelligence",
    "machine learning",
    "deep learning",
    "generative ai",
    "chatbot",
    "chatgpt",
    "openai",
    "google gemini",
    "gemini ai",
    "gemini chatbot",
    "claude",
    "copilot",
    "ai tool",
    "ai tools",
    "prompt engineering",
    "automation",
    "robotics",
    "drone",
    "semiconductor",
    "5g",
    "electric vehicle",
    "ev",
    # General technology and gadgets
    "technology",
    "tech news",
    "tech tips",
    "tech jobs",
    "tech company",
    "tech companies",
    "tech industry",
    "tech startup",
    "tech startups",
    "tech layoffs",
    "gadget",
    "gadgets",
    "smartphone",
    "mobile",
    "laptop",
    "app",
    "apps",
    "software",
    "internet",
    "whatsapp",
    "instagram",
    "youtube",
    "google",
    "microsoft",
    "apple",
    "samsung",
    "android",
    "ios",
    "upi",
    "digital india",
    "startup",
    "startups",
    # Coding and digital skills
    "coding",
    "code",
    "programming",
    "developer",
    "python",
    "java",
    "web development",
    "data science",
    "data analyst",
    "cyber security",
    "cybersecurity",
    "free tools",
    "free ai",
    "free tool",
    # Jobs, internships and career
    "job",
    "apprenticeship",
    "fellowship",
    "merit list",
    "job opening",
    "job openings",
    "job alert",
    "job alerts",
    "job vacancy",
    "job vacancies",
    "job news",
    "latest jobs",
    "jobs in india",
    "government jobs",
    "private jobs",
    "it jobs",
    "fresher jobs",
    "layoffs",
    "layoff",
    "career",
    "careers",
    "internship",
    "internships",
    "fresher",
    "hiring",
    "recruitment",
    "resume",
    "job interview",
    "interview tips",
    "interview questions",
    "interview preparation",
    "skill",
    "skills",
    "upskill",
    "salary",
    "placement",
    "placements",
    "campus placement",
    "work from home",
    "freelancing",
    "freelancer",
    "remote job",
    "ai career",
    "ai jobs",
    "software engineer",
    # Education and exams
    "course",
    "courses",
    "certification",
    "exam",
    "exams",
    "exam date",
    "result date",
    "admit card",
    "answer key",
    "cutoff marks",
    "exam result",
    "exam results",
    "board result",
    "board results",
    "sarkari result",
    "result declared",
    "admission",
    "scholarship",
    "scholarships",
    "college",
    "university",
    "school",
    "schools",
    "teacher",
    "teachers",
    "coaching",
    "class 10",
    "class 12",
    "student",
    "students",
    "education",
    "learning",
    "study tips",
    "study plan",
    "study material",
    "study abroad",
    "how to study",
    "career tips",
    "neet",
    "jee",
    "cuet",
    "upsc",
    "ssc",
    "ibps",
    "rrb",
    "bpsc",
    "mpsc",
    "bank exam",
    "cat exam",
    "clat",
    "nda exam",
    "gate exam",
    "gate result",
    "ugc",
    "cbse",
    "ncert",
    "board exam",
    "competitive exam",
    "government job",
    "private job",
    # Common Hinglish search words
    "naukri",
    "sarkari naukri",
    "pariksha",
    "chhatra",
    "chhatravritti",
    "padhai",
    "degree",
    # Hindi keywords for the Hindi Google News India feed. These only help
    # find topics; the blog itself is still written in Roman-script Hinglish.
    "एआई",
    "कृत्रिम बुद्धिमत्ता",
    "मशीन लर्निंग",
    "चैटबॉट",
    "चैटजीपीटी",
    "ओपनएआई",
    "गूगल",
    "जेमिनी",
    "क्लॉड",
    "कोपायलट",
    "टेक्नोलॉजी",
    "तकनीक",
    "टेक न्यूज़",
    "टेक न्यूज",
    "गैजेट",
    "गैजेट्स",
    "स्मार्टफोन",
    "मोबाइल",
    "लैपटॉप",
    "ऐप",
    "ऐप्स",
    "सॉफ्टवेयर",
    "इंटरनेट",
    "कंप्यूटर",
    "डिजिटल",
    "स्टार्टअप",
    "स्टार्टअप्स",
    "व्हाट्सएप",
    "इंस्टाग्राम",
    "यूट्यूब",
    "माइक्रोसॉफ्ट",
    "एप्पल",
    "एपल",
    "आईफोन",
    "सैमसंग",
    "एंड्रॉइड",
    "यूपीआई",
    "डिजिटल इंडिया",
    "साइबर सुरक्षा",
    "कोडिंग",
    "प्रोग्रामिंग",
    "डेवलपर",
    "डेटा साइंस",
    "वेब डेवलपमेंट",
    "फ्री टूल",
    "फ्री टूल्स",
    "फ्री कोर्स",
    "फ्री एआई",
    "नौकरी",
    "नौकरियां",
    "नौकरियों",
    "जॉब",
    "जॉब्स",
    "करियर",
    "इंटर्नशिप",
    "इंटर्नशिप्स",
    "भर्ती",
    "सैलरी",
    "प्लेसमेंट",
    "फ्रीलांसिंग",
    "वर्क फ्रॉम होम",
    "सरकारी नौकरी",
    "सरकारी नौकरियां",
    "प्राइवेट नौकरी",
    "परीक्षा",
    "परीक्षाएं",
    "परीक्षाओं",
    "एग्जाम",
    "रिजल्ट",
    "परीक्षा परिणाम",
    "बोर्ड परिणाम",
    "बोर्ड परीक्षा",
    "प्रवेश परीक्षा",
    "प्रतियोगी परीक्षा",
    "एडमिट कार्ड",
    "उत्तर कुंजी",
    "कटऑफ",
    "एडमिशन",
    "प्रवेश",
    "छात्र",
    "छात्रों",
    "छात्राएं",
    "छात्राओं",
    "स्टूडेंट",
    "स्टूडेंट्स",
    "शिक्षा",
    "स्कूल",
    "स्कूलों",
    "कॉलेज",
    "कॉलेजों",
    "विश्वविद्यालय",
    "यूनिवर्सिटी",
    "टीचर",
    "शिक्षक",
    "कोचिंग",
    "स्कॉलरशिप",
    "छात्रवृत्ति",
    "कोर्स",
    "कोर्सेज",
    "सर्टिफिकेशन",
    "स्किल",
    "स्किल्स",
    "अपस्किलिंग",
    "पढ़ाई",
    "पढाई",
    "सीबीएसई",
    "नीट",
    "जेईई",
    "सीयूईटी",
    "यूजीसी",
    "एनसीईआरटी",
    "यूपीएससी",
    "एसएससी",
    "बैंक परीक्षा",
    "सरकारी परीक्षा",
]
# Used only when no trending topic matches the niche. At most
# MAX_SEARCHES_PER_RUN of these queries are sent to Google News.
NICHE_SEARCH_QUERIES = [
    "AI tools for students India",
    "technology jobs internships students India",
]


class ConfigError(Exception):
    """Raised when required settings are missing or invalid."""


def validate_config(publishing: bool = True) -> None:
    """Check required settings and give the user a helpful error message."""

    missing = []

    if not GROQ_API_KEY:
        missing.append("GROQ_API_KEY")
    if not GROQ_MODEL:
        missing.append("GROQ_MODEL")

    if publishing:
        if not BLOG_ID:
            missing.append("BLOG_ID")

        has_token = TOKEN_FILE.exists() or bool(
            os.getenv("BLOGGER_TOKEN_JSON", "").strip()
        )
        has_client_secret = CLIENT_SECRET_FILE.exists() or bool(
            os.getenv("BLOGGER_CLIENT_SECRET_JSON", "").strip()
        )

        if not has_token and not has_client_secret:
            missing.append("token.json or client_secret.json")

    if missing:
        raise ConfigError(
            "Missing required setting(s): "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill in the values."
        )
