from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import upload, session, student

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm start: Import services on startup to trigger model loading early
    print("=== STUDY COACH BACKEND STARTING UP ===")
    print("Pre-loading local machine learning models (Whisper, SentenceTransformers)...")
    
    try:
        from services.stt import stt_model
        print("Whisper pre-loaded.")
    except Exception as e:
        print(f"Failed to pre-load Whisper: {e}")
        
    try:
        from services.rag import embedding_model
        print("SentenceTransformers pre-loaded.")
    except Exception as e:
        print(f"Failed to pre-load SentenceTransformers: {e}")
        
    print("=== MODEL WARM-UP COMPLETED ===")
    yield
    print("=== STUDY COACH BACKEND SHUTTING DOWN ===")

app = FastAPI(
    title="Voice AI Study Coach API",
    description="A voice-first backend for personalized tutoring using Whisper, Edge TTS, and Groq.",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(upload.router, tags=["Upload"])
app.include_router(session.router, tags=["Session"])
app.include_router(student.router, tags=["Student"])

@app.get("/")
async def root():
    return {
        "status": "online",
        "message": "Voice AI Study Coach Backend is active."
    }
