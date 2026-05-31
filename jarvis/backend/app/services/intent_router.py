import re
from typing import Any

def route_intent(text: str) -> dict[str, Any]:
    """
    Lightweight, fast intent classifier that avoids LLM calls for simple queries.
    Returns a dictionary with 'intent' and any extracted entities.
    Returns {'intent': 'agent'} if no deterministic match is found.
    """
    text = text.lower().strip()
    
    # 1. Weather Intent
    weather_match = re.search(r'(?:weather|temperature)\s+(?:in|for|at|of)?\s*([a-z\s]+)', text)
    if weather_match:
        city = weather_match.group(1).strip()
        if city and city not in ["the", "a"]:
            return {"intent": "weather", "city": city}

    # 2. Time Intent
    time_match = re.search(r'(?:what\'s|what is|tell me)\s+(?:the\s+)?time\s+(?:in|for)?\s*([a-z\s]+)', text)
    if time_match:
        location = time_match.group(1).strip()
        return {"intent": "time", "location": location}
    
    if "time" in text and ("what" in text or "current" in text):
        return {"intent": "time", "location": None}

    # 3. Greetings
    if text in ["hi", "hello", "hey", "hey jarvis", "hi jarvis", "hello jarvis"]:
        return {"intent": "greeting"}

    # 4. Calculator
    calc_match = re.search(r'(?:what is|calculate)\s+([\d\s\+\-\*\/\.\(\)]+)', text)
    if calc_match:
        expr = calc_match.group(1).strip()
        # Ensure it actually has numbers and operators
        if re.search(r'\d', expr) and re.search(r'[\+\-\*\/]', expr):
            return {"intent": "calculator", "expression": expr}

    return {"intent": "agent"}
