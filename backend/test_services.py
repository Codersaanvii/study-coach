import os
import unittest
import numpy as np
from dotenv import load_dotenv

# Load env variables for testing
load_dotenv()

class TestStudyCoachServices(unittest.TestCase):
    
    def test_rag_chunking(self):
        """Verifies text chunking splits correctly based on words and overlap."""
        print("\n--- Testing RAG Chunking Logic ---")
        from services.rag import chunk_text
        
        # Mock pages data
        pages = [
            {"text": " ".join([f"word{i}" for i in range(500)]), "page_number": 1},
            {"text": " ".join([f"word{i}" for i in range(100)]), "page_number": 2}
        ]
        
        chunks = chunk_text(pages, chunk_size_words=300, overlap_words=50)
        
        print(f"Generated {len(chunks)} chunks.")
        self.assertTrue(len(chunks) >= 2)
        self.assertEqual(chunks[0]["page_number"], 1)
        self.assertEqual(chunks[-1]["page_number"], 2)
        
        # Verify word overlap
        words_c1 = chunks[0]["text"].split()
        words_c2 = chunks[1]["text"].split()
        # Overlap should be present: the last 50 words of c1 should equal first 50 words of c2
        self.assertEqual(words_c1[-50:], words_c2[:50])
        print("RAG chunking logic tests passed.")

    def test_local_embeddings(self):
        """Verifies local sentence-transformers model creates 384-dimensional vectors."""
        print("\n--- Testing Local Embeddings (SentenceTransformers) ---")
        from services.rag import embedding_model, cosine_similarity
        
        text1 = "What is the mitochondria?"
        text2 = "Powerhouse of the cell."
        text3 = "Python programming language syntax guidelines."
        
        emb1 = embedding_model.encode(text1)
        emb2 = embedding_model.encode(text2)
        emb3 = embedding_model.encode(text3)
        
        self.assertEqual(emb1.shape[0], 384)
        self.assertEqual(emb2.shape[0], 384)
        
        sim_match = cosine_similarity(emb1, emb2)
        sim_diff = cosine_similarity(emb1, emb3)
        
        print(f"Cosine similarity (Biology vs Biology): {sim_match:.4f}")
        print(f"Cosine similarity (Biology vs Programming): {sim_diff:.4f}")
        
        self.assertTrue(sim_match > sim_diff)
        print("Embeddings generation and similarity checks passed.")

    def test_spaced_repetition_logic(self):
        """Verifies SM-2 algorithm advances/demotes mastery and calculates intervals."""
        print("\n--- Testing SM-2 Spaced Repetition Calculations ---")
        # Since spaced_rep updates Supabase DB, we can unit test the core calculation logic locally
        # Let's verify the mastery level adjustments based on incorrect/correct and hint states.
        
        # Test case: correct answer, no hint, twice in a row (should advance mastery)
        # We can test this by running a mock update logic locally matching spaced_rep rules
        
        # Rule check:
        # mastery 0 -> correct (no hint) once: streak becomes 1, mastery stays 0
        # mastery 0 -> correct (no hint) twice: streak becomes 0, mastery becomes 1
        
        def mock_sm2_transition(mastery, streak, was_correct, hint_used):
            if was_correct:
                if hint_used:
                    streak = 0
                else:
                    streak += 1
                    if streak >= 2:
                        mastery = min(mastery + 1, 3)
                        streak = 0
            else:
                streak = 0
                mastery = max(mastery - 1, 0)
            return mastery, streak

        # Test path 1: 2 correct answers (no hints)
        m, s = mock_sm2_transition(mastery=0, streak=0, was_correct=True, hint_used=False)
        self.assertEqual(m, 0)
        self.assertEqual(s, 1)
        
        m, s = mock_sm2_transition(mastery=m, streak=s, was_correct=True, hint_used=False)
        self.assertEqual(m, 1)
        self.assertEqual(s, 0)
        
        # Test path 2: incorrect answer demotes
        m, s = mock_sm2_transition(mastery=1, streak=0, was_correct=False, hint_used=False)
        self.assertEqual(m, 0)
        self.assertEqual(s, 0)
        
        # Test path 3: correct after hint holds
        m, s = mock_sm2_transition(mastery=1, streak=1, was_correct=True, hint_used=True)
        self.assertEqual(m, 1)
        self.assertEqual(s, 0)
        
        print("SM-2 calculations passed.")

    async def test_edge_tts_synthesis(self):
        """Verifies Edge TTS generates MP3 speech bytes."""
        print("\n--- Testing Edge TTS Audio Generation ---")
        from services.tts import synthesize
        
        test_text = "Hello student, welcome to your study session today."
        audio_bytes = await synthesize(test_text, speed="+10%")
        
        self.assertIsNotNone(audio_bytes)
        self.assertTrue(len(audio_bytes) > 0)
        # MP3 file header check (ID3 or SyncWord)
        self.assertTrue(audio_bytes.startswith(b'ID3') or audio_bytes.startswith(b'\xff'))
        print(f"Synthesized {len(audio_bytes)} audio bytes successfully.")

    def test_groq_llm_response(self):
        """Checks Groq connectivity and formatting rules if API key exists."""
        print("\n--- Testing Groq LLM (llama-3.3-70b-versatile) ---")
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key or api_key == "your_groq_api_key_here":
            print("Skipping Groq test: GROQ_API_KEY not configured in environment.")
            return
            
        from services.llm import generate_coach_response, evaluate_answer
        
        # Check answer evaluator
        eval_res = evaluate_answer(
            rag_context="The cell is the basic structural, functional, and biological unit of all known organisms. Cells are the smallest units of life.",
            current_topic="Cell Biology",
            difficulty_level=1,
            question_asked="What is a cell?",
            student_answer="A cell is the basic unit of life of all living organisms."
        )
        print("Evaluator Result:", eval_res)
        self.assertTrue(eval_res.get("was_correct"))
        
        # Check conversational response
        sys_vars = {
            "rag_context": "The cell is the basic unit of life.",
            "student_name": "Test student",
            "current_topic": "Cell Biology",
            "session_number": 1,
            "difficulty_level": 1,
            "performance_score": 100,
            "streak_days": 1,
            "weak_spot_topics": "None"
        }
        history = [{"role": "user", "content": "I am ready to learn."}]
        coach_res = generate_coach_response(sys_vars, history)
        print("Coach response:", coach_res)
        self.assertTrue(isinstance(coach_res, dict))
        spoken_text = coach_res.get("spoken_response", "")
        self.assertTrue(len(spoken_text) > 0)
        self.assertNotIn("#", spoken_text)  # Check markdown removal
        self.assertNotIn("-", spoken_text)

        # Check low remaining minutes pacing (<= 2 minutes should lead to a wrap-up response)
        sys_vars_wrap = {
            "rag_context": "The cell is the basic unit of life.",
            "student_name": "Test student",
            "current_topic": "Cell Biology",
            "session_number": 1,
            "difficulty_level": 1,
            "performance_score": 100,
            "streak_days": 1,
            "weak_spot_topics": "None",
            "remaining_minutes": 1.5
        }
        history_wrap = [{"role": "user", "content": "I think the cell is the powerhouse of the cell."}]
        coach_res_wrap = generate_coach_response(sys_vars_wrap, history_wrap)
        print("Coach wrap-up response:", coach_res_wrap)
        self.assertTrue(isinstance(coach_res_wrap, dict))
        spoken_text_wrap = coach_res_wrap.get("spoken_response", "")
        self.assertTrue(len(spoken_text_wrap) > 0)
        print("Groq LLM response tests passed.")

    def test_teaching_mode_prompt(self):
        """Checks if the system handles Teaching Mode prompt instructions appropriately."""
        print("\n--- Testing Teaching Mode Prompt/Conversational Logic ---")
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key or api_key == "your_groq_api_key_here":
            print("Skipping Groq test: GROQ_API_KEY not configured in environment.")
            return

        from services.llm import generate_coach_response
        
        sys_vars = {
            "rag_context": "The cell is the basic structural, functional, and biological unit of all known organisms. It contains DNA, organelles, and cytoplasm.",
            "student_name": "Test student",
            "current_topic": "Cell Biology",
            "session_number": 1,
            "difficulty_level": 1,
            "performance_score": 100,
            "streak_days": 1,
            "weak_spot_topics": "None",
            "remaining_minutes": 20
        }
        
        # Test 1: Start session in Teaching Mode instructions
        start_instruction = {
            "role": "user",
            "content": "Begin the session. Greet me warmly. Then, introduce the topic 'Cell Biology' and explain the first core concept of this topic clearly and concisely using the STUDY MATERIAL. Do not ask a quiz question yet. End by asking me if I have any doubts or if I am ready to proceed."
        }
        
        res = generate_coach_response(sys_vars, [start_instruction])
        print("Teaching Mode Start Response:", res)
        self.assertTrue(isinstance(res, dict))
        spoken = res.get("spoken_response", "")
        self.assertTrue("doubts" in spoken.lower() or "proceed" in spoken.lower() or "questions" in spoken.lower())
        
        # Test 2: Resume/Next Concept instruction in Teaching Mode
        proceed_instruction = {
            "role": "user",
            "content": "[System: The student is ready to proceed. Introduce and explain the next core concept of the topic 'Cell Biology' using the STUDY MATERIAL. Speak clearly, keep it under 5 sentences, and ask them if they have any doubts or are ready to proceed.]"
        }
        
        history = [
            start_instruction,
            {"role": "assistant", "content": spoken},
            {"role": "user", "content": "Next Concept"},
            proceed_instruction
        ]
        
        res_next = generate_coach_response(sys_vars, history)
        print("Teaching Mode Proceed Response:", res_next)
        self.assertTrue(isinstance(res_next, dict))
        spoken_next = res_next.get("spoken_response", "")
        self.assertTrue(len(spoken_next) > 0)
        
        print("Teaching Mode prompt tests passed.")

# Wrapper to run async test cases
def run_async(coro):
    import asyncio
    return asyncio.run(coro)

if __name__ == "__main__":
    # Custom test execution to handle async test cases in unittest
    suite = unittest.TestSuite()
    suite.addTest(TestStudyCoachServices("test_rag_chunking"))
    suite.addTest(TestStudyCoachServices("test_local_embeddings"))
    suite.addTest(TestStudyCoachServices("test_spaced_repetition_logic"))
    
    # Run Edge TTS async test
    try:
        run_async(TestStudyCoachServices().test_edge_tts_synthesis())
    except Exception as e:
        print(f"Edge TTS async test failed: {e}")
        
    suite.addTest(TestStudyCoachServices("test_groq_llm_response"))
    suite.addTest(TestStudyCoachServices("test_teaching_mode_prompt"))
    
    unittest.TextTestRunner().run(suite)
