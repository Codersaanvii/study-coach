from fastapi import APIRouter, HTTPException
from db.supabase import supabase
from services.spaced_rep import get_due_topics

router = APIRouter()

@router.get("/topics")
async def get_student_topics(student_id: str):
    """Fetches all topics and their prerequisites for the student."""
    try:
        # Fetch topics
        topics_res = supabase.table("topics").select("*").eq("student_id", student_id).execute()
        if not topics_res.data:
            return []
            
        topics = topics_res.data
        topic_ids = [t["id"] for t in topics]
        
        # Fetch prerequisites
        prereqs_res = supabase.table("topic_prerequisites") \
            .select("topic_id, prerequisite_id") \
            .in_("topic_id", topic_ids) \
            .execute()
            
        prereqs_by_topic = {}
        if prereqs_res.data:
            for prereq in prereqs_res.data:
                tid = prereq["topic_id"]
                pid = prereq["prerequisite_id"]
                if tid not in prereqs_by_topic:
                    prereqs_by_topic[tid] = []
                prereqs_by_topic[tid].append(pid)
                
        # Attach prerequisites to topics
        for topic in topics:
            topic["prerequisites"] = prereqs_by_topic.get(topic["id"], [])
            
        return topics
    except Exception as e:
        print(f"Error fetching student topics: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/student/weakspots")
async def get_student_weakspots(student_id: str):
    """Returns top 3 missed topics (requires 3+ completed sessions)."""
    try:
        # 1. Count completed sessions
        sessions_res = supabase.table("sessions") \
            .select("id") \
            .eq("student_id", student_id) \
            .not_.is_("ended_at", "null") \
            .execute()
            
        session_count = len(sessions_res.data) if sessions_res.data else 0
        if session_count < 3:
            return {
                "requires_more_sessions": True,
                "session_count": session_count,
                "weak_spots": []
            }
            
        # 2. Fetch topics sorted by error count descending
        topics_res = supabase.table("topics") \
            .select("*") \
            .eq("student_id", student_id) \
            .gt("error_count", 0) \
            .order("error_count", desc=True) \
            .limit(3) \
            .execute()
            
        return {
            "requires_more_sessions": False,
            "session_count": session_count,
            "weak_spots": topics_res.data if topics_res.data else []
        }
    except Exception as e:
        print(f"Error fetching student weakspots: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/schedule/today")
async def get_today_schedule(student_id: str):
    """Returns topics due for spaced repetition review today."""
    try:
        due_topics = get_due_topics(student_id)
        return due_topics
    except Exception as e:
        print(f"Error fetching today schedule: {e}")
        raise HTTPException(status_code=500, detail=str(e))
