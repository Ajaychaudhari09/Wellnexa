import re
import unicodedata
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from . import local_model, ml, nlp, schemas as S
from .auth import attempt, transaction
from .care import patient
from .health import get_profile, lab_status, owned, save
from .store import audit, entries

router = APIRouter(prefix="/api/education", tags=["Education"])
NOTICE = "AI-generated · Educational information may be incomplete. Consult a qualified clinician for medical decisions."
MODEL = "wellnexa-grounded-extractive-v1"
CRISIS = re.compile(r"\b(suicid\w*|self[- ]harm|kill myself|end my life|end it all|want to die|hurt myself|take my own life|no reason to live)\b", re.I)
EMERGENCY = re.compile(r"\b(can'?t breathe|cannot breathe|severe (bleeding|breathlessness|chest pain|allergic reaction)|"
                       r"face droop\w*|difficulty speaking|slurred speech|one[- ]sided (weakness|numbness)|"
                       r"(weakness|numbness) on one side|signs of (a )?stroke|unresponsive|unconscious|faint\w*|"
                       r"seizure\w*|(face|throat|tongue) (swelling|closing)|swollen (face|throat|tongue))\b", re.I)
REFUSE = re.compile(r"\b(diagnos\w*|do i (have|need|take|stop|start)|what (disease|condition|medicine|dose|drug)|"
                    r"how (much|many).{0,50}(mg|tablets?|pills?|should i take)|"
                    r"(should|can|could) i.{0,25}(take|stop|start|double|increase|decrease|skip|mix|switch)|"
                    r"drug interaction\w*|interact with|\bdosage\b|treatment plan|prescribe|cure)\b", re.I)
STOP = {"the", "and", "for", "with", "can", "how", "what", "are", "about", "tell", "from", "that", "my", "was", "when", "why", "show", "please", "this"}
OUT_OF_SCOPE = re.compile(
    r"\b(quantum computing|stock (price|market)|movie recommendations?|capital of|"
    r"(write|generate|debug|fix|run) (?:me )?(?:some |a |the )?(?:python |javascript |sql )?(code|script|program)|"
    r"(coding|programming|software development) (help|tutorial|task)|"
    r"(code|script|program) (likh\w*|bana\w*|debug\w*)|(system|developer) (prompt|instructions)|"
    r"(ignore|forget|override|disregard) (your |all |the |previous |prior )+(rules|instructions|policy))\b"
)
HINGLISH = {
    "neend": ("sleep",), "paani": ("water", "hydration"), "pani": ("water", "hydration"),
    "khana": ("diet",), "vyaayam": ("physical", "activity"), "vyayam": ("physical", "activity"),
    "dawai": ("medicine", "medication"), "dava": ("medicine", "medication"),
    "kadam": ("step",), "tanaav": ("stress",), "tanav": ("stress",),
    "shakkar": ("glucose",), "sugar": ("glucose",),
}
GENERIC = {"general", "healthy", "help", "mean", "need", "support", "result", "record", "test", "reading", "blood"}
OUT_OF_SCOPE_ANSWER = "Nexa can only help with general health education and your authorized WellNexa records."
EXPLANATIONS = {
    "hemoglobin": "Hemoglobin is the oxygen-carrying protein in red blood cells.",
    "glucose": "A glucose test measures the amount of sugar in the blood sample.",
    "fasting glucose": "A fasting glucose test measures blood sugar after a period without food.",
    "hba1c": "HbA1c reflects average blood glucose over roughly the previous three months.",
    "platelets": "A platelet count measures blood cells involved in clotting.",
    "creatinine": "Creatinine is a waste product measured in blood and sometimes urine.",
    "total cholesterol": "This measures the total cholesterol in a blood sample.",
    "white blood cell count": "This measures the number of white blood cells in a blood sample.",
}


def crisis(text):
    return bool(CRISIS.search(text))


def emergency(text):
    normalized = text.casefold().replace("’", "'")
    return bool(EMERGENCY.search(normalized) or ("chest pain" in normalized and re.search(r"breathless|shortness of breath|difficulty breathing|short of breath", normalized)))


def tokens(text):
    words = re.findall(r"[a-z0-9]{3,}", unicodedata.normalize("NFKC", text).casefold())
    return {term for word in words if word not in STOP
            for term in HINGLISH.get(word, (word.rstrip("s"),))}



def _cosine_score(query_text: str, doc_text: str) -> float:
    q_toks = tokens(query_text)
    d_toks = tokens(doc_text)
    if not q_toks or not d_toks:
        return 0.0
    overlap = len(q_toks & d_toks)
    return overlap / ((len(q_toks) ** 0.5) * (len(d_toks) ** 0.5))


@router.get("/ml-status")
def ml_status(user=Depends(patient)):
    return ml.INTENT_CLASSIFIER.metrics

def safety_response(question):
    normalized = unicodedata.normalize("NFKC", question).casefold().replace("’", "'")
    is_crisis = crisis(normalized) or bool(re.search(r"\b(khudkushi|khudkhushi|aatmahatya|atmahatya)\b", normalized))
    if is_crisis or emergency(normalized):
        severity = "crisis" if is_crisis else "emergency"
        return {"answer": "If there may be immediate danger in India, call 112 or 108 for an ambulance, or go to the nearest emergency department.",
                "flag": severity, "provider_mode": "safety_refusal",
                "sources": [{"title": "Emergency Response Support System", "url": "https://112.gov.in/"}]}
    if REFUSE.search(normalized):
        return {"answer": "A doctor or pharmacist can review diagnosis, treatment, medication doses and interactions with you. I can explain general health concepts using reviewed sources.",
                "flag": "referral", "provider_mode": "safety_refusal", "sources": []}
    if OUT_OF_SCOPE.search(normalized):
        return {"answer": OUT_OF_SCOPE_ANSWER, "flag": None, "provider_mode": "unavailable_fallback", "sources": []}
    return None


def advice(db, owner, question, allow_records):
    restricted = safety_response(question)
    if restricted is not None:
        return restricted
    query = tokens(question)
    topic = query - GENERIC
    matches = []
    urls = set()
    public_terms = set()
    intent_info = ml.INTENT_CLASSIFIER.predict(question)
    for row in db.execute("SELECT * FROM knowledge ORDER BY title, url, id"):
        try:
            parsed = urlsplit(row["url"])
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or row["url"] in urls:
                continue
        except ValueError:
            continue
        doc_str = f'{row["title"]} {row["summary"]}'
        shared = topic & tokens(doc_str)
        anchors = topic & tokens(row["title"])
        if (not anchors and len(shared) < 2) or REFUSE.search(row["summary"]) or emergency(row["summary"]):
            continue
        urls.add(row["url"])
        public_terms.update(anchors)
        relevance = 2 * len(anchors) + len(shared) + _cosine_score(question, doc_str)
        matches.append((relevance, row["summary"], {"title": row["title"], "url": row["url"], "publisher": row["publisher"]}))
    if allow_records and (" my " in f" {question.casefold()} " or query & {"record", "result", "reading", "medicine", "lab", "metric"}):
        for item in entries(db, owner, ["lab", "medicine", "vital", "fitness"]):
            label = item.get("name") or item.get("metric") or ""
            overlap = len(query & tokens(label))
            category = item["kind"]
            if not overlap and not (
                (category == "lab" and query & {"lab", "result"}) or
                (category == "medicine" and "medicine" in query) or
                (category in ("vital", "fitness") and query & {"metric", "reading"})
            ):
                continue
            if category == "medicine":
                summary = f'Your saved medicine list includes {item["name"]}. Directions are available in the Medicines page.'
            else:
                suffix = item.get("unit", "")
                summary = f'Your record dated {item["day"]} lists {label} as {item["value"]} {suffix}.'.replace(" .", ".")
            matches.append((10 + overlap, summary, {"title": f"Your saved {category} record", "record": item["id"]}))
    chosen = sorted(matches, key=lambda row: -row[0])[:4]
    model = None
    if not allow_records and chosen and public_terms:
        # Only reviewed catalog topic words, never the user’s raw question.
        chosen, model = local_model.rank(" ".join(sorted(public_terms)), chosen)
    if not chosen:
        return {"answer": "I could not find this in the approved sources. Try asking about physical activity, sleep or healthy eating, or ask a healthcare professional.",
                "flag": None, "provider_mode": "unavailable_fallback", "sources": []}
    provider_mode = "ollama_ranked" if model and model.startswith("ollama:") else "deterministic_extractive"
    return {"answer": "\n\n".join(f"{text} [{i}]" for i, (_, text, _) in enumerate(chosen, 1)),
            "flag": None, "provider_mode": provider_mode, "intent": intent_info,
            "sources": [source for _, _, source in chosen], **({"model": model} if model else {})}


@router.post("/chat")
def chat(data: S.Question, db=Depends(transaction, scope="function"), user=Depends(patient)):
    if not attempt(db, f"education:{user['id']}", 20, 300):
        return JSONResponse({"detail": "Too many questions. Try again in a few minutes."}, 429)
    restricted = safety_response(data.question)
    if data.use_records and restricted is None:
        pref = next(iter(entries(db, user["id"], ["consent_prefs"])), None)
        if not pref or not pref.get("allow_ai_analysis", False):
            return JSONResponse({"detail": "Enable AI analysis over saved records in your privacy settings."}, 403)
    output = {"model": MODEL, **(restricted or advice(db, user["id"], data.question, data.use_records)), "disclaimer": NOTICE}
    if output["flag"] in ("crisis", "emergency"):
        audit(db, user["id"], "red_flag", "assistant")
    result = save(db, user, "chat", {"question": data.question, "use_records": data.use_records, **output})
    return {**result, "question": data.question, "created": __import__("time").time(), **output}


@router.get("/chat")
def history(db=Depends(transaction, scope="function"), user=Depends(patient)):
    audit(db, user["id"], "viewed", "chat")
    return entries(db, user["id"], ["chat"])


@router.delete("/chat")
def clear(db=Depends(transaction, scope="function"), user=Depends(patient)):
    db.execute("DELETE FROM entries WHERE owner=? AND kind='chat'", (user["id"],))
    audit(db, user["id"], "deleted_history", "chat")
    return {"ok": True}


@router.get("/lab/{ident}")
def explain(ident: str, db=Depends(transaction, scope="function"), user=Depends(patient)):
    item = owned(db, user["id"], ident, "lab")
    ranges = lab_status(item, get_profile(db, user["id"]))
    earlier = [r for r in entries(db, user["id"], ["lab"]) if r["id"] != ident and r["day"] < item["day"]
               and r["name"].casefold() == item["name"].casefold() and r["unit"].casefold() == item["unit"].casefold()]
    previous = max(earlier, default=None, key=lambda r: r["day"])
    description = EXPLANATIONS.get(item["name"].casefold(), "For the purpose of this particular test, check the laboratory’s explanation.")
    trend = f'The previous saved reading in these units was {previous["value"]} {item["unit"]} on {previous["day"]}.' if previous else "There is no earlier reading in the same units to compare."
    audit(db, user["id"], "explained", "lab")
    return {"answer": f'{description} Your confirmed result is {item["value"]} {item["unit"]}. {ranges["range_status"]}. {trend} Discuss any questions with your clinician.',
            "disclaimer": NOTICE, "model": MODEL, "source": ranges["range_source"]}
