import os
import hashlib
from supabase import create_client
from dotenv import load_dotenv

load_dotenv()

# ── Connect to Supabase ──────────────────────────────────────────────────────
supabase = create_client(
    os.getenv("SUPABASE_URL", ""),
    os.getenv("SUPABASE_KEY", "")
)

# ── Password hashing (SHA-256) ───────────────────────────────────────────────
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

# ── SIGNUP ───────────────────────────────────────────────────────────────────
def signup_user(username: str, email: str, password: str, age: int = 8):
    """
    Creates a new user row.
    Returns (user_dict, error_string).
    """
    # Check if email already used
    existing = supabase.table("users") \
        .select("id") \
        .eq("email", email) \
        .execute()
    if existing.data:
        return None, "This email is already registered! Try logging in instead. 😊"

    # Check username taken
    existing_u = supabase.table("users") \
        .select("id") \
        .eq("username", username) \
        .execute()
    if existing_u.data:
        return None, "This username is taken! Try a different one. 🌟"

    result = supabase.table("users").insert({
        "username": username,
        "email": email,
        "password_hash": hash_password(password),
        "age": age
    }).execute()

    if result.data:
        return result.data[0], None
    return None, "Something went wrong. Please try again!"

# ── LOGIN ────────────────────────────────────────────────────────────────────
def login_user(email: str, password: str):
    """
    Returns (user_dict, error_string).
    """
    result = supabase.table("users") \
        .select("*") \
        .eq("email", email) \
        .eq("password_hash", hash_password(password)) \
        .execute()

    if result.data:
        return result.data[0], None
    return None, "Wrong email or password! Try again. 🔑"

# ── MEMORY: SAVE ─────────────────────────────────────────────────────────────
def save_memory(user_id: str, key: str, value: str):
    """
    Upsert a key-value memory entry for this user.
    """
    existing = supabase.table("user_memory") \
        .select("id") \
        .eq("user_id", user_id) \
        .eq("key", key) \
        .execute()

    if existing.data:
        supabase.table("user_memory") \
            .update({"value": value}) \
            .eq("id", existing.data[0]["id"]) \
            .execute()
    else:
        supabase.table("user_memory").insert({
            "user_id": user_id,
            "key": key,
            "value": value
        }).execute()

# ── MEMORY: GET ALL ──────────────────────────────────────────────────────────
def get_memory(user_id: str) -> dict:
    """
    Returns all memory for this user as {key: value} dict.
    """
    result = supabase.table("user_memory") \
        .select("key, value") \
        .eq("user_id", user_id) \
        .execute()
    return {row["key"]: row["value"] for row in result.data}

# ── CHAT HISTORY: SAVE ───────────────────────────────────────────────────────
def save_chat(user_id: str, message: str, reply: str):
    supabase.table("chat_history").insert({
        "user_id": user_id,
        "message": message,
        "reply": reply
    }).execute()

# ── CHAT HISTORY: GET LAST N ─────────────────────────────────────────────────
def get_chat_history(user_id: str, limit: int = 20):
    result = supabase.table("chat_history") \
        .select("message, reply, created_at") \
        .eq("user_id", user_id) \
        .order("created_at", desc=True) \
        .limit(limit) \
        .execute()
    return list(reversed(result.data))

# ── GET USER BY ID ────────────────────────────────────────────────────────────
def get_user_by_id(user_id: str):
    result = supabase.table("users") \
        .select("id, username, email, age") \
        .eq("id", user_id) \
        .execute()
    return result.data[0] if result.data else None

# ── LEARNING: SAVE USER-TAUGHT ANSWER ──────────────────────────────────────────
def save_learned_answer(user_id: str, question: str, answer: str, topic: str = "general"):
    """Save an answer taught by the user as pending admin approval."""
    result = supabase.table("learned_answers").insert({
        "user_id": user_id,
        "question": question,
        "answer": answer,
        "topic": topic,
        "keywords": " ".join(question.split()[:8]),
        "approved": False,
        "status": "pending"
    }).execute()
    return result.data[0] if result.data else None

# ── LEARNING: GET ALL LEARNED ANSWERS ──────────────────────────────────────────
def get_learned_answers() -> list:
    """Fetch all user-taught answers."""
    result = supabase.table("learned_answers") \
        .select("*") \
        .execute()
    return result.data if result.data else []

def get_approved_learned_answers() -> list:
    """Fetch only learned answers that an admin approved."""
    rows = get_learned_answers()
    return [
        row for row in rows
        if row.get("approved") is True or row.get("status") == "approved"
    ]

def approve_learned_answer(answer_id: str):
    """Approve a learned answer so the chatbot can use it."""
    result = supabase.table("learned_answers") \
        .update({"approved": True, "status": "approved"}) \
        .eq("id", answer_id) \
        .execute()
    return result.data[0] if result.data else None

# ── FEEDBACK: SAVE RATING ──────────────────────────────────────────────────────
def save_feedback(user_id: str, message: str, reply: str, rating: int):
    """Save user feedback (1-5 stars) for improving bot."""
    supabase.table("feedback").insert({
        "user_id": user_id,
        "message": message,
        "reply": reply,
        "rating": rating
    }).execute()
