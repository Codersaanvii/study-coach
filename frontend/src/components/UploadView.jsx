import React, { useState } from 'react';
import { Upload, FileText, User, ChevronRight, AlertCircle, Loader2, Clock, BookOpen } from 'lucide-react';
import { apiClient } from '../api/client';

export default function UploadView({ onUploadSuccess }) {
  const [step, setStep] = useState('upload'); // 'upload' | 'settings'
  const [studentName, setStudentName] = useState('');
  const [file, setFile] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  
  // Settings Screen States
  const [ingestedData, setIngestedData] = useState(null);
  const [selectedTopicId, setSelectedTopicId] = useState('');
  const [durationMinutes, setDurationMinutes] = useState(25);
  const [coachVoice, setCoachVoice] = useState('en-US-EmmaNeural');
  const [sessionMode, setSessionMode] = useState('quiz');

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const droppedFile = e.dataTransfer.files[0];
      validateAndSetFile(droppedFile);
    }
  };

  const handleChange = (e) => {
    e.preventDefault();
    if (e.target.files && e.target.files[0]) {
      const selectedFile = e.target.files[0];
      validateAndSetFile(selectedFile);
    }
  };

  const validateAndSetFile = (file) => {
    if (file.type !== "application/pdf" && !file.name.endsWith(".pdf")) {
      setError("Please upload a PDF file only.");
      setFile(null);
      return;
    }
    setError('');
    setFile(file);
  };

  const handleUploadSubmit = async (e) => {
    e.preventDefault();
    if (!studentName.trim()) {
      setError("Please enter your name.");
      return;
    }
    if (!file) {
      setError("Please select or drop a PDF study document.");
      return;
    }

    setLoading(true);
    setError('');
    try {
      const res = await apiClient.uploadDocument(studentName.trim(), file);
      if (res.success) {
        setIngestedData(res);
        if (res.topics && res.topics.length > 0) {
          setSelectedTopicId(res.topics[0].id); // Select first topic by default
        }
        setStep('settings'); // Transition to settings step
      } else {
        setError("Failed to upload document. Please try again.");
      }
    } catch (err) {
      console.error(err);
      setError(err.response?.data?.detail || "An error occurred during PDF ingestion. Please check your Supabase credentials.");
    } finally {
      setLoading(false);
    }
  };

  const handleSettingsSubmit = (e) => {
    e.preventDefault();
    if (!selectedTopicId) {
      setError("Please select a topic/chapter to study.");
      return;
    }
    if (durationMinutes < 25) {
      setError("Study sessions must be at least 25 minutes long to ensure effective learning.");
      return;
    }
    
    // Hand over complete config to the orchestrator
    onUploadSuccess({
      studentId: ingestedData.student_id,
      studentName: ingestedData.student_name,
      documentId: ingestedData.document_id,
      selectedTopicId: selectedTopicId,
      durationMinutes: parseInt(durationMinutes),
      coachVoice: coachVoice,
      sessionMode: sessionMode
    });
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 animated-bg">
      <div className="w-full max-w-xl glass-panel glow-indigo p-8 rounded-3xl relative overflow-hidden">
        {/* Corner glows */}
        <div className="absolute top-0 right-0 w-32 h-32 bg-indigo-500/10 rounded-full blur-3xl"></div>
        <div className="absolute bottom-0 left-0 w-32 h-32 bg-purple-500/10 rounded-full blur-3xl"></div>

        {error && (
          <div className="p-4 mb-6 bg-rose-500/10 border border-rose-500/20 rounded-2xl flex items-start gap-3 text-rose-300 text-sm animate-shake relative z-20">
            <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {/* STEP 1: UPLOAD AND NAME */}
        {step === 'upload' && (
          <>
            <div className="text-center mb-8 relative z-10">
              <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-indigo-500/10 text-indigo-400 mb-4 border border-indigo-500/20">
                <Upload className="w-8 h-8" />
              </div>
              <h1 className="text-4xl font-extrabold text-white tracking-tight mb-2">
                Voice AI <span className="text-gradient">Study Coach</span>
              </h1>
              <p className="text-slate-400 text-base max-w-sm mx-auto">
                Upload your notes (PDF) and let your personal coach tutor you through custom spoken dialogue.
              </p>
            </div>

            <form onSubmit={handleUploadSubmit} className="space-y-6 relative z-10">
              {/* Student Name Input */}
              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-300 flex items-center gap-2">
                  <User className="w-4 h-4 text-indigo-400" />
                  Student Name
                </label>
                <input
                  type="text"
                  placeholder="Enter your name to load streak or register"
                  value={studentName}
                  onChange={(e) => setStudentName(e.target.value)}
                  disabled={loading}
                  className="w-full bg-slate-950/80 border border-slate-800 rounded-2xl py-3.5 pl-4 pr-10 text-slate-100 placeholder-slate-600 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all text-sm"
                />
              </div>

              {/* Drag & Drop File */}
              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-300 flex items-center gap-2">
                  <FileText className="w-4 h-4 text-indigo-400" />
                  Study PDF Notes
                </label>
                <div
                  onDragEnter={handleDrag}
                  onDragOver={handleDrag}
                  onDragLeave={handleDrag}
                  onDrop={handleDrop}
                  className={`border-2 border-dashed rounded-3xl p-8 text-center cursor-pointer transition-all ${
                    dragActive
                      ? "border-indigo-500 bg-indigo-500/5"
                      : file
                      ? "border-emerald-500/50 bg-emerald-500/5"
                      : "border-slate-800 hover:border-slate-700 bg-slate-950/40"
                  }`}
                  onClick={() => document.getElementById('file-upload').click()}
                >
                  <input
                    id="file-upload"
                    type="file"
                    className="hidden"
                    accept=".pdf"
                    onChange={handleChange}
                    disabled={loading}
                  />
                  
                  {file ? (
                    <div className="flex flex-col items-center gap-2">
                      <div className="w-12 h-12 rounded-xl bg-emerald-500/10 text-emerald-400 flex items-center justify-center border border-emerald-500/20">
                        <FileText className="w-6 h-6" />
                      </div>
                      <span className="font-medium text-slate-200 text-sm max-w-xs truncate">{file.name}</span>
                      <span className="text-xs text-emerald-400">Selected ({(file.size / 1024 / 1024).toFixed(2)} MB)</span>
                    </div>
                  ) : (
                    <div className="flex flex-col items-center gap-2">
                      <div className="w-12 h-12 rounded-xl bg-slate-900 text-slate-400 flex items-center justify-center border border-slate-800">
                        <Upload className="w-6 h-6" />
                      </div>
                      <span className="font-semibold text-slate-200 text-sm">Drag and drop your PDF here</span>
                      <span className="text-xs text-slate-500">or click to browse files</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Submit */}
              <button
                type="submit"
                disabled={loading}
                className="w-full bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-600/50 text-white font-semibold py-4 px-6 rounded-2xl flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/15 hover:scale-101 active:scale-98 transition-all cursor-pointer"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin" />
                    Analyzing Study Notes...
                  </>
                ) : (
                  <>
                    Ingest & Continue
                    <ChevronRight className="w-5 h-5" />
                  </>
                )}
              </button>
            </form>
          </>
        )}

        {/* STEP 2: SESSION SETTINGS (TOPIC & TIMER) */}
        {step === 'settings' && ingestedData && (
          <>
            <div className="text-center mb-8 relative z-10">
              <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-amber-500/10 text-amber-400 mb-4 border border-amber-500/20">
                <Clock className="w-8 h-8" />
              </div>
              <h1 className="text-3xl font-extrabold text-white tracking-tight mb-2">
                Configure <span className="text-gradient">Session</span>
              </h1>
              <p className="text-slate-400 text-sm max-w-sm mx-auto">
                Customize your study targets. Set your timer and pick the topic you want the coach to cover.
              </p>
            </div>

            <form onSubmit={handleSettingsSubmit} className="space-y-6 relative z-10">
              
              {/* Topic Dropdown */}
              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-300 flex items-center gap-2">
                  <BookOpen className="w-4 h-4 text-indigo-400" />
                  Select Topic / Chapter
                </label>
                <select
                  value={selectedTopicId}
                  onChange={(e) => setSelectedTopicId(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-2xl py-3.5 px-4 text-slate-100 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all text-sm cursor-pointer"
                >
                  {ingestedData.topics && ingestedData.topics.length > 0 ? (
                    ingestedData.topics.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.title}
                      </option>
                    ))
                  ) : (
                    <option value="">No topics detected</option>
                  )}
                </select>
              </div>

              {/* Study Mode Selection */}
              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-300 flex items-center gap-2">
                  <BookOpen className="w-4 h-4 text-indigo-400" />
                  Study Mode
                </label>
                <select
                  value={sessionMode}
                  onChange={(e) => setSessionMode(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-2xl py-3.5 px-4 text-slate-100 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all text-sm cursor-pointer"
                >
                  <option value="quiz">Quiz Mode (Active Recall & Spaced Repetition)</option>
                  <option value="teaching">Teaching Mode (Topic Teaching & Doubts Solving)</option>
                </select>
              </div>

              {/* Timer Input */}
              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-300 flex items-center gap-2">
                  <Clock className="w-4 h-4 text-indigo-400" />
                  Study Session Timer (min 25 minutes)
                </label>
                <div className="relative">
                  <input
                    type="number"
                    min="25"
                    value={durationMinutes}
                    onChange={(e) => setDurationMinutes(e.target.value)}
                    placeholder="25"
                    className="w-full bg-slate-950 border border-slate-800 rounded-2xl py-3.5 pl-4 pr-12 text-slate-100 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all text-sm"
                  />
                  <div className="absolute right-4 top-3.5 text-xs text-slate-500 font-bold uppercase">
                    Mins
                  </div>
                </div>
              </div>

              {/* Coach Voice & Personality Dropdown */}
              <div className="space-y-2">
                <label className="text-sm font-semibold text-slate-300 flex items-center gap-2">
                  <User className="w-4 h-4 text-indigo-400" />
                  Coach Voice & Personality
                </label>
                <select
                  value={coachVoice}
                  onChange={(e) => setCoachVoice(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-800 rounded-2xl py-3.5 px-4 text-slate-100 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 transition-all text-sm cursor-pointer"
                >
                  <option value="en-US-EmmaNeural">Emma (Cheerful & Energetic - Recommended)</option>
                  <option value="en-US-BrianNeural">Brian (Casual & Approachable)</option>
                  <option value="en-US-AvaNeural">Ava (Caring & Empathic)</option>
                  <option value="en-US-AndrewNeural">Andrew (Warm & Confident)</option>
                </select>
              </div>

              {/* Submit Start */}
              <button
                type="submit"
                className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-semibold py-4 px-6 rounded-2xl flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/15 hover:scale-101 active:scale-98 transition-all cursor-pointer"
              >
                Launch Tutoring Session
                <ChevronRight className="w-5 h-5" />
              </button>
            </form>
          </>
        )}

      </div>
    </div>
  );
}
