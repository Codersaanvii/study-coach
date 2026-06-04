import React, { useState } from 'react';
import { Loader2 } from 'lucide-react';
import UploadView from './components/UploadView';
import SessionView from './components/SessionView';
import RecapView from './components/RecapView';
import { apiClient } from './api/client';

export default function App() {
  const [view, setView] = useState('upload'); // 'upload' | 'session' | 'recap'
  const [studentData, setStudentData] = useState(null);
  const [sessionData, setSessionData] = useState(null);
  const [recapData, setRecapData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Handle successful PDF ingestion
  const handleUploadSuccess = async (data) => {
    setStudentData(data);
    setLoading(true);
    setError('');
    
    try {
      // Automatically trigger and start the session
      const startRes = await apiClient.startSession(
        data.studentId,
        data.selectedTopicId,
        data.durationMinutes,
        data.coachVoice,
        data.sessionMode
      );
      setSessionData(startRes);
      setView('session');
    } catch (err) {
      console.error("Failed to start session:", err);
      setError(err.response?.data?.detail || "Uploaded PDF successfully, but failed to start session. Check backend logs.");
      // Stay on upload view to let them retry starting
    } finally {
      setLoading(false);
    }
  };

  // Handle session conclusion
  const handleSessionEnd = (recap) => {
    setRecapData(recap);
    setView('recap');
  };

  // Restart hub
  const handleRestart = () => {
    setView('upload');
    setStudentData(null);
    setSessionData(null);
    setRecapData(null);
    setError('');
  };

  // Loading Screen for transitions
  if (loading) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center animated-bg text-slate-100 p-6">
        <div className="glass-panel p-8 rounded-3xl flex flex-col items-center gap-4 text-center max-w-sm w-full">
          <Loader2 className="w-10 h-10 text-indigo-400 animate-spin" />
          <h2 className="text-xl font-bold text-white">Starting Study Session</h2>
          <p className="text-sm text-slate-400">
            Analyzing spaced repetition schedule and loading study materials...
          </p>
        </div>
      </div>
    );
  }

  // Error overlay
  if (error) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center animated-bg text-slate-100 p-6">
        <div className="glass-panel p-8 rounded-3xl flex flex-col items-center gap-4 text-center max-w-md w-full border-rose-500/20">
          <span className="text-4xl">⚠️</span>
          <h2 className="text-xl font-bold text-rose-400">Something went wrong</h2>
          <p className="text-sm text-slate-400 leading-relaxed">
            {error}
          </p>
          <button
            onClick={handleRestart}
            className="mt-4 px-6 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white font-semibold rounded-xl text-sm transition-all"
          >
            Go back to Hub
          </button>
        </div>
      </div>
    );
  }

  // Render correct view based on navigation state
  switch (view) {
    case 'upload':
      return <UploadView onUploadSuccess={handleUploadSuccess} />;
    case 'session':
      return (
        <SessionView
          sessionData={sessionData}
          onSessionEnd={handleSessionEnd}
        />
      );
    case 'recap':
      return (
        <RecapView
          recapData={recapData}
          onRestart={handleRestart}
        />
      );
    default:
      return <UploadView onUploadSuccess={handleUploadSuccess} />;
  }
}
