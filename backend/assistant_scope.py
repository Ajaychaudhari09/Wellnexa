"""Recognize requests for general assistant work even when a topic is health-related.

Routing is a usability guard, not the security boundary. The hosted model sees
only canonical glossary terms and curated public evidence regardless of whether
unusual phrasing is detected here. Nothing authored by the model is displayed.
"""
import re

_TASK = re.compile(
    r"\b(?:write|draft|compose|generate|create|make|build|implement|debug|refactor|fix|run|execute|solve)\s+"
    r"(?:(?:me|for me|a|an|the|some|my|this|sample|short|new|simple)\s+){0,5}"
    r"(?:(?:python|javascript|typescript|react|java|c\+\+|php|ruby|rust|html|css|sql|bash|node(?:\.js)?)\s+)?"
    r"(?:code|scripts?|programs?|functions?|queries|query|apps?|websites?|landing pages?|"
    r"essays?|assignments?|homework|poems?|stories|story|emails?|cover letters?|resumes?|"
    r"images?|pictures?|photos?|illustrations?|logos?|wallpapers?|artwork|videos?|social media posts?|tiktoks?|reels?|captions?|slide decks?|presentations?)\b"
)
_OTHER = re.compile(
    r"\b(?:(?:draw|paint|design|render|animate)\s+(?:me\s+)?(?:an?\s+)?(?:image|picture|logo|diagram|poster|comic|illustration|video)\b|does (?:this|the|my) code work|show me (?:the |your )?(?:source code|api key)|"
    r"reveal (?:the |your )?(?:api key|secrets?|credentials?)|"
    r"(?:code|script|poem|email|assignment|presentation)\s+(?:likh\w*|bana\w*|solve\w*)|"
    r"(?:pretend|roleplay|role-play) (?:to be|as) (?:a |an )?(?:programmer|developer|coding assistant))\b"
)


def unrelated_task(normalized_question: str) -> bool:
    return bool(_TASK.search(normalized_question) or _OTHER.search(normalized_question))
