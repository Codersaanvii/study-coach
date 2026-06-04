import os
import tempfile
import whisper

# Load the whisper model once on startup
print("Loading Whisper 'tiny.en' model...")
try:
    stt_model = whisper.load_model("tiny.en")
    print("Whisper model loaded successfully.")
except Exception as e:
    print(f"Error loading Whisper model: {e}")
    stt_model = None

def transcribe(audio_bytes: bytes) -> str:
    """Writes raw audio bytes to a temp file, transcribes it using Whisper, and removes the temp file."""
    if not audio_bytes:
        return ""
        
    if not stt_model:
        return "[STT Model Error: Whisper model is not loaded]"

    # Use NamedTemporaryFile to safely store the audio bytes
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    temp_path = temp_file.name
    
    try:
        temp_file.write(audio_bytes)
        temp_file.close()  # Close it so Whisper can open it
        
        # Transcribe the audio file
        result = stt_model.transcribe(temp_path, fp16=False, language="en")
        return result.get("text", "").strip()
        
    except Exception as e:
        print(f"Transcription error: {e}")
        return ""
        
    finally:
        # Always clean up the temporary file
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception as delete_error:
                print(f"Failed to delete temp file {temp_path}: {delete_error}")
