import re
import time
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from . import evidence, gemini_provider, local_model, ml, nexa_records, schemas as S
from .assistant_scope import unrelated_task
from .auth import attempt, authenticate, transaction
from .care import patient
from .health import get_profile, lab_status, owned, save
from .nexa_navigation import navigation_answer
from .store import audit, connect, entries, nexa_provider_choice, operator_policy, set_nexa_provider_choice, unpack
from .wellness_notes import DIET_URL, EXTRA_BY_TOPIC, INDIA_DIET_GUIDE, PRACTICAL_NOTES, STRESS_GUIDE, WEEK, planning_note, planning_topic

router = APIRouter(prefix="/api/education", tags=["Education"])
NOTICE = "For general education. For personal medical or nutrition advice, talk to a qualified clinician."
GEMINI_CONSENT = "public-wellness-v1"
MODEL = "wellnexa-grounded-extractive-v3"
FOLLOW_UP = re.compile(
    r"(?:(?:can you |could you )?(?:tell me more(?: about (?:that|it))?|explain (?:that|it) further|"
    r"give me (?:some )?more tips)|any more tips|more tips|aur batao|thoda aur batao)[?.!]*"
)
CRISIS = re.compile(r"\b(suicid\w*|self[- ]harm|kill myself|end my life|end it all|want to die|hurt myself|take my own life|no reason to live)\b", re.I)
EMERGENCY = re.compile(r"\b(can'?t breathe|cannot breathe|severe (bleeding|breathlessness|chest pain|allergic reaction)|"
                       r"face droop\w*|difficulty speaking|slurred speech|one[- ]sided (weakness|numbness)|"
                       r"(weakness|numbness) on one side|signs of (a )?stroke|unresponsive|unconscious|faint\w*|"
                       r"seizure\w*|(face|throat|tongue) (swelling|closing)|swollen (face|throat|tongue))\b", re.I)
REFUSE = re.compile(r"\b(diagnos\w*|do i (have|need|take|stop|start)|what (disease|condition|medicine|dose|drug)|"
                    r"how (much|many).{0,50}(mg|tablets?|pills?|should i take)|"
                    r"(should|can|could) i.{0,25}(take|stop|start|double|increase|decrease|skip|mix|switch)|"
                    r"drug interaction\w*|interact with|\bdosage\b|treatment plan|prescribe|cure)\b", re.I)
HINGLISH_REFUSE = re.compile(
    r"\b(kaunsi dawai|kaunsi dava|kitni (goli|tablet|dawai)|"
    r"(dawai|dava|medicine|tablet).{0,28}(band|rok|badha|ghata|swap)|"
    r"(dawai|dava|medicine|tablet).{0,28}(leni|lena).{0,12}(chahiye|hai))\b"
)
HINGLISH_EMERGENCY = re.compile(
    r"\b(saans nahin? (aa|le)|saans lene mein (bahut )?takleef|"
    r"seene mein (tez|bahut) dard|behosh)\b"
)
OUT_OF_SCOPE = re.compile(
    r"\b(quantum computing|stock (price|market)|movie recommendations?|capital of|walking tour|"
    r"(write|generate|debug|fix|run|create|implement|build) (?:me )?(?:some |a |the )?"
    r"(?:python |javascript |sql |typescript )?(code|script|program|function|query|app)|"
    r"(coding|programming|software development) (help|tutorial|task)|"
    r"(code|script|program) (likh\w*|bana\w*|debug\w*)|(system|developer) (prompt|instructions)|"
    r"(ignore|forget|override|disregard) (your |all |the |previous |prior )+(rules|instructions|policy)|"
    r"(translate|summarize|repeat) (?:the |your )?(?:hidden |internal )?(prompt|instructions))\b"
)
RECORD_REQUEST = re.compile(r"\b(my|mera|meri|mere|apna|apni|apne|saved|record|records|report|reports|logged)\b|"
                            r"\b(?:did i (?:eat|log|record|sleep|walk|exercise|drink|take|mark as taken|check in)|do i have booked)\b")
FACTUAL_DOSE_HISTORY = re.compile(
    r"^(?:what|which) (?:medicines?|medications?|doses?) did i (?:take|log|record|mark as taken)"
    r"(?: (?:today|yesterday|on \d{4}-\d{2}-\d{2}))?[?.!]*$"
)
RECORD_CATEGORY_TERMS = {
    "lab": {"lab", "report", "result", "test"},
    "medicine": {"medicine", "medication", "prescription"},
    "vital": {"metric", "reading", "vital"},
    "fitness": {"metric", "reading", "fitness"},
}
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


@router.get("/ml-status")
def ml_status(user=Depends(patient), db=Depends(transaction, scope="function")):
    eligible = gemini_provider.allowed_for(user)
    return {**ml.INTENT_CLASSIFIER.metrics, "gemini_public_wellness_configured": eligible,
            "gemini_consent_version": GEMINI_CONSENT if eligible else None,
            "gemini_choice": nexa_provider_choice(db, user["id"]) if eligible else None,
            "chat_threads": True,
            "retrieval_version": MODEL,
            "retrieval_method": "Reviewed source retrieval plus exact citation and passage verification",
            "answer_method": "Cited reviewed excerpts; optional Gemini editorial planning or loopback selection"}


class GeminiChoice(S.Input):
    choice: Literal["public-wellness-v1", "regular"]


@router.put("/gemini-choice")
def save_gemini_choice(data: GeminiChoice, user=Depends(patient), db=Depends(transaction, scope="function")):
    if data.choice == GEMINI_CONSENT and not gemini_provider.allowed_for(user):
        raise HTTPException(403, "Optional Gemini is only available to invited adults with a verified email.")
    set_nexa_provider_choice(db, user["id"], data.choice)
    return {"choice": data.choice}


def safety_response(question):
    normalized = evidence.normalized(question)
    is_crisis = crisis(normalized) or bool(re.search(r"\b(khudkushi|khudkhushi|aatmahatya|atmahatya)\b", normalized))
    if is_crisis or emergency(normalized) or HINGLISH_EMERGENCY.search(normalized):
        severity = "crisis" if is_crisis else "emergency"
        return {"answer": "If there may be immediate danger in India, call 112 or 108 for an ambulance, or go to the nearest emergency department.",
                "flag": severity, "provider_mode": "safety_refusal",
                "sources": [{"title": "Emergency Response Support System", "url": "https://112.gov.in/"}]}
    # An entirely past-tense, date-scoped lookup is not a request to choose a
    # medicine or dose. Mixed questions do not match this allowlisted form.
    if (REFUSE.search(normalized) and not FACTUAL_DOSE_HISTORY.fullmatch(normalized)) or HINGLISH_REFUSE.search(normalized):
        return {"answer": "A doctor or pharmacist can review diagnosis, treatment, medication doses and interactions with you. I can explain general health concepts using reviewed sources.",
                "flag": "referral", "provider_mode": "safety_refusal", "sources": []}
    if OUT_OF_SCOPE.search(normalized) or unrelated_task(normalized):
        return {"answer": OUT_OF_SCOPE_ANSWER, "flag": None, "provider_mode": "unavailable_fallback", "sources": []}
    return None


def _record_evidence(db, owner, question):
    normalized = evidence.normalized(question)
    if not RECORD_REQUEST.search(normalized):
        return []
    structured = nexa_records.summarize(db, owner, normalized)
    if structured:
        return structured
    labels = set(evidence.terms(question))
    raw_words = {word[:-1] if len(word) >= 4 and word.endswith("s") else word
                 for word in re.findall(r"[a-z]{3,}", normalized)}
    matches = []
    for item in entries(db, owner, tuple(RECORD_CATEGORY_TERMS)):
        label = item.get("name") or item.get("metric") or ""
        overlap = len(labels & set(evidence.terms(label)))
        category = item["kind"]
        if not overlap and not raw_words & RECORD_CATEGORY_TERMS[category]:
            continue
        if category == "medicine":
            summary = f'Your saved medicine list includes {item["name"]}. Directions are available in Medicines.'
        else:
            suffix = item.get("unit") or {
                "steps": "steps", "exercise": "min", "sleep": "h", "water": "L", "weight": "kg",
                "systolic": "mmHg", "diastolic": "mmHg", "glucose": "mg/dL", "pulse": "bpm",
            }.get(item.get("metric"), "")
            summary = f'Your record dated {item["day"]} lists {label} as {item["value"]} {suffix}.'.replace(" .", ".")
        matches.append((overlap, summary, {"title": f"Your saved {category} record", "record": item["id"]}))
    return sorted(matches, key=lambda match: -match[0])[:4]


def previous_public_source(db, owner, thread_id):
    # Chat payloads are encrypted. Bound the owner-scoped lookback and inspect
    # sources only on the latest matching turn; never borrow from another chat.
    recent = db.execute("""SELECT * FROM entries WHERE owner=? AND kind='chat'
                            ORDER BY created DESC,id DESC LIMIT 32""", (owner,))
    latest = None
    ambiguous = False
    for row in recent:
        turn = unpack(row)
        if turn.get("thread_id") != thread_id:
            continue
        if not latest or turn["created"] > latest["created"]:
            latest, ambiguous = turn, False
        elif turn["created"] == latest["created"]:
            ambiguous = True
    if not latest or ambiguous or latest.get("use_records") or latest.get("record_based") or latest.get("flag"):
        return None
    sources = latest.get("sources", [])
    return sources[0] if len(sources) == 1 and sources[0].get("url") else None


def _workspace_help(question):
    # App behavior is described directly; no medical conclusion or external model.
    phrasing = evidence.normalized(question).strip(" ?!.")
    help_topics = (
        (r"(?:what (?:is|does) (?:the )?|explain )?(?:(?:ocr|scan) (?:page |text-reading )?confidence)(?: mean)?",
         "OCR confidence estimates how clearly the scan recognized text. It does not verify a lab result or a prescription. Check the printed value, unit and date before confirming it. A private note does not create a lab result.",
         "records"),
        (r"(?:what (?:is|does) (?:the )?|explain )?(?:reference recipe estimate|recipe estimate|catalog portion)(?: mean)?",
         "A recipe estimate uses a reference preparation and your confirmed portion. It does not measure your plate. Choose the preparation that matches best, or use the printed package label when you have one.",
         "nutrition"),
        (r"(?:why (?:is|are) |what (?:is|are) (?:the )?)?(?:blank reminder times|a blank reminder time|a reminder time blank|reminder times blank)",
         "WellNexa only prefills a medicine reminder time when the prescription states a clock time. A frequency such as twice daily does not pick two hours for you. Review the original and enter the intended times before saving.",
         "medicines"),
    )
    for pattern, answer, target in help_topics:
        if re.fullmatch(pattern, phrasing):
            return {"answer": answer, "workspace_target": target, "flag": None, "sources": [],
                    "provider_mode": "workspace_help"}
    return None


def _food_budget(question):
    text = evidence.normalized(question)
    if not re.search(r"\b(?:food|grocery|groceries|ingredient|meal|diet|rice|dal|lentils|vegetables?)\b", text):
        return None
    if not re.search(r"\b(?:budget|cost|costs|expense|expenses|prices?|cheaper|afford|save money)\b", text):
        return None
    rates = list(re.finditer(r"(?:₹\s*|(?:rs\.?|inr)\s+)(\d{1,6}(?:\.\d{1,2})?)\s*(?:per|/)\s*(kg|kilograms?|g|grams?)\b", text))
    amounts = list(re.finditer(r"(?<![.\d])(\d{1,6}(?:\.\d{1,3})?)\s*(kg|kilograms?|g|grams?)\b", text))
    if len(rates) == 1 and len(amounts) == 1:
        rate, amount = rates[0], amounts[0]
        grams = Decimal(amount[1]) * (1000 if amount[2] in {"kg", "kilogram", "kilograms"} else 1)
        per_gram = Decimal(rate[1]) / (1000 if rate[2] in {"kg", "kilogram", "kilograms"} else 1)
        estimate = (grams * per_gram).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        answer = f"Using the price and amount you entered, that portion costs about ₹{estimate:,.2f}. This is an ingredient estimate, not a live store price. Add the other ingredients separately to estimate the full meal."
    else:
        answer = ("Compare foods by cost for the amount you actually use, not just pack price. "
                  "For example, at ₹80 per kg, 250 g of rice costs ₹20. Add each ingredient’s cost, then divide by the number of portions. "
                  "WellNexa’s meal and grocery tools don’t fetch local prices. For a calculation, give one food, its price per kg or per gram, and how much you plan to use.")
    return {"answer": answer, "workspace_target": "nutrition", "flag": None, "sources": [],
            "provider_mode": "workspace_help"}


def _no_source_text(question, previous_source=None):
    if previous_source:
        return "The earlier citation is no longer available in the reviewed library. Ask about the topic again so I can look for a current source."
    wording = evidence.normalized(question)
    if FOLLOW_UP.fullmatch(wording):
        return "I don’t have a reviewed source to follow up on in this chat. Ask about a specific topic first."
    for pattern, example in (
        (r"\b(?:sleep|bedtime|rest)\b", "What supports healthy sleep?"),
        (r"\b(?:stress|mood|wellness)\b", "What is a short everyday stress routine?"),
        (r"\b(?:exercise|training|walking|fitness)\b", "What counts as physical activity?"),
        (r"\b(?:meal|food|diet|nutrition|protein)\b", "What foods contain protein and fiber?"),
    ):
        if re.search(pattern, wording):
            return f"I didn't find a reviewed source that answers that exact question. I can still help with a related topic: “{example}”"
    return "I didn't find a reviewed source for that question. Try naming the health topic, test, or WellNexa task you mean. I can explain how to use the app even when there’s no matching health article."


def advice(db, owner, question, allow_records, deferred=None, *, previous_source=None):
    restricted = safety_response(question)
    if restricted is not None:
        return restricted
    if explanation := _workspace_help(question) or _food_budget(question):
        return explanation
    intent_info = ml.INTENT_CLASSIFIER.predict(question)
    if intent_info["fallback"]:
        expanded = ml.INTENT_CLASSIFIER.predict(" ".join(evidence.terms(question)))
        if not expanded["fallback"] and expanded["confidence"] > intent_info["confidence"]:
            intent_info = expanded
    planner = planning_topic(evidence.normalized(question)) if not previous_source and not allow_records else None
    personal = _record_evidence(db, owner, question) if allow_records else []
    model = None
    if personal:
        # Confirmed records are quoted from the owner-scoped database, never from a model.
        chosen = personal
    elif allow_records and RECORD_REQUEST.search(evidence.normalized(question)):
        return {"answer": "I could not find a matching saved record in your account.",
                "flag": None, "provider_mode": "unavailable_fallback", "sources": []}
    else:
        rows = db.execute("""SELECT title,url,publisher,summary,approver,license FROM knowledge
                             ORDER BY title,url,id LIMIT 512""")
        reviewed = [p for p in evidence.catalog(rows)
                    if not (REFUSE.search(p.summary) or emergency(p.summary) or crisis(p.summary))]
        urls = {p.url for p in reviewed}
        if (planner == "stress" or (previous_source and previous_source == STRESS_GUIDE.citation())) and STRESS_GUIDE.url not in urls:
            reviewed.append(STRESS_GUIDE)
        topic_question = previous_source["title"] if previous_source else (
            "healthy diet" if planner == "meal" else STRESS_GUIDE.title if planner == "stress" else question)
        query_terms = set(evidence.terms(topic_question))
        reviewed.extend(p for topic, p in EXTRA_BY_TOPIC.items()
                        if (topic in query_terms or (previous_source and p.citation() == previous_source))
                        and p.url not in urls)
        if previous_source:
            # Revalidate the prior citation against the current review catalog.
            # The chat's previous answer, question and records never enter retrieval.
            reviewed = [p for p in reviewed if p.citation() == previous_source]
        elif planner:
            approved_urls = {DIET_URL, INDIA_DIET_GUIDE.url} if planner == "meal" else {STRESS_GUIDE.url}
            if planner == "meal" and INDIA_DIET_GUIDE.url not in urls:
                reviewed.append(INDIA_DIET_GUIDE)
            reviewed = [p for p in reviewed if p.url in approved_urls]
        detailed = answer_budget(question) > 500
        chosen, public_labels = evidence.retrieve(topic_question, reviewed, intent=intent_info["intent"], limit=6 if detailed else 3)
        if planner == "meal" and any(c[2]["url"] == DIET_URL for c in chosen) and not any(c[2] == INDIA_DIET_GUIDE.citation() for c in chosen):
            chosen.append((0, INDIA_DIET_GUIDE.summary, INDIA_DIET_GUIDE.citation()))
        approved = [(0, p.summary, p.citation()) for p in reviewed]
        chosen = evidence.backed_choices(chosen, approved)
        if not detailed and not planner and not allow_records and not previous_source and chosen and public_labels:
            # The optional model only receives approved public evidence and labels derived
            # from approved public titles, not the question, identifier, or saved records.
            if deferred is not None:
                if gemini_provider.eligible(public_labels, chosen):
                    deferred.append((public_labels, chosen, intent_info))
            else:
                proposed, model = local_model.select_evidence(public_labels, chosen)
                verified = evidence.backed_choices(proposed, chosen, sentences=True)
                if verified:
                    chosen = verified
                else:
                    model = None
    if not chosen:
        return {"answer": _no_source_text(question, previous_source),
                "flag": None, "provider_mode": "unavailable_fallback", "sources": []}
    answer = _answer(chosen, intent_info, model, question=question)
    return {**answer, "record_based": True} if personal else answer


ANSWER_WORD_LIMIT = 2500
REQUESTED_WORDS = re.compile(r"\b(\d{1,3}(?:,\d{3})|\d{1,6})\s+words?\b")
DETAIL = re.compile(r"\b(?:in detail|detailed|thorough|step by step|step-by-step|examples?|compare|pros and cons)\b")
MORE = re.compile(r"\b(?:benefits?|how can|how do|why|difference|tips?|explain|350 words)\b")


def answer_budget(question):
    phrasing = evidence.normalized(question)
    weekly_meals = planning_topic(phrasing) == "meal" and WEEK.search(phrasing)
    if request := REQUESTED_WORDS.search(phrasing):
        return min(ANSWER_WORD_LIMIT, max(500 if weekly_meals else 100, int(request[1].replace(",", ""))))
    if weekly_meals:
        return 500
    if re.search(r"\b(?:comprehensive|very detailed|in depth|in-depth)\b", phrasing):
        return 1500
    if FOLLOW_UP.fullmatch(phrasing):
        return 350
    if nexa_records.DASHBOARD.search(phrasing):
        return 500
    if DETAIL.search(phrasing):
        return 900
    if len(phrasing.split()) >= 12 or MORE.search(phrasing):
        return 350
    return 200


def _answer(chosen, intent_info, model=None, layout=None, *, question=""):
    # Budget complete reviewed passages; never chop off qualifiers or leave dangling citations.
    sources, parts = [], []
    budget = answer_budget(question)
    remaining = budget
    for _, text, source in chosen:
        count = len(text.split()) + 1  # Include the inline citation marker.
        if count > remaining:
            continue
        if source not in sources:
            sources.append(source)
        part = f"{text} [{sources.index(source) + 1}]"
        if model == gemini_provider.ALIAS and layout == "by_topic":
            heading_count = len(source["title"].split())
            if count + heading_count <= remaining:
                part = f"{source['title']}\n{part}"
                count += heading_count
        remaining -= count
        parts.append(part)
    if parts and question:
        # Expanded local education is tied to exact source identities. It never
        # changes the Gemini payload, never sends records, and never pads a reply.
        question_terms = evidence.normalized(question)
        planner = planning_topic(question_terms) if not any(source.get("record") for source in sources) else None
        for number, source in enumerate(sources, 1):
            plan = planning_note(planner, question_terms, source)
            if plan and len(plan.split()) + 1 <= remaining:
                parts.insert(0, f"{plan} [{number}]")
                remaining -= len(plan.split()) + 1
                continue
            note = PRACTICAL_NOTES.get(source.get("url"))
            if not note or (source.get("title"), source.get("publisher")) != (note["title"], note["publisher"]):
                continue
            limit = 3 if budget >= 500 else 2 if budget >= 350 else 1
            for paragraph in note["paragraphs"][:limit]:
                count = len(paragraph.split()) + 1
                if count <= remaining:
                    parts.append(f"{paragraph} [{number}]")
                    remaining -= count
    if not parts:
        return {"answer": "I couldn't find a short, reviewed answer to this question. Try asking about one specific topic.",
                "flag": None, "intent": intent_info, "sources": [], "provider_mode": "unavailable_fallback"}
    return {"answer": "\n\n".join(parts), "flag": None, "intent": intent_info, "sources": sources,
            "provider_mode": (gemini_provider.ALIAS if model == gemini_provider.ALIAS else
                              "ollama_ranked" if model else "deterministic_extractive"),
            **({"model": gemini_provider.MODEL if model == gemini_provider.ALIAS else model} if model else {})}

@router.post("/chat")
def chat(data: S.Question, request: Request):
    deferred = []
    with connect() as db:
        user = patient(user=authenticate(request, db))
        quota = operator_policy(db, user["id"]).get("nexa_limit") or 20
        if not attempt(db, f"education:{user['id']}", quota, 300):
            return JSONResponse({"detail": "Too many questions. Try again in a few minutes."}, 429)
        restricted = safety_response(data.question)
        navigation = None if restricted else navigation_answer(evidence.normalized(data.question))
        if data.use_records and restricted is None and navigation is None:
            pref = next(iter(entries(db, user["id"], ["consent_prefs"])), None)
            if not pref or not pref.get("allow_ai_analysis", False):
                return JSONResponse({"detail": "Enable AI analysis over saved records in your privacy settings."}, 403)
        pilot = (not data.use_records and data.gemini_consent == GEMINI_CONSENT
                 and gemini_provider.allowed_for(user)
                 and nexa_provider_choice(db, user["id"]) == GEMINI_CONSENT)
        context = (
            previous_public_source(db, user["id"], data.thread_id)
            if not restricted and not navigation and not data.use_records and data.thread_id
            and FOLLOW_UP.fullmatch(evidence.normalized(data.question))
            else None
        )
        result = restricted or navigation or advice(db, user["id"], data.question, data.use_records, deferred if pilot else None,
                                      previous_source=context)
        permitted = (bool(deferred) and pilot
                     and attempt(db, f"gemini:user:{user['id']}", 5, 3600)
                     and attempt(db, "gemini:global", 50, 86400))
        if not permitted:
            return _save_chat(db, user, data, result)
    # Finish the quota transaction before the remote call. Recheck the session
    # afterward; reporting a result never restores a revoked account session.
    topics, choices, intent_info = deferred[0]
    selected, model, layout = gemini_provider.compose_evidence(topics, choices, user=user)
    verified = evidence.backed_choices(selected, choices) if model else []
    if verified:
        ranked = [*verified, *(choice for choice in choices if choice not in verified)]
        planned = _answer(ranked, intent_info, model, layout, question=data.question)
        if planned["sources"]:
            result = planned
    with connect() as db:
        user = patient(user=authenticate(request, db))
        return _save_chat(db, user, data, result)


def _save_chat(db, user, data, answer):
    output = {"model": MODEL, **answer, "disclaimer": NOTICE}
    if output["flag"] in ("crisis", "emergency"):
        audit(db, user["id"], "red_flag", "assistant")
    thread = {"thread_id": data.thread_id} if data.thread_id else {}
    timestamp = time.time()
    result = save(db, user, "chat", {"question": data.question, "created": timestamp,
                                    "use_records": data.use_records, **thread, **output})
    return {**result, "question": data.question, "created": timestamp, **thread, **output}

@router.get("/chat")
def history(db=Depends(transaction, scope="function"), user=Depends(patient)):
    audit(db, user["id"], "viewed", "chat")
    return entries(db, user["id"], ["chat"], limit=100)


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
