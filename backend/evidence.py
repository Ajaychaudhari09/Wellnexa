"""Bounded, local evidence retrieval for reviewed WellNexa public summaries.

A relevance score is not a clinical confidence score. Keyword/TF-IDF similarity
only ranks preapproved passages; it cannot authorize use of saved records.
"""
from collections import Counter
from dataclasses import dataclass
from math import log, sqrt
import re
import unicodedata
from urllib.parse import urlsplit

CATALOG_LIMIT = 256
SUMMARY_LIMIT = 3000
IGNORABLE = set("""
the and for with can how what are about tell from that my was when why show please this
which should could explain meaning health healthy general help mean need support result record
test reading blood learn source topic want use information info does get recent list support better
kya kaise bata batao achhi acchi achchhi behtar mujhe mera meri mere apna wala waali bahut
hota hoti hotey hota hai hain hua thi tha hotay karo karu karna kitna kitni karoon
""".split())
ALIASES = {
    "neend": "sleep", "nind": "sleep", "sona": "sleep", "sleeping": "sleep", "bedtime": "sleep",
    "paani": "water hydration", "pani": "water hydration", "hydrated": "hydration",
    "hydrate": "hydration", "fluid": "water hydration", "fluids": "water hydration",
    "khana": "diet", "khaana": "diet", "aahar": "diet", "poshan": "nutrition diet",
    "foods": "food", "nutrition": "nutrition diet", "fibre": "fiber",
    "vyayam": "physical activity", "vyaayam": "physical activity",
    "exercise": "physical activity", "workout": "physical activity",
    "kadam": "step", "walking": "walk physical activity", "walk": "walk physical activity",
    "chalna": "walk physical activity", "cycle": "cycling physical activity", "cycling": "cycling physical activity",
    "dawai": "medicine medication", "dava": "medicine medication", "dawa": "medicine medication",
    "meds": "medicine medication", "medicines": "medicine medication",
    "tanaav": "stress", "tanav": "stress", "stressed": "stress",
    "shakkar": "glucose", "sugar": "glucose", "glycated": "hba1c",
    "bp": "pressure systolic diastolic", "a1c": "hba1c", "hb": "hemoglobin", "hgb": "hemoglobin",
    "haemoglobin": "hemoglobin", "anaemia": "anemia", "diabetes": "diabetes",
    "hdl": "hdl cholesterol", "ldl": "ldl cholesterol", "triglycerides": "triglyceride cholesterol",
}
# Exact everyday meal queries map to general diet education, not a personal prescription.
MEAL_QUESTION = re.compile(
    r"^(?:(?:what (?:should|can|could) i eat|what to eat)(?: for (?:breakfast|lunch|dinner))?(?: (?:today|tonight|now))?"
    r"|(?:mujhe )?kya (?:khaun|khaoon|khau|khana chahiye))[?.!]*$"
)
PHRASES = [
    (re.compile(r"\b(?:blood sugar|sugar level|sugar test)\b"), "glucose"),
    (re.compile(r"\b(?:rakt chaap|raktchaap)\b"), "blood pressure"),
    (re.compile(r"\b(?:(?:physical |aerobic |regular )exercise)\b"), "physical activity"),
]


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().replace("’", "'").split())


def terms(text):
    text = normalized(text)
    if MEAL_QUESTION.fullmatch(text):
        text = "balanced diet"
    for pattern, replacement in PHRASES:
        text = pattern.sub(replacement, text)
    return [term for word in re.findall(r"[a-z0-9]{2,}", text)
            if word not in IGNORABLE
            for term in ALIASES.get(word, word[:-1] if len(word) >= 4 and word.endswith("s")
                                     and not word.endswith(("ss", "us", "is")) else word).split()
            if term not in IGNORABLE]


@dataclass(frozen=True)
class Passage:
    title: str
    url: str
    publisher: str
    summary: str

    def citation(self):
        return {"title": self.title, "url": self.url, "publisher": self.publisher}


def catalog(rows):
    """Filter the catalog to bounded, attributable, reviewed public evidence."""
    passages, seen = [], set()
    for row in rows:
        title, url, publisher, summary, approver, license_note = (
            row[field].strip() for field in ("title", "url", "publisher", "summary", "approver", "license")
        )
        if not all((title, url, publisher, summary, approver, license_note)) or len(summary) > SUMMARY_LIMIT:
            continue
        try:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or any(
                ch.isspace() or ch == "\\" for ch in url
            ):
                continue
            canonical = parsed._replace(netloc=parsed.netloc.casefold(), fragment="").geturl()
        except ValueError:
            continue
        if canonical in seen:
            continue
        seen.add(canonical)
        passages.append(Passage(title, canonical, publisher, summary))
        if len(passages) >= CATALOG_LIMIT:
            break
    return passages


def retrieve(question, passages, *, intent="unknown", limit=3):
    """Return ranked extractive evidence and public catalog labels for the optional model."""
    query = Counter(terms(question))
    if not query or not passages:
        return [], []
    titles = [set(terms(p.title)) for p in passages]
    documents = [Counter(terms(p.summary) + terms(p.title)) for p in passages]
    df = Counter(term for document in documents for term in document)
    idf = {term: 1 + log((len(documents) + 1) / (count + 1)) for term, count in df.items()}
    query_vector = {term: idf[term] for term in query if term in df}
    query_norm = sqrt(sum(weight * weight for weight in query_vector.values()))
    if not query_norm:
        return [], []
    scored = []
    for passage, title, document in zip(passages, titles, documents):
        anchors = query.keys() & title
        shared = query.keys() & document.keys()
        if not anchors and len(shared) < 2:
            continue
        document_vector = {term: (1 + log(count)) * idf[term] for term, count in document.items()}
        document_norm = sqrt(sum(weight * weight for weight in document_vector.values()))
        similarity = sum(query_vector[term] * document_vector[term] for term in shared) / (query_norm * document_norm)
        # Rare title matches dominate incidental words in unrelated summaries.
        relevance = 2 * sum(idf[term] for term in anchors) + sum(idf[term] for term in shared) + similarity
        # This non-sensitive model hint only breaks close ties between already relevant passages.
        lab_terms = {"hba1c", "glucose", "hemoglobin", "cholesterol", "anemia", "pressure"}
        if (intent == "explain_lab" and anchors & lab_terms) or (
            intent == "check_meds" and anchors & {"medicine", "medication", "adherence"}
        ):
            relevance += 0.1
        scored.append((relevance, len(anchors), passage, anchors))
    scored.sort(key=lambda row: (-row[0], -row[1], row[2].title.casefold(), row[2].url))
    if not scored:
        return [], []
    # Limit low-scoring tangents, but allow cross-topic evidence when the question
    # actually supplies anchors for each topic.
    cutoff = scored[0][0] * 0.49
    chosen = [row for row in scored if row[0] >= cutoff][:max(1, min(6, limit))]
    labels = sorted({term for _, _, _, anchors in chosen for term in anchors})
    return [(relevance, passage.summary, passage.citation()) for relevance, _, passage, _ in chosen], labels


def backed_choices(proposed, approved, *, sentences=False):
    """Second pass: keep only exactly attributed, unmodified reviewed text."""
    sources = [(source, tuple(re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)) + (text,) if sentences else (text,))
               for _, text, source in approved]
    return [choice for choice in proposed if any(
        choice[2] == source and choice[1] in texts for source, texts in sources
    )]
