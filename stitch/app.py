from flask import Flask, request, jsonify, session, render_template, redirect, url_for
from flask_cors import CORS
from dotenv import load_dotenv
import os

from database import (
    signup_user, login_user,
    save_memory, get_memory, save_chat, get_chat_history, get_user_by_id,
    save_learned_answer, get_learned_answers, save_feedback
)
from ai_brain import generate_response, extract_memory_from_message, should_ask_to_teach

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET", "stitch-secret-key-2024")
CORS(app)

# ─────────────────────────────────────────────
#  PAGE ROUTES
# ─────────────────────────────────────────────

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("chat_page"))
    return render_template("index.html")

@app.route("/chat")
def chat_page():
    if "user_id" not in session:
        return redirect(url_for("index"))
    return render_template("chat.html", username=session.get("username"))

# ─────────────────────────────────────────────
#  AUTH ROUTES
# ─────────────────────────────────────────────

@app.route("/api/signup", methods=["POST"])
def signup():
    data = request.json or {}
    username = data.get("username", "").strip()
    email    = data.get("email", "").strip()
    password = data.get("password", "")
    age      = int(data.get("age", 8))

    if not username or not email or not password:
        return jsonify({"success": False, "error": "Please fill in all fields! 📝"})
    if len(password) < 6:
        return jsonify({"success": False, "error": "Password must be at least 6 characters! 🔒"})

    user, error = signup_user(username, email, password, age)
    if error:
        return jsonify({"success": False, "error": error})

    # Auto-save name and age to memory
    save_memory(user["id"], "name", username)
    if age:
        save_memory(user["id"], "age", str(age))

    session["user_id"]  = user["id"]
    session["username"] = username
    return jsonify({"success": True, "username": username})


@app.route("/api/login", methods=["POST"])
def login():
    data = request.json or {}
    email    = data.get("email", "").strip()
    password = data.get("password", "")

    user, error = login_user(email, password)
    if error:
        return jsonify({"success": False, "error": error})

    session["user_id"]  = user["id"]
    session["username"] = user["username"]
    return jsonify({"success": True, "username": user["username"]})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True})

# ─────────────────────────────────────────────
#  CHAT ROUTE
# ─────────────────────────────────────────────

@app.route("/api/chat", methods=["POST"])
def chat():
    if "user_id" not in session:
        return jsonify({"error": "Please login first! 🔑"}), 401

    user_id = session["user_id"]
    message = (request.json or {}).get("message", "").strip()

    if not message:
        return jsonify({"reply": "Please type something! I am ready to help! 😊"})

    # Load memory from database
    user_memory = get_memory(user_id)

    # Extract any new personal info from what they said
    new_facts = extract_memory_from_message(message)
    for key, value in new_facts.items():
        save_memory(user_id, key, value)
        user_memory[key] = value   # use immediately this turn

    # Generate reply using trained AI (now returns tuple with emotion, answer_found, topic)
    reply, emotion, answer_found, topic = generate_response(message, user_memory)

    # Save to chat history
    save_chat(user_id, message, reply)

    # Determine if bot should ask user to teach
    should_teach = should_ask_to_teach(message, answer_found)

    return jsonify({
        "reply": reply, 
        "emotion": emotion,
        "should_teach": should_teach,
        "topic": topic
    })


@app.route("/api/history", methods=["GET"])
def history():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    chats = get_chat_history(session["user_id"], limit=30)
    return jsonify({"history": chats})


@app.route("/api/me", methods=["GET"])
def me():
    if "user_id" not in session:
        return jsonify({"error": "Not logged in"}), 401
    user = get_user_by_id(session["user_id"])
    memory = get_memory(session["user_id"])
    return jsonify({"user": user, "memory": memory})


# ─────────────────────────────────────────────
#  LEARNING ROUTES
# ─────────────────────────────────────────────

@app.route("/api/teach", methods=["POST"])
def teach():
    """User teaches bot a new answer."""
    if "user_id" not in session:
        return jsonify({"error": "Please login first! 🔑"}), 401

    user_id = session["user_id"]
    data = request.json or {}
    question = data.get("question", "").strip()
    answer = data.get("answer", "").strip()
    topic = data.get("topic", "general").strip()

    if not question or not answer:
        return jsonify({"success": False, "error": "Please provide both question and answer! 📝"})

    # Save to learned answers
    save_learned_answer(user_id, question, answer, topic)
    
    return jsonify({
        "success": True, 
        "message": "Thank you for teaching me! 🎓 An admin will review this before I use it in future answers. Keep helping me learn! 🌱"
    })


@app.route("/api/feedback", methods=["POST"])
def feedback():
    """Save user feedback about bot response."""
    if "user_id" not in session:
        return jsonify({"error": "Please login first! 🔑"}), 401

    user_id = session["user_id"]
    data = request.json or {}
    message = data.get("message", "")
    reply = data.get("reply", "")
    rating = int(data.get("rating", 3))

    if rating < 1 or rating > 5:
        return jsonify({"success": False, "error": "Rating must be 1-5 stars!"})

    save_feedback(user_id, message, reply, rating)
    
    feedback_msgs = {
        5: "Wow! I am so happy I could help! 🌟 Thanks for the 5 stars! 💙",
        4: "Great! I am glad that was helpful! 👍 Thanks! 🎉",
        3: "Thanks for the feedback! I will try to do better! 💪",
        2: "Oh, I will improve! Thanks for telling me! 🌱",
        1: "Sorry that was not helpful. I will learn from this! 🔧"
    }
    
    return jsonify({
        "success": True,
        "message": feedback_msgs.get(rating, "Thanks for your feedback!")
    })


# ─────────────────────────────────────────────
#  RUN
# ─────────────────────────────────────────────

if __name__ == "__main__":
    app.run(debug=True, port=5000)
