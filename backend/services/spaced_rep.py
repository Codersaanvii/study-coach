import datetime
from typing import List, Dict, Any
from db.supabase import supabase

def get_due_topics(student_id: str) -> List[Dict[str, Any]]:
    """Retrieves all topics for a student that are due for review.
    
    Topics are due if next_review_due is null or in the past.
    Priority is given to topics with higher error counts.
    """
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    
    try:
        res = supabase.table("topics") \
            .select("*") \
            .eq("student_id", student_id) \
            .or_(f"next_review_due.is.null,next_review_due.lte.{now_iso}") \
            .order("error_count", desc=True) \
            .execute()
        return res.data if res.data else []
    except Exception as e:
        print(f"Error fetching due topics: {e}")
        return []

def update_after_answer(topic_id: str, was_correct: bool, hint_used: bool) -> Dict[str, Any]:
    """Updates a topic's SM-2 spaced repetition state after an answer.
    
    Rules:
    - mastery 0: introduce now (next due now)
    - mastery 1: review after 1 day
    - mastery 2: review after 3 days
    - mastery 3: review after 7 days
    - Do not advance mastery unless student answers correctly twice in a row without any hint.
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    
    # 1. Fetch current topic state
    res = supabase.table("topics").select("*").eq("id", topic_id).execute()
    if not res.data:
        raise ValueError(f"Topic {topic_id} not found.")
        
    topic = res.data[0]
    mastery = topic.get("mastery_level", 0)
    streak = topic.get("correct_streak", 0)
    error_cnt = topic.get("error_count", 0)
    
    if was_correct:
        if hint_used:
            # Correct after hint -> hold mastery, reset streak to 0 (since they needed help)
            streak = 0
        else:
            # Correct without hint -> increment streak
            streak += 1
            if streak >= 2:
                # Advance mastery level (cap at 3)
                mastery = min(mastery + 1, 3)
                streak = 0  # Reset streak to require another 2 for next level
    else:
        # Incorrect -> reset streak, increment error count, and decrease mastery
        streak = 0
        error_cnt += 1
        mastery = max(mastery - 1, 0)

    # Calculate next review due date based on mastery level
    if mastery == 0:
        # Review immediately/today
        next_due = now
    elif mastery == 1:
        next_due = now + datetime.timedelta(days=1)
    elif mastery == 2:
        next_due = now + datetime.timedelta(days=3)
    elif mastery == 3:
        next_due = now + datetime.timedelta(days=7)
    else:
        next_due = now + datetime.timedelta(days=1)
        
    update_data = {
        "mastery_level": mastery,
        "correct_streak": streak,
        "error_count": error_cnt,
        "last_reviewed": now.isoformat(),
        "next_review_due": next_due.isoformat()
    }
    
    updated_res = supabase.table("topics").update(update_data).eq("id", topic_id).execute()
    return updated_res.data[0] if updated_res.data else {}
