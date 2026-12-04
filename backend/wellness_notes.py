"""Small, reviewed public education additions; never sent to Gemini."""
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
    "protein": Passage("Protein in food", "https://medlineplus.gov/ency/article/002467.htm", "MedlinePlus",
            "Protein provides amino acids that your body uses to build and repair its cells. Beans, lentils, peas, nuts, seeds and soy foods are examples of plant protein sources. Other sources include eggs, dairy, fish and meat. A varied diet can provide protein from several foods; a supplement is not a requirement for everyone."),
    "fiber": Passage("Dietary fiber", "https://medlineplus.gov/dietaryfiber.html", "MedlinePlus",
            "Dietary fiber is a type of carbohydrate found in plant foods. Whole grains, fruits, vegetables, beans, nuts and seeds provide fiber. Fiber supports bowel regularity. If you are increasing fiber, adding it gradually and drinking enough water can make the change easier to tolerate."),
    "iron": Passage("Iron in food", "https://ods.od.nih.gov/factsheets/Iron-Consumer/", "NIH Office of Dietary Supplements",
            "Your body uses iron to make hemoglobin, the protein that carries oxygen in red blood cells. Food sources include beans, lentils, iron-fortified cereals, lean meat and seafood. Pairing plant sources with vitamin C foods such as citrus or peppers can improve absorption. Symptoms or blood tests that suggest low iron should be discussed with a clinician rather than self-treating with supplements."),
}
