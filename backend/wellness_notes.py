"""Small, reviewed public education additions; never sent to Gemini."""
import re

from .evidence import Passage

PRACTICAL_NOTES = {
    "https://www.who.int/news-room/fact-sheets/detail/healthy-diet": {
        "title": "Healthy diet",
        "publisher": "World Health Organization",
        "paragraphs": (
            "One practical way to start is to combine a whole-grain food, a vegetable or fruit, and a protein-rich food you enjoy. For example, dal, a whole-wheat roti and seasonal vegetables can be a simple meal. These are examples, not a prescription or a required portion size.",
            "Vary your choices over the week: try different vegetables, fruits, beans and whole grains instead of relying on one food. Prefer minimally processed foods most of the time, and look for less added sugar and salt when comparing similar packaged options.",
            "A balanced diet can fit different budgets and cultural preferences. Build around locally available foods and change one habit at a time. If you have an allergy, a medical condition that affects what you can eat, or a prescribed diet, use advice tailored to you by a qualified clinician.",
        ),
    },
    "https://www.cdc.gov/sleep/about/index.html": {
        "title": "About sleep",
        "publisher": "Centers for Disease Control and Prevention",
        "paragraphs": (
            "Start by keeping a consistent wake-up and bedtime. Make your room quiet, cool and comfortable. Try switching off screens before bed and moving caffeine earlier in the day. Avoid a large meal or alcohol close to bedtime.",
            "If you want to see what changes help, keep a simple diary of your sleep and wake times, nighttime awakenings, naps and caffeine. If poor sleep persists or regularly affects your day, bring the diary to a healthcare professional rather than trying to diagnose yourself.",
        ),
    },
    "https://www.who.int/news-room/fact-sheets/detail/physical-activity": {
        "title": "Physical activity",
        "publisher": "World Health Organization",
        "paragraphs": (
            "Movement is not limited to organized workouts. Walking for a trip, cycling, playing a sport or doing active household tasks can all count. If you are currently inactive, a short, manageable activity that fits into your day is a reasonable place to begin.",
            "Think about both moving more and sitting less. A walk during a break or an activity with a friend can make it easier to repeat. Increase time or intensity gradually as it suits you, and adapt activities to your abilities and health needs.",
        ),
    },
    "https://www.cdc.gov/healthy-weight-growth/water-healthier-drinks/index.html": {
        "title": "Hydration and water intake",
        "publisher": "Centers for Disease Control and Prevention",
        "paragraphs": (
            "Keeping a refillable bottle nearby and drinking water with meals can make it easier to remember. Water needs can vary with activity, temperature and individual circumstances. Follow your clinician’s instructions if they have set a personal fluid limit.",
        ),
    },
}

EXTRA_BY_TOPIC = {
    "diabetes": Passage("Diabetes overview", "https://medlineplus.gov/diabetes.html", "MedlinePlus",
            "Diabetes involves blood glucose staying too high because the body makes too little insulin, does not use it well, or both. "
            "The main types are type 1, type 2 and gestational diabetes."),
    "creatinine": Passage("Creatinine test", "https://medlineplus.gov/lab-tests/creatinine-test/", "MedlinePlus",
            "Creatinine is a waste product that the kidneys remove from the blood. A creatinine test helps a clinician evaluate kidney function alongside other information."),
    "protein": Passage("Protein in food", "https://medlineplus.gov/ency/article/002467.htm", "MedlinePlus",
            "Protein provides amino acids that your body uses to build and repair its cells. Beans, lentils, peas, nuts, seeds and soy foods are examples of plant protein sources. Other sources include eggs, dairy, fish and meat. A varied diet can provide protein from several foods; a supplement is not a requirement for everyone."),
    "fiber": Passage("Dietary fiber", "https://medlineplus.gov/dietaryfiber.html", "MedlinePlus",
            "Dietary fiber is a type of carbohydrate found in plant foods. Whole grains, fruits, vegetables, beans, nuts and seeds provide fiber. Fiber supports bowel regularity. If you are increasing fiber, adding it gradually and drinking enough water can make the change easier to tolerate."),
    "iron": Passage("Iron in food", "https://ods.od.nih.gov/factsheets/Iron-Consumer/", "NIH Office of Dietary Supplements",
            "Your body uses iron to make hemoglobin, the protein that carries oxygen in red blood cells. Food sources include beans, lentils, iron-fortified cereals, lean meat and seafood. Pairing plant sources with vitamin C foods such as citrus or peppers can improve absorption. Symptoms or blood tests that suggest low iron should be discussed with a clinician rather than self-treating with supplements."),
}

MEAL_PLAN = re.compile(r"\b(?:(?:meal|diet|food) (?:plans?|planner|planning)|plan (?:my |some |a day of )?meals|(?:breakfast|lunch|dinner) ideas)\b")
WEEK = re.compile(r"\b(?:(?:7|seven)[ -]days?|(?:one|1)[ -]week|a week|weekly)\b")
MEAL_REQUEST = re.compile(r"^(?:(?:please|can you|could you) )?(?:prepare|make|create|give|suggest|build|plan|design|draft)\b.{0,60}\b(?:diet|meals?|menu)\b")
WELLNESS_PLAN = re.compile(r"\b(?:(?:mental wellness|stress|calming|self-care|grounding) (?:plans?|routine|exercise)|"
                           r"(?:manage|cope with|ease) (?:everyday |daily |my )?stress|mental wellness check-in)\b")
DIET_URL = "https://www.who.int/news-room/fact-sheets/detail/healthy-diet"
INDIA_DIET_GUIDE = Passage(
    "Dietary Guidelines for Indians",
    "https://www.nin.res.in/dietaryguidelines/pdfjs/locale/DGI24thJune2024fin.pdf",
    "ICMR–National Institute of Nutrition",
    "The Indian dietary guidelines recommend choosing a variety of foods across groups. "
    "Examples include vegetables, fruits, whole grains, pulses, beans, nuts and seeds; plain curd is another option.",
)
STRESS_GUIDE = Passage(
    "Doing What Matters in Times of Stress",
    "https://www.who.int/publications/i/item/9789240003927",
    "World Health Organization",
    "This WHO guide offers practical skills to practise for a few minutes a day to cope with everyday stress.",
)
REQUIRES_PERSONAL_DIET = re.compile(
    r"\b(?:allerg\w*|intolera\w*|celiac|coeliac|gluten[- ]free|diabet\w*|"
    r"kidney|renal|pregnan\w*|eating disorder|underweight|prescribed diet|fasting|"
    r"lose (?:weight|\d+)|rapid weight loss|calorie deficit|\d+\s*(?:kcal|calories))\b"
)


WEEK_MENU = (
    ("Vegetable poha and plain curd", "Moong dal, roti and bhindi", "Vegetable khichdi and cucumber raita"),
    ("Besan chilla and guava", "Rajma, rice and cabbage", "Tofu bhurji, roti and carrots"),
    ("Idli and sambar", "Chana, roti and cucumber", "Palak paneer or tofu and millet"),
    ("Oats, banana and plain curd", "Masoor dal, jowar roti and lauki", "Vegetable dalia and chickpeas"),
    ("Moong chilla and orange", "Vegetable pulao, chole and cucumber", "Mixed dal, roti and seasonal greens"),
    ("Vegetable upma and plain curd", "Gujarati dal, roti and tindora", "Ragi dosa and vegetable sambar"),
    ("Vegetable uttapam and sambar", "Kala chana, bajra roti and carrots", "Moong khichdi with beans and pumpkin"),
)


def planning_topic(question):
    if MEAL_PLAN.search(question) or MEAL_REQUEST.search(question):
        return "meal"
    if WELLNESS_PLAN.search(question):
        return "stress"
    return None


def planning_note(topic, question, source):
    if source.get("publisher") != "World Health Organization":
        return None
    if topic == "meal" and source.get("url") == DIET_URL and source.get("title") == "Healthy diet":
        if REQUIRES_PERSONAL_DIET.search(question):
            return "I can explain general food groups, but I can’t tailor a plan to a medical condition, allergy, or restrictive intake target. Follow your clinician’s or registered dietitian’s guidance."
        if WEEK.search(question):
            days = [f"Day {i} · Breakfast: {breakfast}. Lunch: {lunch}. Dinner: {dinner}."
                    for i, (breakfast, lunch, dinner) in enumerate(WEEK_MENU, 1)]
            return "\n\n".join([
                "7-day Indian vegetarian meal plan. This example uses WHO’s guidance on varied foods; it is not a WHO menu, a medical diet, or a calorie target.",
                *days,
                "Easy swaps: Use seasonal vegetables, any lentils you enjoy, or unsweetened fortified soy yogurt instead of curd. If you’re hungry between meals, fruit or roasted chana are simple options.",
                "Prep tip: Cook extra dal or chana when you have time. Reuse it in a different meal so you don’t have to cook everything from scratch.",
            ])
        return ("One-day meal plan example (plant-based): Breakfast: oats with fruit and plain fortified soy yogurt. "
                "Lunch: dal, whole-wheat roti and seasonal vegetables. Dinner: chickpeas with brown rice and mixed vegetables. "
                "Swap meals for familiar foods you tolerate. This is a starting point, not an individually prescribed diet or calorie target.")
    if topic == "stress" and source == STRESS_GUIDE.citation():
        return ("A short everyday stress check-in: Pause and notice what you’re feeling. Feel your feet on the floor and notice what you can see or hear. "
                "Choose one small action you can do next, or reach out to someone you trust. "
                "If stress keeps interfering with daily life, consider talking with a mental health professional. This is a coping exercise, not therapy.")
    return None
