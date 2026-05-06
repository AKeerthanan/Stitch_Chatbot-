import os
import csv
import re
import math
from collections import Counter
import random
import time

try:
    from database import get_approved_learned_answers
except Exception:
    get_approved_learned_answers = None

# ─────────────────────────────────────────────
#  TEXT CLEANING
# ─────────────────────────────────────────────

def clean_text(text):
    """Lowercase, remove punctuation, strip extra spaces."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

def tokenize(text):
    """Split cleaned text into word tokens."""
    return clean_text(text).split()

STOPWORDS = {
    "the","a","an","is","it","in","on","at","to","for",
    "of","and","or","but","what","how","why","when","where",
    "who","do","does","did","i","me","my","we","you","your",
    "he","she","they","are","was","were","be","been","being",
    "have","has","had","will","would","can","could","should","may",
    "might","shall","this","that","these","those","with","from",
    "by","about","into","through","tell","give","explain","please"
}

def remove_stopwords(tokens):
    return [t for t in tokens if t not in STOPWORDS]

# ─────────────────────────────────────────────
#  DYNAMIC MATH HANDLING
# ─────────────────────────────────────────────

MATH_OPERATOR_WORDS = (
    "plus", "add", "added to", "minus", "subtract", "subtracted from",
    "times", "multiply", "multiplied by", "divide", "divide by", "divided by"
)

MATH_RESPONSE_TEMPLATES_WITH_NAME = [
    "Nice one, {name}! ⭐ {expression} = {result}!",
    "Great job asking, {name}! 🎉 {expression} equals {result}.",
    "You are doing amazing, {name}! 🌟 {expression} = {result}.",
    "Math time, {name}! 📘 {expression} = {result}."
]

MATH_RESPONSE_TEMPLATES = [
    "Nice one! ⭐ {expression} = {result}!",
    "Great job asking! 🎉 {expression} equals {result}.",
    "You are doing amazing! 🌟 {expression} = {result}.",
    "Math time! 📘 {expression} = {result}."
]

def contains_math_signal(text):
    """Return True when the message looks like it may contain arithmetic."""
    msg = text.lower()
    if re.search(r"\d\s*[+\-*/x×]\s*\d", msg):
        return True
    return any(word in msg for word in MATH_OPERATOR_WORDS)

def _number_pattern():
    return r"(-?\d+(?:\.\d+)?)"

def normalize_math_text(text):
    """Normalize arithmetic words and symbols while preserving sentence context."""
    msg = text.lower()
    num = _number_pattern()

    replacements = [
        (rf"{num}\s*subtracted\s+from\s*{num}", r"\2 - \1"),
        (rf"subtract\s+{num}\s+from\s+{num}", r"\2 - \1"),
        (rf"multiply\s+{num}\s+by\s+{num}", r"\1 * \2"),
        (rf"divide\s+{num}\s+by\s+{num}", r"\1 / \2"),
        (rf"add\s+{num}\s+(?:and|to)\s+{num}", r"\1 + \2"),
    ]
    for pattern, repl in replacements:
        msg = re.sub(pattern, repl, msg)

    word_ops = [
        (r"added\s+to", "+"),
        (r"multiplied\s+by", "*"),
        (r"divided\s+by", "/"),
        (r"divide\s+by", "/"),
        (r"plus", "+"),
        (r"add", "+"),
        (r"minus", "-"),
        (r"subtract", "-"),
        (r"times", "*"),
    ]
    for word, symbol in word_ops:
        msg = re.sub(rf"(?<=\d){word}(?=\d)", f" {symbol} ", msg)
        msg = re.sub(rf"\b{word}\b", f" {symbol} ", msg)

    msg = re.sub(r"(?<=\d)\s*[x×]\s*(?=\d)", " * ", msg)
    msg = re.sub(r"\s+", " ", msg).strip()
    return msg

def _extract_arithmetic_expression(text):
    """Extract only the arithmetic expression from normalized text."""
    num = r"-?\d+(?:\.\d+)?"
    pattern = rf"{num}\s*[+\-*/]\s*{num}(?:\s*[+\-*/]\s*{num})*"
    match = re.search(pattern, text)
    return match.group(0).strip() if match else None

def _safe_calculate(expression):
    """Evaluate a validated arithmetic expression without using eval."""
    if not re.fullmatch(r"[0-9+\-*/.\s]+", expression):
        return None, "I can only calculate numbers with +, -, × and ÷."

    expression = re.sub(r"(?<!^)([+\-*/])", r" \1 ", expression)
    token_pattern = r"-?\d+(?:\.\d+)?|[+\-*/]"
    tokens = re.findall(token_pattern, expression)
    if len(tokens) < 3:
        return None, "I could not find a complete math problem."

    values = []
    operators = []
    expect_number = True
    for token in tokens:
        if expect_number:
            if re.fullmatch(r"-?\d+(?:\.\d+)?", token):
                values.append(float(token))
                expect_number = False
            else:
                return None, "I could not understand that math problem."
        else:
            if token in "+-*/":
                operators.append(token)
                expect_number = True
            else:
                return None, "I could not understand that math problem."

    if expect_number or len(values) != len(operators) + 1:
        return None, "I could not find a complete math problem."

    idx = 0
    while idx < len(operators):
        operator = operators[idx]
        if operator not in "*/":
            idx += 1
            continue

        left = values[idx]
        right = values[idx + 1]
        if operator == "/" and right == 0:
            return None, "We cannot divide by zero."

        result = left * right if operator == "*" else left / right
        values[idx:idx + 2] = [result]
        operators.pop(idx)

    result = values[0]
    for operator, value in zip(operators, values[1:]):
        result = result + value if operator == "+" else result - value

    return result, None

def _format_number(value):
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.6f}".rstrip("0").rstrip(".")

def _format_expression(expression):
    expression = re.sub(r"\s+", "", expression)
    expression = re.sub(r"([+\-*/])", r" \1 ", expression)
    expression = re.sub(r"\s+", " ", expression).strip()
    return expression.replace("*", "×").replace("/", "÷")

def detect_math_expression(text):
    """Detect and solve arithmetic inside a sentence before NLP matching."""
    if not contains_math_signal(text):
        return None

    normalized = normalize_math_text(text)
    expression = _extract_arithmetic_expression(normalized)
    if not expression:
        return None

    result, error = _safe_calculate(expression)
    readable_expression = _format_expression(expression)
    if error:
        return {
            "expression": readable_expression,
            "result": None,
            "error": error,
        }

    return {
        "expression": readable_expression,
        "result": _format_number(result),
        "error": None,
    }

def build_math_response(math_result, user_memory):
    """Create a friendly dynamic math response."""
    if math_result["error"]:
        return math_result["error"]

    name = user_memory.get("name") if user_memory else None
    if name:
        template = random.choice(MATH_RESPONSE_TEMPLATES_WITH_NAME)
        return template.format(
            name=name,
            expression=math_result["expression"],
            result=math_result["result"]
        )

    template = random.choice(MATH_RESPONSE_TEMPLATES)
    return template.format(
        expression=math_result["expression"],
        result=math_result["result"]
    )

# ─────────────────────────────────────────────
#  LOAD ALL DATASETS FROM datasets/ FOLDER
# ─────────────────────────────────────────────

def load_all_datasets():
    """Read every CSV file in the datasets folder and return list of QA rows."""
    dataset = []
    folder = os.path.join(os.path.dirname(__file__), "datasets")
    if not os.path.exists(folder):
        return dataset

    for filename in os.listdir(folder):
        if filename.endswith(".csv"):
            filepath = os.path.join(folder, filename)
            with open(filepath, encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # normalise column names (strip whitespace)
                    row = {k.strip(): v.strip() for k, v in row.items()}
                    dataset.append(row)
    return dataset

def load_learned_answers():
    """Load approved Supabase learned answers in the same shape as CSV rows."""
    if get_approved_learned_answers is None:
        return []

    try:
        rows = get_approved_learned_answers()
    except Exception as exc:
        print(f"Could not load learned answers: {exc}")
        return []

    learned = []
    for row in rows:
        question = (row.get("question") or "").strip()
        answer = (row.get("answer") or "").strip()
        if not question or not answer:
            continue

        learned.append({
            "question": question,
            "answer": answer,
            "topic": (row.get("topic") or "learned").strip(),
            "keywords": (row.get("keywords") or question).strip(),
            "source": "learned"
        })

    return learned

LEARNED_CACHE_SECONDS = 300
CSV_DATASET = load_all_datasets()
LEARNED_DATASET = []
DATASET = []
CORPUS = []
IDF = {}
_last_learned_refresh = 0

# ─────────────────────────────────────────────
#  TF-IDF SIMILARITY  (pure Python, no library)
# ─────────────────────────────────────────────

def build_tfidf_corpus(dataset=None):
    """Build TF-IDF vectors for every dataset row."""
    dataset = dataset if dataset is not None else DATASET
    docs = []
    for row in dataset:
        combined = " ".join([
            row.get("question", ""),
            row.get("keywords", ""),
            row.get("topic", "")
        ])
        tokens = remove_stopwords(tokenize(combined))
        docs.append(tokens)
    return docs

def tf(tokens):
    count = Counter(tokens)
    total = len(tokens) if tokens else 1
    return {word: count[word] / total for word in count}

def idf(corpus):
    N = len(corpus)
    idf_dict = {}
    all_words = set(word for doc in corpus for word in doc)
    for word in all_words:
        containing = sum(1 for doc in corpus if word in doc)
        idf_dict[word] = math.log((N + 1) / (containing + 1)) + 1
    return idf_dict

IDF = idf(CORPUS)

def refresh_search_index(force=False):
    """Merge CSV and approved learned answers, then rebuild TF-IDF cache."""
    global LEARNED_DATASET, DATASET, CORPUS, IDF, _last_learned_refresh

    now = time.time()
    if not force and DATASET and (now - _last_learned_refresh) < LEARNED_CACHE_SECONDS:
        return

    LEARNED_DATASET = load_learned_answers()
    DATASET = CSV_DATASET + LEARNED_DATASET
    CORPUS = build_tfidf_corpus(DATASET)
    IDF = idf(CORPUS)
    _last_learned_refresh = now

def force_reload_learned_answers():
    """Refresh approved learned answers immediately after admin approval."""
    refresh_search_index(force=True)

def tfidf_vector(tokens):
    tf_vals = tf(tokens)
    return {word: tf_vals[word] * IDF.get(word, 1) for word in tf_vals}

def cosine_similarity(vec1, vec2):
    common = set(vec1.keys()) & set(vec2.keys())
    dot = sum(vec1[w] * vec2[w] for w in common)
    mag1 = math.sqrt(sum(v ** 2 for v in vec1.values()))
    mag2 = math.sqrt(sum(v ** 2 for v in vec2.values()))
    if mag1 == 0 or mag2 == 0:
        return 0
    return dot / (mag1 * mag2)

# ─────────────────────────────────────────────
#  KEYWORD DIRECT MATCH (fast first pass)
# ─────────────────────────────────────────────

def keyword_match(user_tokens):
    """Fast keyword overlap: returns (score, index) of best match."""
    best_score = 0
    best_idx = -1
    user_set = set(user_tokens)

    for idx, row in enumerate(DATASET):
        kw_tokens = set(tokenize(row.get("keywords", "")))
        q_tokens  = set(tokenize(row.get("question", "")))
        combined  = kw_tokens | q_tokens
        overlap   = len(user_set & combined)
        if overlap > best_score:
            best_score = overlap
            best_idx   = idx
    return best_score, best_idx

# ─────────────────────────────────────────────
#  MAIN SEARCH FUNCTION
# ─────────────────────────────────────────────

def find_best_answer(user_message):
    """Return (answer, topic, confidence) for a user message."""
    refresh_search_index()

    tokens = remove_stopwords(tokenize(user_message))
    if not tokens:
        return None, None, 0

    # ── Pass 1: keyword overlap ──────────────────
    kw_score, kw_idx = keyword_match(tokens)

    # ── Pass 2: TF-IDF cosine similarity ─────────
    user_vec = tfidf_vector(tokens)
    tfidf_scores = []
    for doc_tokens in CORPUS:
        doc_vec = tfidf_vector(doc_tokens)
        score   = cosine_similarity(user_vec, doc_vec)
        tfidf_scores.append(score)

    best_tfidf_score = max(tfidf_scores) if tfidf_scores else 0
    best_tfidf_idx   = tfidf_scores.index(best_tfidf_score) if tfidf_scores else -1

    # ── Decide which result wins ──────────────────
    # keyword match wins if strong (≥2 overlapping words)
    if kw_score >= 2:
        chosen_idx = kw_idx
        confidence = min(1.0, kw_score / 4)
    elif best_tfidf_score >= 0.15:
        chosen_idx = best_tfidf_idx
        confidence = best_tfidf_score
    elif kw_score == 1:
        chosen_idx = kw_idx
        confidence = 0.4
    else:
        return None, None, 0

    row    = DATASET[chosen_idx]
    answer = row.get("answer", "")
    topic  = row.get("topic", "general")
    return answer, topic, confidence

# ─────────────────────────────────────────────
#  MEMORY: EXTRACT PERSONAL INFO FROM MESSAGE
# ─────────────────────────────────────────────

def extract_memory_from_message(message):
    """Pick out personal facts the user mentions."""
    memory = {}
    msg = message.lower()

    name_patterns = [
        r"my name is (\w+)",
        r"i am called (\w+)",
        r"call me (\w+)",
        r"i'm (\w+)",
    ]
    for pattern in name_patterns:
        m = re.search(pattern, msg)
        if m:
            memory["name"] = m.group(1).capitalize()
            break

    age_m = re.search(r"i am (\d+) years old|i'm (\d+) years old|i am (\d+)", msg)
    if age_m:
        memory["age"] = age_m.group(1) or age_m.group(2) or age_m.group(3)

    fav_m = re.search(r"my favou?rite (\w+) is (.+?)(?:\.|!|$)", msg)
    if fav_m:
        memory[f"favourite_{fav_m.group(1)}"] = fav_m.group(2).strip()

    grade_m = re.search(r"i am in (?:grade|year|class) (\w+)", msg)
    if grade_m:
        memory["grade"] = grade_m.group(1)

    return memory

# ─────────────────────────────────────────────
#  BUILD PERSONALISED RESPONSE
# ─────────────────────────────────────────────

FALLBACK_RESPONSES = [
    "Hmm, I am still learning! 🤔 Could you try asking in a different way? I know maths, english and science! 📚",
    "Ooh that is a tricky one! 🧐 Try asking me about maths, english or science and I will do my best! 🌟",
    "I am not sure about that one yet! 😅 Ask me something about numbers, words or nature! 🌿",
    "Great question! 🤩 I am still growing my knowledge. Try asking about maths, english or science! 📖",
    "I am learning new things every day just like you! 🌱 Try a maths or science question! 🔬",
]

_fallback_counter = 0

def get_fallback():
    global _fallback_counter
    response = FALLBACK_RESPONSES[_fallback_counter % len(FALLBACK_RESPONSES)]
    _fallback_counter += 1
    return response

def personalise(answer, user_memory):
    """Inject the child's name into the answer if we know it."""
    name = user_memory.get("name")
    if name and name.lower() not in answer.lower():
        # Add name greeting to start of answer randomly
        import random
        greetings = [
            f"Great question, {name}! 🌟 ",
            f"Hey {name}! 😊 ",
            f"Oh {name}, I love that question! 🎉 ",
            f"Nice one, {name}! ⭐ ",
        ]
        answer = random.choice(greetings) + answer
    return answer

# ─────────────────────────────────────────────
#  EMOTION DETECTION
# ─────────────────────────────────────────────

EMOTIONS = {
    "happy": {
        "keywords": ["happy", "excited", "great", "awesome", "wonderful", "amazing", "love", "yay", "yesss", "cool", "fun", "brilliant"],
        "response_boost": "😊 I am so glad you are having fun! "
    },
    "sad": {
        "keywords": ["sad", "upset", "angry", "mad", "frustrated", "hate", "terrible", "awful", "worst", "bad", "poor"],
        "response_boost": "😔 I am sorry you are feeling down. Remember, you are doing great! Keep going! 💪 "
    },
    "confused": {
        "keywords": ["confused", "don't understand", "difficult", "hard", "stuck", "help", "lost", "what", "how", "why"],
        "response_boost": "🤔 That is okay! Let me explain it step by step. "
    },
    "bored": {
        "keywords": ["bored", "boring", "dull", "nothing", "whatever", "meh", "blah"],
        "response_boost": "😋 Ooh, let me find something super interesting for you! "
    }
}

def detect_emotion(message):
    """Detect user's emotion from message text."""
    msg_lower = message.lower()
    
    for emotion, data in EMOTIONS.items():
        for keyword in data["keywords"]:
            if keyword in msg_lower:
                return emotion
    
    return None

def get_emotion_aware_fallback(emotion):
    """Return emotion-specific fallback response."""
    emotion_fallbacks = {
        "happy": [
            "That is wonderful! 🎉 Let me find something even more exciting! ",
            "Your enthusiasm is amazing! 🌟 Try asking me about maths, science or english! ",
        ],
        "sad": [
            "I am here to help cheer you up! 💙 Ask me something fun to learn! ",
            "You are stronger than you think! 🌱 Learning new things will make you feel better! ",
        ],
        "confused": [
            "Let me try to explain it differently! 🎓 Ask me something specific! ",
            "I will break it down into smaller steps! 📖 What would you like to know? ",
        ],
        "bored": [
            "Alright, let me surprise you with something cool! 🚀 ",
            "How about something fun? Try asking me a tricky maths or science question! 🧪 ",
        ]
    }
    
    if emotion in emotion_fallbacks:
        return random.choice(emotion_fallbacks[emotion])
    return get_fallback()

def generate_response(user_message, user_memory):
    """Main function: takes user message + memory dict, returns reply string + metadata."""
    math_result = detect_math_expression(user_message)
    if math_result:
        return build_math_response(math_result, user_memory), None, True, "math"

    emotion = detect_emotion(user_message)
    answer, topic, confidence = find_best_answer(user_message)

    if answer and confidence > 0.3:
        reply = personalise(answer, user_memory)
        answer_found = True
    else:
        reply = get_emotion_aware_fallback(emotion)
        answer_found = False

    return reply, emotion, answer_found, topic

def should_ask_to_teach(user_message, answer_found):
    """Determine if we should ask user to teach the bot."""
    question_indicators = ["?", "what", "how", "why", "when", "where", "which", "is", "are", "can", "could", "should"]
    msg_lower = user_message.lower()
    
    is_question = any(indicator in msg_lower for indicator in question_indicators)
    return not answer_found and is_question and len(user_message) > 5
