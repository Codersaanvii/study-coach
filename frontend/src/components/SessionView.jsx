import React, { useState, useEffect, useRef } from 'react';
import { Mic, Volume2, Power, HelpCircle, Loader2, AlertCircle, ChevronRight, RefreshCw, Lightbulb, Clock } from 'lucide-react';
import { apiClient } from '../api/client';

export default function SessionView({ sessionData, onSessionEnd }) {
  const { session_state: initialSessionState } = sessionData;
  const [sessionState, setSessionState] = useState(initialSessionState);
  
  // Flashcard State
  const [currentQuestion, setCurrentQuestion] = useState(sessionData.current_question || "What concept would you like to review?");
  const [requiredAnswer, setRequiredAnswer] = useState(sessionData.required_answer || "");
  const [showAnswer, setShowAnswer] = useState(false);
  const [userTranscript, setUserTranscript] = useState("");
  const [coachFeedbackText, setCoachFeedbackText] = useState("");
  const [isDoubtTurn, setIsDoubtTurn] = useState(false);
  
  // Next Turn Buffer State
  const [nextQuestionData, setNextQuestionData] = useState(null);
  
  const [isCoachSpeaking, setIsCoachSpeaking] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [difficulty, setDifficulty] = useState(initialSessionState.difficulty_level || 1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const audioRef = useRef(null);

  // Keep ref to sessionState to avoid stale closures in callbacks
  const sessionStateRef = useRef(sessionState);
  useEffect(() => {
    sessionStateRef.current = sessionState;
  }, [sessionState]);

  // Countdown timer state & logic
  const [secondsLeft, setSecondsLeft] = useState((initialSessionState.duration_minutes || 25) * 60);
  const isEndingRef = useRef(false);
  const handleEndSessionRef = useRef(null);

  useEffect(() => {
    const timer = setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          clearInterval(timer);
          if (!isEndingRef.current) {
            isEndingRef.current = true;
            // Stop any coach speaking audio
            if (audioRef.current) {
              audioRef.current.pause();
            }
            // Automatically trigger session end
            if (handleEndSessionRef.current) {
              handleEndSessionRef.current();
            }
          }
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(timer);
  }, []);

  const formatTime = (seconds) => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  // Play audio helper
  const playAudioBase64 = (base64Data) => {
    try {
      if (audioRef.current) {
        audioRef.current.pause();
      }
      
      const audioUrl = `data:audio/mp3;base64,${base64Data}`;
      const newAudio = new Audio(audioUrl);
      audioRef.current = newAudio;
      
      setIsCoachSpeaking(true);
      newAudio.play();
      
      newAudio.onended = () => {
        setIsCoachSpeaking(false);
      };
      newAudio.onerror = (e) => {
        console.error("Audio playback error:", e);
        setIsCoachSpeaking(false);
      };
    } catch (err) {
      console.error("Audio play fail:", err);
      setIsCoachSpeaking(false);
    }
  };

  // Start playing initial welcoming speech
  useEffect(() => {
    if (sessionData.audio_b64) {
      playAudioBase64(sessionData.audio_b64);
    }
  }, []);

  // Start Mic Recording
  const startRecording = async () => {
    setError('');
    audioChunksRef.current = [];
    
    // Stop coach audio if she was speaking
    if (audioRef.current) {
      audioRef.current.pause();
      setIsCoachSpeaking(false);
    }
    
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      
      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };
      
      mediaRecorder.onstop = () => {
        const mimeType = mediaRecorderRef.current?.mimeType || 'audio/webm';
        const audioBlob = new Blob(audioChunksRef.current, { type: mimeType });
        sendVoiceResponse(audioBlob);
        
        // Stop all track streams
        stream.getTracks().forEach(track => track.stop());
      };
      
      mediaRecorder.start();
      setIsRecording(true);
    } catch (err) {
      console.error("Microphone access failed:", err);
      setError("Microphone permission denied or unsupported. Please allow mic access.");
    }
  };

  // Stop Mic Recording
  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  };

  // Mic Click Toggle handler
  const handleMicClick = () => {
    if (isRecording) {
      stopRecording();
    } else {
      startRecording();
    }
  };

  // Send answer to server
  const sendVoiceResponse = async (audioBlob) => {
    setLoading(true);
    setError('');
    try {
      const currentState = sessionStateRef.current;
      // 1. Transcribe audio using Whisper
      const transRes = await apiClient.transcribeAudio(audioBlob);
      const text = transRes.transcript;
      
      if (!text || text.trim().length === 0) {
        setError("I didn't catch that. Please hold the mic and try speaking again.");
        setLoading(false);
        return;
      }
      
      setUserTranscript(text);
      
      // 2. Respond to LLM Study Coach
      const res = await apiClient.respondSession(
        currentState.session_id,
        text,
        null,
        currentState
      );
      
      // Update session statistics
      setSessionState(res.session_state);
      setDifficulty(res.difficulty);
      
      // Extract coach's speech feedback text from conversation history
      const history = res.session_state.conversation_history;
      const lastCoachTurn = history && history.length > 0 ? history[history.length - 1].content : "";
      setCoachFeedbackText(lastCoachTurn);
      
      // Cache the next question details, but don't show them yet!
      setNextQuestionData({
        question: res.current_question,
        answer: res.required_answer,
        audio_b64: res.audio_b64
      });
      
      // Play audio response containing feedback + next question
      playAudioBase64(res.audio_b64);
      
      // Update doubt mode turn tracking
      setIsDoubtTurn(!!res.is_doubt);
      
      // FLIP THE CARD to show results!
      setShowAnswer(true);
      
    } catch (err) {
      console.error("Response flow error:", err);
      setError(err.response?.data?.detail || "Could not process response. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  // Explicitly advance to the next flashcard
  const handleNextConcept = async () => {
    if (nextQuestionData) {
      setCurrentQuestion(nextQuestionData.question);
      setRequiredAnswer(nextQuestionData.answer);
      
      // Reset card state and flip back to front
      setShowAnswer(false);
      setUserTranscript("");
      setCoachFeedbackText("");
      setIsDoubtTurn(false);
      setNextQuestionData(null);
    } else if (sessionState.session_mode === 'teaching') {
      setLoading(true);
      setError('');
      try {
        const currentState = sessionStateRef.current;
        const res = await apiClient.respondSession(
          currentState.session_id,
          "Next Concept",
          null,
          currentState
        );
        
        // Update session statistics
        setSessionState(res.session_state);
        setDifficulty(res.difficulty);
        
        // Update the card front directly
        setCurrentQuestion(res.current_question);
        setRequiredAnswer(res.required_answer);
        
        // Reset/flip states
        setShowAnswer(false);
        setUserTranscript("");
        setCoachFeedbackText("");
        setIsDoubtTurn(false);
        setNextQuestionData(null);
        
        // Play audio explanation
        playAudioBase64(res.audio_b64);
      } catch (err) {
        console.error("Next concept fetch error:", err);
        setError("Failed to fetch the next concept. Please try again.");
      } finally {
        setLoading(false);
      }
    }
  };

  // Explicitly request a hint from the coach
  const handleRequestHint = async () => {
    setLoading(true);
    setError('');
    
    // Stop coach audio if she was speaking
    if (audioRef.current) {
      audioRef.current.pause();
      setIsCoachSpeaking(false);
    }

    try {
      const currentState = sessionStateRef.current;
      const res = await apiClient.respondSession(
        currentState.session_id,
        "Please give me a hint.",
        null,
        currentState
      );
      
      setSessionState(res.session_state);
      
      // Display the hint in the feedback bubble
      const history = res.session_state.conversation_history;
      const hintText = history && history.length > 0 ? history[history.length - 1].content : "Try to recall the main definition.";
      setError(`Hint: ${hintText}`);
      
      // Play hint audio
      playAudioBase64(res.audio_b64);
      
    } catch (err) {
      console.error("Hint request error:", err);
      setError("Failed to generate a hint. Please try answering directly.");
    } finally {
      setLoading(false);
    }
  };

  // Terminate session
  const handleEndSession = async () => {
    if (audioRef.current) {
      audioRef.current.pause();
    }
    setLoading(true);
    try {
      const currentState = sessionStateRef.current;
      const res = await apiClient.endSession(currentState.session_id, currentState);
      onSessionEnd(res);
    } catch (err) {
      console.error("End session error:", err);
      setError("Failed to end session cleanly.");
      setLoading(false);
    }
  };

  // Sync ref to endSession handler for the timer interval closure
  handleEndSessionRef.current = handleEndSession;

  return (
    <div className="min-h-screen flex flex-col justify-between animated-bg p-6">
      {/* Upper Navigation Bar */}
      <div className="flex justify-between items-center max-w-4xl w-full mx-auto glass-panel p-4 rounded-2xl relative z-20">
        <div>
          <span className="text-xs font-semibold text-slate-500 uppercase tracking-widest block">Topic</span>
          <span className="text-white font-bold text-lg">{sessionState.current_topic}</span>
        </div>
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2 bg-slate-950/60 border border-slate-800 rounded-xl px-4 py-2 glow-indigo-subtle">
            <Clock className="w-4 h-4 text-indigo-400 animate-pulse" />
            <span className="text-white font-mono font-bold text-base tracking-wider">{formatTime(secondsLeft)}</span>
          </div>
          <div className="text-right">
            <span className="text-xs font-semibold text-slate-500 uppercase tracking-widest block">Questions</span>
            <span className="text-white font-bold text-base">{sessionState.questions_asked} asked</span>
          </div>
          <button 
            onClick={handleEndSession}
            disabled={loading}
            className="flex items-center justify-center p-3 bg-rose-500/10 border border-rose-500/20 hover:bg-rose-500/20 hover:border-rose-500/30 text-rose-400 rounded-xl interactive-transition cursor-pointer"
            title="End Session"
          >
            <Power className="w-5 h-5" />
          </button>
        </div>
      </div>

      {/* Main Flashcard Interactive Section */}
      <div className="flex-1 flex flex-col items-center justify-center relative my-8">
        
        {/* Glow halo behind card */}
        <div className={`absolute w-96 h-96 rounded-full blur-3xl interactive-transition -translate-y-4 ${
          isCoachSpeaking 
            ? "bg-indigo-500/10 scale-110" 
            : isRecording 
            ? "bg-emerald-500/10 scale-105" 
            : "bg-slate-800/10"
        }`}></div>

        {/* 3D Flashcard Container */}
        <div className="w-full max-w-xl h-[28rem] perspective-1000 relative z-10">
          <div className={`w-full h-full preserve-3d duration-700 ease-in-out relative ${
            showAnswer ? 'rotate-y-180' : ''
          }`}>
            
            {/* FRONT OF CARD (Question Mode) */}
            <div className="absolute inset-0 w-full h-full backface-hidden rounded-3xl border border-slate-800 bg-slate-900/80 p-8 flex flex-col justify-between glow-indigo">
              <div>
                <div className="flex justify-between items-center mb-6">
                  <span className="text-xs font-bold uppercase tracking-widest text-indigo-400 bg-indigo-500/10 px-3 py-1 rounded-full border border-indigo-500/20">
                    {sessionState.session_mode === 'teaching' ? "Tutor Mode: Teaching" : "Tutor Mode: Quiz"}
                  </span>
                  <div className="flex gap-1.5">
                    {[...Array(5)].map((_, i) => (
                      <div
                        key={i}
                        className={`w-2 h-2 rounded-full ${
                          i < difficulty ? "bg-indigo-400" : "bg-slate-800"
                        }`}
                      />
                    ))}
                  </div>
                </div>
                
                <h2 className="text-xl font-bold text-slate-400 mb-2 uppercase tracking-wide text-xs">
                  {sessionState.session_mode === 'teaching' ? "Concept Explanation" : "Question to Answer"}
                </h2>
                <p className="text-white text-2xl font-extrabold leading-snug">
                  {currentQuestion}
                </p>
              </div>

              <div className="space-y-4">
                {/* Voice waveform when playing next question */}
                {isCoachSpeaking && (
                  <div className="flex items-center gap-1.5 h-6">
                    {[...Array(7)].map((_, i) => (
                      <div
                        key={i}
                        className="w-1 bg-indigo-400 rounded-full animate-[pulse_1s_infinite_ease-in-out]"
                        style={{ animationDelay: `${i * 0.15}s` }}
                      />
                    ))}
                    <span className="text-xs text-indigo-400 font-semibold uppercase tracking-wider ml-2">Coach is speaking</span>
                  </div>
                )}

                <div className="flex justify-between items-center">
                  {sessionState.session_mode === 'teaching' ? (
                    <button
                      onClick={handleNextConcept}
                      disabled={loading || isCoachSpeaking || isRecording}
                      className="flex items-center gap-1.5 text-xs text-emerald-400 hover:text-emerald-300 font-bold bg-emerald-500/10 border border-emerald-500/20 hover:bg-emerald-500/20 px-4 py-2.5 rounded-xl interactive-transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      <ChevronRight className="w-4 h-4" />
                      Next Concept
                    </button>
                  ) : (
                    <button
                      onClick={handleRequestHint}
                      disabled={loading || isCoachSpeaking || isRecording}
                      className="flex items-center gap-1.5 text-xs text-amber-400 hover:text-amber-300 font-bold bg-amber-500/10 border border-amber-500/20 hover:bg-amber-500/20 px-4 py-2.5 rounded-xl interactive-transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      <Lightbulb className="w-4 h-4" />
                      Get a Hint
                    </button>
                  )}
                  <span className="text-xs text-slate-500 italic">
                    {sessionState.session_mode === 'teaching' 
                      ? "Ask a doubt or click Next Concept" 
                      : "Hold mic below to speak answer"}
                  </span>
                </div>
              </div>
            </div>

            {/* BACK OF CARD (Answer & Reference Compare Mode or Doubt Resolved Mode) */}
            <div className={`absolute inset-0 w-full h-full backface-hidden rounded-3xl border border-slate-800 bg-slate-950/90 p-8 flex flex-col justify-between rotate-y-180 ${
              isDoubtTurn ? 'glow-purple-strong' : 'glow-indigo-strong'
            }`}>
              <div className="space-y-6 overflow-y-auto max-h-[19rem] pr-2">
                <div className="flex justify-between items-center">
                  <span className={`text-xs font-bold uppercase tracking-widest px-3 py-1 rounded-full border ${
                    isDoubtTurn 
                      ? "text-purple-400 bg-purple-500/10 border-purple-500/20" 
                      : "text-emerald-400 bg-emerald-500/10 border-emerald-500/20"
                  }`}>
                    {isDoubtTurn ? "Doubt Clarification" : "Answer Comparison"}
                  </span>
                  <span className="text-xs font-semibold text-slate-500">
                    {isDoubtTurn ? "Concept Explanation" : "Compare Concepts"}
                  </span>
                </div>

                {/* Student's voice transcription */}
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-1">
                    {isDoubtTurn ? "Your Question / Doubt" : "Your Spoken Answer"}
                  </h4>
                  <p className="text-slate-300 text-sm leading-relaxed bg-slate-900/60 p-3 rounded-xl border border-slate-800/50">
                    "{userTranscript}"
                  </p>
                </div>

                {/* Reference expected answer - OMIT if isDoubtTurn or in teaching mode */}
                {!isDoubtTurn && sessionState.session_mode !== 'teaching' && (
                  <div>
                    <h4 className="text-xs font-bold uppercase tracking-wider text-indigo-400 mb-1">Reference Answer (Expected Concept)</h4>
                    <p className="text-white text-sm font-semibold leading-relaxed bg-indigo-500/5 p-3 rounded-xl border border-indigo-500/10">
                      {requiredAnswer}
                    </p>
                  </div>
                )}

                {/* Coach's speech details */}
                {coachFeedbackText && (
                  <div>
                    <h4 className="text-xs font-bold uppercase tracking-wider text-purple-400 mb-1">
                      {isDoubtTurn ? "Coach's Explanation" : "Coach Speech Feedback"}
                    </h4>
                    <p className="text-slate-400 text-xs leading-relaxed italic bg-purple-500/5 p-3 rounded-xl border border-purple-500/10">
                      "{coachFeedbackText}"
                    </p>
                  </div>
                )}
              </div>

              {/* Action Button: Go to next concept or Resume Quiz */}
              <button
                onClick={handleNextConcept}
                disabled={loading}
                className={`w-full text-white font-bold py-3.5 px-4 rounded-xl flex items-center justify-center gap-1.5 shadow-lg hover:scale-101 active:scale-98 interactive-transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${
                  isDoubtTurn 
                    ? "bg-indigo-600 hover:bg-indigo-500 shadow-indigo-600/10" 
                    : "bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/10"
                }`}
              >
                {isDoubtTurn 
                  ? (sessionState.session_mode === 'teaching' ? "Resume Explanation" : "Resume Quiz") 
                  : "Next Concept"}
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>

          </div>
        </div>
      </div>

      {/* Bottom Audio Status & Mic Controller */}
      <div className="max-w-xl w-full mx-auto space-y-4 relative z-20">
        
        {error && (
          <div className="p-4 bg-rose-500/10 border border-rose-500/20 rounded-2xl flex items-start gap-3 text-rose-300 text-xs animate-shake">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <div className="glass-panel p-5 rounded-3xl flex flex-col items-center gap-4">
          
          {/* Waveform line and Mic button */}
          <div className="flex items-center justify-center gap-8 w-full">
            
            {/* Left side speaker visualizer */}
            <div className={`w-10 h-10 rounded-full border flex items-center justify-center ${
              isCoachSpeaking ? "border-indigo-500/30 bg-indigo-500/5" : "border-slate-800"
            }`}>
              <Volume2 className={`w-5 h-5 ${isCoachSpeaking ? "text-indigo-400 animate-pulse" : "text-slate-600"}`} />
            </div>

            {/* Mic toggle button */}
            <button
              onClick={handleMicClick}
              disabled={loading || isCoachSpeaking || showAnswer}
              className={`w-20 h-20 rounded-full flex items-center justify-center shadow-2xl transition-all select-none cursor-pointer ${
                isRecording
                  ? "bg-emerald-600 hover:bg-emerald-500 text-white scale-110 shadow-emerald-600/35 animate-pulse"
                  : showAnswer
                  ? "bg-slate-900 text-slate-800 border border-slate-900 cursor-not-allowed"
                  : isCoachSpeaking || loading
                  ? "bg-slate-900 text-slate-700 border border-slate-800 cursor-not-allowed"
                  : "bg-indigo-600 hover:bg-indigo-500 text-white hover:scale-103 active:scale-97 shadow-indigo-600/20"
              }`}
            >
              {loading ? (
                <Loader2 className="w-7 h-7 animate-spin" />
              ) : (
                <Mic className="w-7 h-7" />
              )}
            </button>

            {/* Right status icon */}
            <div className={`w-10 h-10 rounded-full border flex items-center justify-center ${
              isRecording ? "border-emerald-500/30 bg-emerald-500/5" : "border-slate-800"
            }`}>
              <Mic className={`w-5 h-5 ${isRecording ? "text-emerald-400 animate-bounce" : "text-slate-600"}`} />
            </div>

          </div>

          <div className="text-center text-xs text-slate-500 uppercase tracking-widest font-bold">
            {showAnswer 
              ? "Read reference comparison then click Next Concept" 
              : isRecording 
              ? "Click mic button again to stop and submit" 
              : "Click mic button to start recording"
            }
          </div>
        </div>
      </div>
    </div>
  );
}
