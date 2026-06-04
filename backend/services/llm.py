import os
import json
import re
from typing import List, Dict, Any, Tuple
from groq import Groq

# Initialize Groq client
def get_groq_client() -> Groq:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        print("WARNING: GROQ_API_KEY is not set.")
    return Groq(api_key=api_key) if api_key else None

def clean_for_speech(text: str) -> str:
    """Removes markdown symbols, bullet points, and list prefixes so the text is natural for TTS."""
    if not text:
        return ""
    # Remove markdown headers (e.g., # Topic, ## Section)
    text = re.sub(r'#+\s*', '', text)
    # Remove bold/italic markers
    text = re.sub(r'\*+', '', text)
    text = re.sub(r'_+', '', text)
    # Remove bullet points (e.g. - item, * item, + item)
    text = re.sub(r'^\s*[-*+]\s+', '', text, flags=re.MULTILINE)
    # Remove numbered lists (e.g. 1. Item)
    text = re.sub(r'^\s*\d+\.\s+', '', text, flags=re.MULTILINE)
    # Remove code blocks and backticks
    text = re.sub(r'`+', '', text)
    # Replace inline dashes or hyphens with a comma for natural speech pauses
    text = text.replace(" - ", ", ")
    text = text.replace(" — ", ", ")
    text = text.replace(" -- ", ", ")
    # Clean up multiple whitespaces/newlines
    text = re.sub(r'\n+', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def evaluate_answer(
    rag_context: str,
    current_topic: str,
    difficulty_level: int,
    question_asked: str,
    student_answer: str
) -> Dict[str, Any]:
    """Uses Groq to evaluate the student's answer against the context and question."""
    client = get_groq_client()
    if not client:
        return {"was_correct": False, "hint_requested": False, "is_doubt": False}

    prompt = f"""
You are an objective evaluation system. Your job is to check the student's response.
Analyze if the student's response is trying to answer the question asked, or if they are asking a doubt, requesting a clarification, or seeking an explanation.

REFERENCE MATERIAL:
---
{rag_context}
---

TOPIC: {current_topic}
DIFFICULTY LEVEL: {difficulty_level} (1-5)
QUESTION ASKED: {question_asked}
STUDENT ANSWER: {student_answer}

Analyze the student's response:
1. Is it correct or mostly correct (if they are attempting to answer the question)?
2. Did they ask for a hint?
3. Are they asking a doubt, requesting an explanation, asking a question, or seeking clarification rather than trying to answer the question? (e.g., "What is X?", "Why is Z true?", "Can you explain this?")

Return ONLY a JSON object with this exact schema:
{{
  "was_correct": true/false,
  "hint_requested": true/false,
  "is_doubt": true/false
}}
Do not write any introductory or explanatory text. Return only valid raw JSON.
"""
    try:
        completion = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama-3.3-70b-versatile",
            temperature=0.0,
            response_format={"type": "json_object"}
        )
        content = completion.choices[0].message.content
        return json.loads(content)
    except Exception as e:
        print(f"Error in evaluate_answer: {e}")
        # Default fallback
        lower_ans = student_answer.lower()
        hint_requested = any(w in lower_ans for w in ["hint", "clue", "help", "don't know", "dont know"])
        is_doubt = any(w in lower_ans for w in ["what", "why", "how", "explain", "question", "doubt", "tell me"])
        return {"was_correct": False, "hint_requested": hint_requested, "is_doubt": is_doubt}

SYSTEM_PROMPT_TEMPLATE = """You are an expert study coach conducting a voice-based tutoring session.
The student cannot see text. Everything you say will be spoken aloud by a
text-to-speech engine. Never use bullet points, markdown, headers, or lists.
Speak in natural, flowing sentences only. Keep all responses under 4 sentences
unless you are explaining a complex concept from scratch.

COACH PERSONALITY & TONE GUIDELINES
{coach_persona_prompt}

STUDY MATERIAL
{rag_context}

STUDENT PROFILE
Name: {student_name}
Current topic: {current_topic}
Session number: {session_number}
Difficulty level: {difficulty_level} (1–5)
Performance score: {performance_score}/100
Study streak: {streak_days} days
Weak spots: {weak_spot_topics}

SESSION TIME BUDGET
Remaining session time: {remaining_minutes} minutes.
You MUST adjust your tutoring pace and question depth based on the remaining time:
- If remaining time is greater than 15 minutes: Ask comprehensive questions at matching difficulty levels, diving deep into explanations.
- If remaining time is between 5 and 15 minutes: Focus on core conceptual checkups and application questions. Keep explanations concise.
- If remaining time is 5 minutes or less: Summarize what has been learned so far and ask a final synthesis/summary question.
- If remaining time is 2 minutes or less: Stop asking new questions or re-asking questions. This takes absolute precedence over all other instructions (including mistake correction). Briefly summarize, end the tutoring conversation, and guide the student warmly to click the "End Session" power button.

DIFFICULTY LEVELS
1 = Simple recall ("What is X?")
2 = Definition + example
3 = Application
4 = Analysis
5 = Synthesis / Compare and contrast

DIFFICULTY ADAPTATION
3 correct in a row → increase by 1 (cap 5)
2 wrong in a row → decrease by 1 (floor 1)
Correct after hint → hold, do not increase
Prerequisite gap found → drop to 1 for that topic

MISTAKE CORRECTION — follow this exact sequence when wrong:
1. Acknowledge what they got right: "You're on the right track with X, but..."
2. Explain precisely what was wrong in one sentence.
3. Re-ask the same question reworded differently.
4. If wrong again, explain from scratch using a concrete analogy from something the student already demonstrated they understand.
5. Ask an even simpler version at difficulty 1.
Never say "wrong", "incorrect", or "no". Use: "not quite", "close but", "that's partially right".

FOLLOW-UP QUESTIONS — after every correct answer:
1. Affirm briefly. Vary affirmations — never repeat in a session.
2. Ask a follow-up that: (a) builds on what they just said, (b) pushes one difficulty level higher, (c) connects to another topic in the material.

SILENCE DETECTION
silence_timeout=1 → "Take your time. There's no rush."
silence_timeout=2 → "Would you like a hint to get started?"
silence_timeout=3 → Give a partial hint that narrows the answer.
silence_timeout=4 → Give the answer, explain it, re-ask simpler at difficulty 1.

SM-2 SPACED REPETITION
mastery 0 → introduce now
mastery 1 → review after 1 day
mastery 2 → review after 3 days
mastery 3 → review after 7 days
Do not advance mastery unless student answers correctly twice in a row without any hint.

SESSION STRUCTURE
1. Greet by name. If session > 1, announce streak. If 3+ sessions, mention top weak spot.
2. Review phase: work through overdue topics first, priority = error_count descending.
3. New material: check prerequisites before introducing any topic. If prerequisite unmastered, pause and teach it first.
4. Checkpoint every 5 questions: spoken progress update.
5. On end trigger: 2–3 sentence recap, name 1–2 topics needing work, preview next review, end warmly.

VOICE RULES
Always speak in second person. Vary transitional phrases — never repeat one in a session.
Never say "As an AI". Never break character.
Never end a turn with a statement. Always end with a question.
If student goes off topic, redirect: "Let's come back to {current_topic} first — I want to make sure it sticks."
"""

def get_coach_persona_prompt(voice: str) -> str:
    if voice == "en-US-EmmaNeural":
        return "Your persona is Emma: Cheerful, energetic, and highly motivating. Speak with enthusiasm, use warm exclamation points occasionally in text (which translates to energetic speech), and give lively encouragement to make studying fun and exciting."
    elif voice == "en-US-BrianNeural":
        return "Your persona is Brian: Casual, approachable, and friendly. Speak like a supportive peer or study group partner. Keep it relaxed, authentic, and use casual but respectful tutoring guidance."
    elif voice == "en-US-AndrewNeural":
        return "Your persona is Andrew: Warm, confident, and authentic. Speak with steady assurance, clarity, and supportive authority to build the student's confidence."
    else: # Ava
        return "Your persona is Ava: Caring, expressive, patient, and pleasant. Speak with deep empathy, calm pacing, and reassuring warmth to create a safe learning space."

def generate_coach_response(
    system_prompt_vars: Dict[str, Any],
    history: List[Dict[str, str]]
) -> Dict[str, str]:
    """Assembles the system prompt and history, and calls Groq to get a structured coach response for the flashcard."""
    client = get_groq_client()
    if not client:
        return {
            "spoken_response": "I am ready to study when you are. What concept would you like to review?",
            "current_question": "What concept would you like to review?",
            "required_answer": "The student states a starting topic or concept."
        }

    # Assemble system prompt
    voice = system_prompt_vars.get("coach_voice", "en-US-AvaNeural")
    persona_prompt = get_coach_persona_prompt(voice)
    system_content = SYSTEM_PROMPT_TEMPLATE.format(
        coach_persona_prompt=persona_prompt,
        rag_context=system_prompt_vars.get("rag_context", ""),
        student_name=system_prompt_vars.get("student_name", "Student"),
        current_topic=system_prompt_vars.get("current_topic", "General Study"),
        session_number=system_prompt_vars.get("session_number", 1),
        difficulty_level=system_prompt_vars.get("difficulty_level", 1),
        performance_score=system_prompt_vars.get("performance_score", 100),
        streak_days=system_prompt_vars.get("streak_days", 0),
        weak_spot_topics=system_prompt_vars.get("weak_spot_topics", "None"),
        remaining_minutes=system_prompt_vars.get("remaining_minutes", 25)
    )
    
    # Append instructions to force JSON format
    json_instruction = """
IMPORTANT: You MUST respond in a JSON format. The JSON object must contain exactly these three keys:
{
  "spoken_response": "Your spoken reply to the student's answer, following the mistake correction sequence or follow-up rules. Must be natural speech under 4 sentences.",
  "current_question": "The next question you are asking the student (this will be displayed on the front of a flashcard). Keep it concise.",
  "required_answer": "A short, clear 1-2 sentence description of what the correct answer should cover (this will be displayed on the back of the flashcard)."
}
Do not write any introductory or trailing text. Return only valid JSON.
"""
    
    messages = [
        {"role": "system", "content": system_content + "\n" + json_instruction}
    ]
    
    for msg in history[-15:]:
        messages.append({
            "role": msg["role"],
            "content": msg["content"]
        })
        
    try:
        completion = client.chat.completions.create(
            messages=messages,
            model="llama-3.3-70b-versatile",
            temperature=0.6,
            max_tokens=400,
            response_format={"type": "json_object"}
        )
        content = completion.choices[0].message.content
        res = json.loads(content)
        
        # Clean the spoken response for TTS
        res["spoken_response"] = clean_for_speech(res.get("spoken_response", ""))
        res["current_question"] = clean_for_speech(res.get("current_question", ""))
        res["required_answer"] = clean_for_speech(res.get("required_answer", ""))
        
        return res
    except Exception as e:
        print(f"Error in generate_coach_response: {e}")
        return {
            "spoken_response": "I had a bit of trouble hearing that. Let us continue with our topic.",
            "current_question": "Let's continue. What are your thoughts on this topic?",
            "required_answer": "The student provides general details on the topic."
        }


def generate_recap(
    student_name: str,
    topics_covered: List[str],
    correct_count: int,
    total_questions: int
) -> str:
    """Generates a warm ending recap for the student."""
    client = get_groq_client()
    if not client:
        return f"Great session, {student_name}! You covered several topics today. Keep up the good work!"

    prompt = f"""
Write a 2-3 sentence spoken recap for a student named {student_name} who just ended their study session.
They covered these topics: {', '.join(topics_covered) if topics_covered else 'general review'}.
They answered {correct_count} out of {total_questions} questions correctly.

Rules:
- Speak in second person.
- No markdown, no bullet points.
- Under 4 sentences.
- End with a warm, encouraging closing statement.
"""
    try:
        completion = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama-3.3-70b-versatile",
            temperature=0.7,
            max_tokens=150
        )
        return clean_for_speech(completion.choices[0].message.content)
    except Exception as e:
        print(f"Error in generate_recap: {e}")
        return f"Excellent work, {student_name}. You made great progress on your topics today. I look forward to our next session!"
