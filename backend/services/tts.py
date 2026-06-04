import edge_tts

async def synthesize(text: str, speed: str = "+0%", voice: str = "en-US-AvaNeural") -> bytes:
    """Synthesizes text into speech bytes (MP3) using edge-tts.
    
    The speed parameter accepts values like "+20%", "-10%" and maps to the rate argument.
    The voice parameter determines which neural speaker voice is used.
    """
    if not text:
        return b""

    # Use selected neural voice
    communicate = edge_tts.Communicate(text, voice, rate=speed)
    
    audio_chunks = []
    try:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
        return b"".join(audio_chunks)
    except Exception as e:
        print(f"TTS synthesis error: {e}")
        return b""
