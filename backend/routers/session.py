import base64
import datetime
from typing import Dict, Any, List, Optional
from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel

from db.supabase import supabase
from services.spaced_rep import get_due_topics, update_after_answer
from services.llm import evaluate_answer, generate_coach_response, generate_recap
from services.tts import synthesize

router = APIRouter()

# In-memory cache for session states (as fallback if client does not send it back)
SESSIONS_CACHE: Dict[str, Dict[str, Any]] = {}

class SessionStartRequest(BaseModel):
    student_id: str
    selected_topic_id: str
    duration_minutes: int
    coach_voice: Optional[str] = "en-US-AvaNeural"
    session_mode: Optional[str] = "quiz"

class SessionRespondRequest(BaseModel):
    session_id: str
    transcript: str = ""
    silence_timeout: Optional[int] = None
    session_state: Optional[Dict[str, Any]] = None

class SessionEndRequest(BaseModel):
    session_id: str
    session_state: Optional[Dict[str, Any]] = None

def get_next_topic_for_student(student_id: str) -> Optional[Dict[str, Any]]:
    """Determines the next topic to study based on SM-2 review queue and prerequisite hierarchy."""
    # 1. Fetch due topics (sorted by error count descending)
    due_topics = get_due_topics(student_id)
    
    # 2. Check for prerequisites of due topics
    all_topics_res = supabase.table("topics").select("*").eq("student_id", student_id).execute()
    all_topics_by_id = {t["id"]: t for t in all_topics_res.data} if all_topics_res.data else {}
    
    for due_topic in due_topics:
        # Fetch prerequisites for this due topic
        prereqs_res = supabase.table("topic_prerequisites") \
            .select("prerequisite_id") \
            .eq("topic_id", due_topic["id"]) \
            .execute()
            
        prereq_ids = [p["prerequisite_id"] for p in prereqs_res.data] if prereqs_res.data else []
        
        # Check if any prerequisite is not mastered (mastery_level < 3)
        for pid in prereq_ids:
            prereq_topic = all_topics_by_id.get(pid)
            if prereq_topic and prereq_topic.get("mastery_level", 0) < 3:
                # Prerequisite is not mastered! Pause and teach this prerequisite first
                print(f"Prerequisite {prereq_topic['title']} is unmastered for topic {due_topic['title']}. Pausing to teach prerequisite.")
                return prereq_topic
                
        # If all prerequisites are mastered, return this due topic
        return due_topic

    # 3. If no due topics, find any unintroduced topics (mastery_level = 0)
    unintroduced = [t for t in all_topics_by_id.values() if t.get("mastery_level", 0) == 0]
    if unintroduced:
        return unintroduced[0]

    # 4. If everything is introduced and reviewed, pick the one with lowest mastery or error_count
    all_topics = list(all_topics_by_id.values())
    if all_topics:
        all_topics.sort(key=lambda x: (x.get("mastery_level", 0), -x.get("error_count", 0)))
        return all_topics[0]
        
    return None

def get_rag_context_for_topic(topic_id: str) -> str:
    """Retrieves all PDF text chunks associated with a specific topic."""
    try:
        res = supabase.table("chunks").select("text").eq("topic_id", topic_id).execute()
        if res.data:
            return "\n\n".join([chunk["text"] for chunk in res.data])
    except Exception as e:
        print(f"Error fetching RAG context: {e}")
    return "No additional study material found for this topic."

@router.post("/session/start")
async def start_session(req: SessionStartRequest):
    try:
        student_id = req.student_id
        
        # Validate minimum duration limit
        if req.duration_minutes < 25:
            raise HTTPException(status_code=400, detail="Study sessions must be at least 25 minutes long.")
            
        # Fetch student details
        student_res = supabase.table("students").select("*").eq("id", student_id).execute()
        if not student_res.data:
            raise HTTPException(status_code=404, detail="Student not found.")
        student = student_res.data[0]
        
        # Fetch the manually selected topic
        topic_res = supabase.table("topics").select("*").eq("id", req.selected_topic_id).execute()
        if not topic_res.data:
            raise HTTPException(status_code=404, detail="Selected topic not found.")
        topic = topic_res.data[0]
            
        # Get weak spots for system prompt (for greeting references)
        weak_spots_res = supabase.table("topics") \
            .select("title") \
            .eq("student_id", student_id) \
            .gt("error_count", 0) \
            .order("error_count", desc=True) \
            .limit(2) \
            .execute()
        weak_spot_titles = [t["title"] for t in weak_spots_res.data] if weak_spots_res.data else []
        weak_spots_str = ", ".join(weak_spot_titles) if weak_spot_titles else "None"
        
        # Insert session record
        session_res = supabase.table("sessions").insert({
            "student_id": student_id,
            "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "questions_asked": 0,
            "correct_answers": 0,
            "topics_covered": [topic["id"]],
            "difficulty_progression": [1]
        }).execute()
        
        if not session_res.data:
            raise HTTPException(status_code=500, detail="Failed to create session record.")
        session_id = session_res.data[0]["id"]
        
        # Build session state object
        session_state = {
            "session_id": session_id,
            "student_id": student_id,
            "current_topic": topic["title"],
            "current_topic_id": topic["id"],
            "difficulty_level": 1,
            "silence_count": 0,
            "consecutive_correct": 0,
            "consecutive_wrong": 0,
            "questions_asked": 0,
            "correct_answers": 0,
            "conversation_history": [],
            "topics_covered": [topic["id"]],
            "difficulty_progression": [1],
            "duration_minutes": req.duration_minutes,
            "coach_voice": req.coach_voice,
            "session_mode": req.session_mode,
            "start_time": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        
        # Prepare system prompt variables
        rag_context = get_rag_context_for_topic(topic["id"])
        session_number = (student.get("total_sessions", 0) or 0) + 1
        
        sys_vars = {
            "rag_context": rag_context,
            "student_name": student["name"],
            "current_topic": topic["title"],
            "session_number": session_number,
            "difficulty_level": 1,
            "performance_score": 100,
            "streak_days": student.get("streak_days", 0),
            "weak_spot_topics": weak_spots_str,
            "remaining_minutes": req.duration_minutes,
            "coach_voice": req.coach_voice,
            "session_mode": req.session_mode
        }
        
        # Generate welcoming speech + first question/explanation
        if req.session_mode == "teaching":
            start_instruction_text = f"Begin the session. Greet me warmly. Since this is session number {session_number}, introduce yourself, mention my streak of {student.get('streak_days', 0)} days if session is greater than 1. Then, introduce the topic '{topic['title']}' and explain the first core concept of this topic clearly and concisely using the STUDY MATERIAL. Do not ask a quiz question yet. End by asking me if I have any doubts or if I am ready to proceed."
        else:
            start_instruction_text = f"Begin the session. Greet me warmly. Since this is session number {session_number}, introduce yourself, mention my streak of {student.get('streak_days', 0)} days if session is greater than 1. Then ask me the first question about the topic '{topic['title']}' at difficulty level 1."

        start_instruction = {
            "role": "user",
            "content": start_instruction_text
        }
        
        coach_res = generate_coach_response(sys_vars, [start_instruction])
        spoken_text = coach_res["spoken_response"]
        current_q = coach_res["current_question"]
        req_ans = coach_res["required_answer"]
        
        # Save to history
        session_state["conversation_history"].append({"role": "assistant", "content": spoken_text})
        session_state["current_question_text"] = current_q
        session_state["required_answer_text"] = req_ans
        
        # Generate TTS audio
        audio_bytes = await synthesize(spoken_text, speed="+10%", voice=req.coach_voice)
        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
        
        # Cache the state
        SESSIONS_CACHE[session_id] = session_state
        
        return {
            "audio_b64": audio_b64,
            "session_state": session_state,
            "current_question": current_q,
            "required_answer": req_ans
        }
    except Exception as e:
        print(f"Error in start_session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/session/respond")
async def respond_session(req: SessionRespondRequest):
    try:
        session_id = req.session_id
        
        # 1. Retrieve session state
        session_state = req.session_state or SESSIONS_CACHE.get(session_id)
        if not session_state:
            raise HTTPException(status_code=404, detail="Session state not found. Please start a session first.")
            
        student_id = session_state["student_id"]
        coach_voice = session_state.get("coach_voice", "en-US-AvaNeural")
        
        # Fetch student details
        student_res = supabase.table("students").select("*").eq("id", student_id).execute()
        if not student_res.data:
            raise HTTPException(status_code=404, detail="Student not found.")
        student = student_res.data[0]
        
        current_topic_id = session_state["current_topic_id"]
        current_topic = session_state["current_topic"]
        difficulty_level = session_state["difficulty_level"]
        
        # Calculate remaining time
        start_time_str = session_state.get("start_time")
        duration_mins = session_state.get("duration_minutes", 25)
        if start_time_str:
            start_time = datetime.datetime.fromisoformat(start_time_str.replace("Z", "+00:00"))
            elapsed_seconds = (datetime.datetime.now(datetime.timezone.utc) - start_time).total_seconds()
            elapsed_mins = elapsed_seconds / 60.0
            remaining_mins = max(duration_mins - elapsed_mins, 0.0)
        else:
            remaining_mins = duration_mins
        remaining_mins_rounded = round(remaining_mins, 1)
        
        # Fetch RAG context
        rag_context = get_rag_context_for_topic(current_topic_id)
        
        # Determine the last question asked
        last_question = ""
        for msg in reversed(session_state["conversation_history"]):
            if msg["role"] == "assistant":
                last_question = msg["content"]
                break
                
        # 2. Handle silence timeout trigger
        if req.silence_timeout is not None:
            silence_level = req.silence_timeout
            
            prompt_instruction = ""
            if silence_level == 1:
                prompt_instruction = "The student has been silent. Tell them: 'Take your time. There's no rush.'"
            elif silence_level == 2:
                prompt_instruction = "The student has been silent. Ask them: 'Would you like a hint to get started?'"
            elif silence_level == 3:
                prompt_instruction = f"The student has been silent. Based on the question '{last_question}', give them a partial hint that narrows the answer down without fully giving it away."
            else:  # level 4
                prompt_instruction = f"The student has been silent again. Provide the correct answer to the question '{last_question}', explain it briefly, and ask them a new simpler question on the same topic at difficulty level 1."
                # We count this as incorrect for SM-2
                update_after_answer(current_topic_id, was_correct=False, hint_used=True)
                session_state["consecutive_wrong"] += 1
                session_state["consecutive_correct"] = 0
                session_state["questions_asked"] += 1
                difficulty_level = max(difficulty_level - 1, 1)
                session_state["difficulty_level"] = difficulty_level
                
            history_input = session_state["conversation_history"] + [{"role": "user", "content": f"[System: {prompt_instruction}]"}]
            
            # Generate response
            weak_spots_res = supabase.table("topics").select("title").eq("student_id", student_id).gt("error_count", 0).order("error_count", desc=True).limit(2).execute()
            weak_spot_titles = [t["title"] for t in weak_spots_res.data] if weak_spots_res.data else []
            weak_spots_str = ", ".join(weak_spot_titles) if weak_spot_titles else "None"
            
            sys_vars = {
                "rag_context": rag_context,
                "student_name": student["name"],
                "current_topic": current_topic,
                "session_number": (student.get("total_sessions", 0) or 0) + 1,
                "difficulty_level": difficulty_level,
                "performance_score": int((session_state["correct_answers"] / max(session_state["questions_asked"], 1)) * 100),
                "streak_days": student.get("streak_days", 0),
                "weak_spot_topics": weak_spots_str,
                "remaining_minutes": remaining_mins_rounded,
                "coach_voice": coach_voice
            }
            
            coach_res = generate_coach_response(sys_vars, history_input)
            spoken_text = coach_res["spoken_response"]
            current_q = coach_res["current_question"]
            req_ans = coach_res["required_answer"]
            
            session_state["conversation_history"].append({"role": "assistant", "content": spoken_text})
            session_state["current_question_text"] = current_q
            session_state["required_answer_text"] = req_ans
            
            # Synthesize
            audio_bytes = await synthesize(spoken_text, speed="+10%", voice=coach_voice)
            audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
            
            # Update cache
            SESSIONS_CACHE[session_id] = session_state
            
            return {
                "audio_b64": audio_b64,
                "session_state": session_state,
                "difficulty": difficulty_level,
                "current_question": current_q,
                "required_answer": req_ans
            }
            
        # 3. Handle transcription response
        transcript = req.transcript
        
        session_mode = session_state.get("session_mode", "quiz")
        
        is_doubt = False
        hint_used = False
        was_correct = False
        
        if session_mode == "teaching":
            if transcript.strip().lower() == "next concept":
                is_doubt = False
            else:
                eval_res = evaluate_answer(
                    rag_context=rag_context,
                    current_topic=current_topic,
                    difficulty_level=difficulty_level,
                    question_asked=last_question,
                    student_answer=transcript
                )
                is_doubt = eval_res.get("is_doubt", False)
        else:
            # Evaluate answer in quiz mode
            eval_res = evaluate_answer(
                rag_context=rag_context,
                current_topic=current_topic,
                difficulty_level=difficulty_level,
                question_asked=last_question,
                student_answer=transcript
            )
            was_correct = eval_res.get("was_correct", False)
            hint_used = eval_res.get("hint_requested", False)
            is_doubt = eval_res.get("is_doubt", False)
        
        # Save event
        supabase.table("session_events").insert({
            "session_id": session_id,
            "topic_id": current_topic_id,
            "question": last_question,
            "student_answer": transcript,
            "was_correct": None if (is_doubt or session_mode == "teaching") else was_correct,
            "difficulty_level": difficulty_level,
            "hint_used": hint_used
        }).execute()
        
        # Update streaks and metrics depending on session mode
        if session_mode == "teaching":
            if is_doubt:
                prompt_instruction = (
                    f"The student is asking a doubt, seeking clarification, or asking a question: '{transcript}'. "
                    f"Answer their doubt clearly and thoroughly using the STUDY MATERIAL. "
                    f"End by asking them if that clears up their doubt, or if they are ready to proceed. "
                    f"For the JSON response: set 'spoken_response' to your explanation, set 'current_question' to a short 1-sentence summary of the doubt being addressed, and set 'required_answer' to 'The student asks a follow-up doubt or proceeds.'"
                )
            else:
                prompt_instruction = (
                    f"The student is ready to proceed. Introduce and explain the next core concept of the topic '{current_topic}' using the STUDY MATERIAL. "
                    f"Speak clearly, keep it under 5 sentences, and ask them if they have any doubts or are ready to proceed. "
                    f"For the JSON response: set 'spoken_response' to your explanation, set 'current_question' to a short 1-sentence title of the concept being explained, and set 'required_answer' to 'The student asks a doubt or proceeds.'"
                )
        else:
            # Quiz mode metrics and adaptation
            if is_doubt:
                # Answer the student's doubt directly from the RAG context
                prompt_instruction = f"The student is asking a doubt, seeking clarification, or asking a question: '{transcript}'. Bypassing the quiz checking. Answer their doubt clearly using the STUDY MATERIAL. Do not ask a new quiz question yet. End your turn by asking them if that clears up their doubt, or if they would like to try answering the original question '{last_question}'."
            elif hint_used:
                # Tell LLM to provide a hint and re-ask
                prompt_instruction = f"The student is asking for a hint. Provide a subtle hint to help them answer '{last_question}' and ask them to try again."
            else:
                # Update correct/wrong metrics
                session_state["questions_asked"] += 1
                if was_correct:
                    session_state["correct_answers"] += 1
                    session_state["consecutive_correct"] += 1
                    session_state["consecutive_wrong"] = 0
                else:
                    session_state["consecutive_wrong"] += 1
                    session_state["consecutive_correct"] = 0
                    
                # Update spaced repetition DB record
                update_after_answer(current_topic_id, was_correct, hint_used=False)
                
                # Adapt difficulty level
                if session_state["consecutive_correct"] >= 3:
                    difficulty_level = min(difficulty_level + 1, 5)
                    session_state["consecutive_correct"] = 0
                elif session_state["consecutive_wrong"] >= 2:
                    difficulty_level = max(difficulty_level - 1, 1)
                    session_state["consecutive_wrong"] = 0
                    
                session_state["difficulty_level"] = difficulty_level
                session_state["difficulty_progression"].append(difficulty_level)
                
                # Decide what to do next
                # If they got it right, move to a new topic (or keep reviewing if they prefer)
                if was_correct:
                    next_topic = get_next_topic_for_student(student_id)
                    if next_topic and next_topic["id"] != current_topic_id:
                        # Switch topics!
                        current_topic = next_topic["title"]
                        current_topic_id = next_topic["id"]
                        difficulty_level = 1 # Start fresh at difficulty 1 for new topic
                        session_state["current_topic"] = current_topic
                        session_state["current_topic_id"] = current_topic_id
                        session_state["difficulty_level"] = difficulty_level
                        if current_topic_id not in session_state["topics_covered"]:
                            session_state["topics_covered"].append(current_topic_id)
                            
                        prompt_instruction = f"Congratulate the student on answering correctly. Then, introduce the next topic '{current_topic}' and ask the first question at difficulty level 1."
                    else:
                        prompt_instruction = f"Affirm their correct answer, and ask another follow-up question on the topic '{current_topic}' at difficulty level {difficulty_level}."
                else:
                    # Follow mistake correction sequence
                    prompt_instruction = f"The student answered incorrectly. Acknowledge what they got right, explain what was wrong, and re-ask the question reworded differently."
                
        # Append user turn to history
        session_state["conversation_history"].append({"role": "user", "content": transcript})
        
        # Checkpoint every 5 questions
        if session_mode != "teaching" and not hint_used and not is_doubt and session_state["questions_asked"] > 0 and session_state["questions_asked"] % 5 == 0:
            prompt_instruction += " Also, we hit a checkpoint! Give a quick, encouraging spoken progress update before asking the question."
 
        # Fetch weak spots
        weak_spots_res = supabase.table("topics").select("title").eq("student_id", student_id).gt("error_count", 0).order("error_count", desc=True).limit(2).execute()
        weak_spot_titles = [t["title"] for t in weak_spots_res.data] if weak_spots_res.data else []
        weak_spots_str = ", ".join(weak_spot_titles) if weak_spot_titles else "None"
        
        sys_vars = {
            "rag_context": get_rag_context_for_topic(current_topic_id),
            "student_name": student["name"],
            "current_topic": current_topic,
            "session_number": (student.get("total_sessions", 0) or 0) + 1,
            "difficulty_level": difficulty_level,
            "performance_score": int((session_state["correct_answers"] / max(session_state["questions_asked"], 1)) * 100),
            "streak_days": student.get("streak_days", 0),
            "weak_spot_topics": weak_spots_str,
            "remaining_minutes": remaining_mins_rounded,
            "coach_voice": coach_voice
        }
        
        history_input = session_state["conversation_history"] + [{"role": "user", "content": f"[System: {prompt_instruction}]"}]
        coach_res = generate_coach_response(sys_vars, history_input)
        spoken_text = coach_res["spoken_response"]
        current_q = coach_res["current_question"]
        req_ans = coach_res["required_answer"]
        
        # Append coach turn to history
        session_state["conversation_history"].append({"role": "assistant", "content": spoken_text})
        session_state["current_question_text"] = current_q
        session_state["required_answer_text"] = req_ans
        
        # Synthesize audio
        audio_bytes = await synthesize(spoken_text, speed="+10%", voice=coach_voice)
        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
        
        # Save to DB / cache
        SESSIONS_CACHE[session_id] = session_state
        
        return {
            "audio_b64": audio_b64,
            "session_state": session_state,
            "difficulty": difficulty_level,
            "current_question": current_q,
            "required_answer": req_ans,
            "is_doubt": is_doubt
        }
        
    except Exception as e:
        print(f"Error in respond_session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/session/end")
async def end_session(req: SessionEndRequest):
    try:
        session_id = req.session_id
        session_state = req.session_state or SESSIONS_CACHE.get(session_id)
        if not session_state:
            raise HTTPException(status_code=404, detail="Session state not found.")
            
        student_id = session_state["student_id"]
        
        # Fetch student and session
        student_res = supabase.table("students").select("*").eq("id", student_id).execute()
        if not student_res.data:
            raise HTTPException(status_code=404, detail="Student not found.")
        student = student_res.data[0]
        
        session_db_res = supabase.table("sessions").select("started_at").eq("id", session_id).execute()
        started_at_str = session_db_res.data[0]["started_at"] if session_db_res.data else None
        
        # Calculate duration
        now = datetime.datetime.now(datetime.timezone.utc)
        duration_seconds = 0
        if started_at_str:
            started_at = datetime.datetime.fromisoformat(started_at_str.replace("Z", "+00:00"))
            duration_seconds = int((now - started_at).total_seconds())
            
        # Update streak
        last_session_date_str = student.get("last_session_date")
        streak = student.get("streak_days", 0) or 0
        today = datetime.date.today()
        
        if last_session_date_str:
            last_date = datetime.date.fromisoformat(last_session_date_str)
            if today - last_date == datetime.timedelta(days=1):
                streak += 1
            elif today - last_date > datetime.timedelta(days=1):
                streak = 1
            # If they study multiple times today, streak remains same
        else:
            streak = 1
            
        # Update student record
        supabase.table("students").update({
            "streak_days": streak,
            "last_session_date": today.isoformat(),
            "total_sessions": (student.get("total_sessions", 0) or 0) + 1
        }).eq("id", student_id).execute()
        
        # Get weak spots at close (topics with errors)
        weak_spots_res = supabase.table("topics") \
            .select("title") \
            .eq("student_id", student_id) \
            .gt("error_count", 0) \
            .order("error_count", desc=True) \
            .limit(2) \
            .execute()
        weak_spot_titles = [t["title"] for t in weak_spots_res.data] if weak_spots_res.data else []
        
        # Get titles of topics covered
        topics_covered_ids = session_state["topics_covered"]
        topics_covered_res = supabase.table("topics") \
            .select("title") \
            .in_("id", topics_covered_ids) \
            .execute()
        topics_covered_titles = [t["title"] for t in topics_covered_res.data] if topics_covered_res.data else []
        
        # Update session record
        supabase.table("sessions").update({
            "ended_at": now.isoformat(),
            "duration_seconds": duration_seconds,
            "questions_asked": session_state["questions_asked"],
            "correct_answers": session_state["correct_answers"],
            "topics_covered": topics_covered_ids,
            "difficulty_progression": session_state["difficulty_progression"],
            "weak_spots_at_close": weak_spot_titles
        }).eq("id", session_id).execute()
        
        # Generate spoken recap
        recap_text = generate_recap(
            student_name=student["name"],
            topics_covered=topics_covered_titles,
            correct_count=session_state["correct_answers"],
            total_questions=session_state["questions_asked"]
        )
        
        # Synthesize audio recap
        coach_voice = session_state.get("coach_voice", "en-US-AvaNeural")
        audio_bytes = await synthesize(recap_text, speed="+0%", voice=coach_voice)
        audio_b64 = base64.b64encode(audio_bytes).decode("utf-8")
        
        # Clean cache
        if session_id in SESSIONS_CACHE:
            del SESSIONS_CACHE[session_id]
            
        return {
            "success": True,
            "recap_text": recap_text,
            "audio_b64": audio_b64,
            "metrics": {
                "questions_asked": session_state["questions_asked"],
                "correct_answers": session_state["correct_answers"],
                "streak_days": streak,
                "duration_seconds": duration_seconds,
                "topics_covered": topics_covered_titles,
                "weak_spots": weak_spot_titles
            }
        }
        
    except Exception as e:
        print(f"Error in end_session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/session/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """Transcribes an uploaded audio file using the local Whisper service."""
    try:
        from services.stt import transcribe
        audio_bytes = await file.read()
        text = transcribe(audio_bytes)
        return {"transcript": text}
    except Exception as e:
        print(f"Error transcribing audio: {e}")
        raise HTTPException(status_code=500, detail=str(e))

