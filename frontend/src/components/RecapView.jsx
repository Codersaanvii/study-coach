import React, { useEffect, useRef } from 'react';
import { Award, Zap, Clock, CheckCircle2, XCircle, ChevronRight, BookOpen, AlertCircle } from 'lucide-react';

export default function RecapView({ recapData, onRestart }) {
  const { recap_text, audio_b64, metrics } = recapData;
  const audioRef = useRef(null);

  // Play recap audio once automatically on load
  useEffect(() => {
    if (audio_b64) {
      try {
        const audioUrl = `data:audio/mp3;base64,${audio_b64}`;
        const newAudio = new Audio(audioUrl);
        audioRef.current = newAudio;
        newAudio.play();
      } catch (err) {
        console.error("Failed to play recap audio:", err);
      }
    }
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
      }
    };
  }, [audio_b64]);

  const totalQuestions = metrics.questions_asked || 0;
  const correctCount = metrics.correct_answers || 0;
  const wrongCount = totalQuestions - correctCount;
  const accuracy = totalQuestions > 0 ? Math.round((correctCount / totalQuestions) * 100) : 100;
  
  // Format seconds to MM:SS
  const formatDuration = (seconds) => {
    if (!seconds) return "0:00";
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins}:${secs < 10 ? '0' : ''}${secs}`;
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 animated-bg">
      <div className="w-full max-w-2xl glass-panel glow-indigo p-8 rounded-3xl relative overflow-hidden">
        {/* Glowing backgrounds */}
        <div className="absolute top-0 right-0 w-32 h-32 bg-indigo-500/10 rounded-full blur-3xl text-indigo-400"></div>
        <div className="absolute bottom-0 left-0 w-32 h-32 bg-pink-500/10 rounded-full blur-3xl"></div>

        <div className="text-center mb-8 relative z-10">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-amber-500/10 text-amber-400 mb-4 border border-amber-500/20">
            <Award className="w-8 h-8" />
          </div>
          <h1 className="text-3xl font-extrabold text-white tracking-tight mb-2">
            Session <span className="text-gradient">Completed!</span>
          </h1>
          <p className="text-slate-400 text-sm max-w-sm mx-auto">
            Here is your progress update and spaced repetition schedule.
          </p>
        </div>

        {/* Coach voice transcription bubble */}
        {recap_text && (
          <div className="mb-8 p-5 bg-indigo-500/5 border border-indigo-500/10 rounded-2xl relative z-10">
            <h4 className="text-xs font-bold uppercase tracking-widest text-indigo-400 mb-2 flex items-center gap-1.5">
              <span>🎙️</span> Coach Recap
            </h4>
            <p className="text-slate-300 text-sm leading-relaxed italic">
              "{recap_text}"
            </p>
          </div>
        )}

        {/* Metrics Grid */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8 relative z-10">
          {/* Accuracy Card */}
          <div className="bg-slate-950/50 border border-slate-900 p-4 rounded-2xl text-center">
            <div className="flex justify-center text-indigo-400 mb-2">
              <CheckCircle2 className="w-6 h-6" />
            </div>
            <span className="text-xs text-slate-500 font-semibold block uppercase">Accuracy</span>
            <span className="text-2xl font-bold text-white">{accuracy}%</span>
          </div>

          {/* Streak Card */}
          <div className="bg-slate-950/50 border border-slate-900 p-4 rounded-2xl text-center">
            <div className="flex justify-center text-amber-500 mb-2">
              <Zap className="w-6 h-6" />
            </div>
            <span className="text-xs text-slate-500 font-semibold block uppercase">Streak</span>
            <span className="text-2xl font-bold text-white">{metrics.streak_days} Days</span>
          </div>

          {/* Duration Card */}
          <div className="bg-slate-950/50 border border-slate-900 p-4 rounded-2xl text-center">
            <div className="flex justify-center text-sky-400 mb-2">
              <Clock className="w-6 h-6" />
            </div>
            <span className="text-xs text-slate-500 font-semibold block uppercase">Duration</span>
            <span className="text-2xl font-bold text-white">{formatDuration(metrics.duration_seconds)}</span>
          </div>

          {/* Answer Ratio Card */}
          <div className="bg-slate-950/50 border border-slate-900 p-4 rounded-2xl text-center">
            <div className="flex justify-center text-emerald-400 mb-2">
              <span className="text-sm font-bold bg-emerald-400/10 px-2 py-0.5 rounded text-emerald-400">
                {correctCount}/{totalQuestions}
              </span>
            </div>
            <span className="text-xs text-slate-500 font-semibold block uppercase">Answers</span>
            <span className="text-sm font-semibold text-slate-300">
              <span className="text-emerald-400 font-bold">{correctCount}</span> R / <span className="text-rose-400 font-bold">{wrongCount}</span> W
            </span>
          </div>
        </div>

        {/* Topics covered / Weak spots details */}
        <div className="space-y-4 mb-8 relative z-10">
          <div className="bg-slate-950/40 border border-slate-900 p-5 rounded-2xl">
            <h3 className="text-sm font-bold text-slate-300 flex items-center gap-2 mb-3">
              <BookOpen className="w-4 h-4 text-indigo-400" />
              Topics Covered
            </h3>
            {metrics.topics_covered && metrics.topics_covered.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {metrics.topics_covered.map((title, i) => (
                  <span key={i} className="text-xs bg-indigo-500/10 border border-indigo-500/20 text-indigo-300 py-1.5 px-3 rounded-full font-medium">
                    {title}
                  </span>
                ))}
              </div>
            ) : (
              <span className="text-xs text-slate-500 italic">No specific topics covered.</span>
            )}
          </div>

          {metrics.weak_spots && metrics.weak_spots.length > 0 && (
            <div className="bg-slate-950/40 border border-slate-900 p-5 rounded-2xl">
              <h3 className="text-sm font-bold text-slate-300 flex items-center gap-2 mb-3">
                <AlertCircle className="w-4 h-4 text-rose-400" />
                Focus Areas for Next Session
              </h3>
              <div className="flex flex-wrap gap-2">
                {metrics.weak_spots.map((title, i) => (
                  <span key={i} className="text-xs bg-rose-500/10 border border-rose-500/20 text-rose-300 py-1.5 px-3 rounded-full font-medium">
                    {title}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* End Session Button */}
        <button
          onClick={onRestart}
          className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-semibold py-4 px-6 rounded-2xl flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/15 hover:shadow-indigo-600/25 active:scale-98 transition-all relative z-10 cursor-pointer"
        >
          Return to Study Hub
          <ChevronRight className="w-5 h-5" />
        </button>
      </div>
    </div>
  );
}
