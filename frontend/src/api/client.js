import axios from 'axios';

// The Vite server proxies '/api' to the backend 'http://localhost:8000'
const API_BASE = '/api';

export const apiClient = {
  /**
   * Uploads the PDF study notes and sets up the student profile.
   */
  uploadDocument: async (studentName, file) => {
    const formData = new FormData();
    formData.append('student_name', studentName);
    formData.append('file', file);

    const response = await axios.post(`${API_BASE}/upload`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  /**
   * Starts a tutoring session for a student with selected topic and timer.
   */
  startSession: async (studentId, selectedTopicId, durationMinutes, coachVoice, sessionMode) => {
    const response = await axios.post(`${API_BASE}/session/start`, {
      student_id: studentId,
      selected_topic_id: selectedTopicId,
      duration_minutes: durationMinutes,
      coach_voice: coachVoice,
      session_mode: sessionMode,
    });
    return response.data;
  },

  /**
   * Transcribes recorded audio blob using the Whisper endpoint.
   */
  transcribeAudio: async (audioBlob) => {
    const formData = new FormData();
    formData.append('file', audioBlob, 'recording.wav');

    const response = await axios.post(`${API_BASE}/session/transcribe`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  /**
   * Sends the transcribed text response or silence events.
   */
  respondSession: async (sessionId, transcript, silenceTimeout = null, sessionState = null) => {
    const response = await axios.post(`${API_BASE}/session/respond`, {
      session_id: sessionId,
      transcript: transcript,
      silence_timeout: silenceTimeout,
      session_state: sessionState,
    });
    return response.data;
  },

  /**
   * Ends the current study session and aggregates progress recap.
   */
  endSession: async (sessionId, sessionState = null) => {
    const response = await axios.post(`${API_BASE}/session/end`, {
      session_id: sessionId,
      session_state: sessionState,
    });
    return response.data;
  },

  /**
   * Fetches all topics with mastery levels for a student.
   */
  getTopics: async (studentId) => {
    const response = await axios.get(`${API_BASE}/topics`, {
      params: { student_id: studentId },
    });
    return response.data;
  },

  /**
   * Fetches top 3 weak spots if they have 3+ sessions.
   */
  getWeakSpots: async (studentId) => {
    const response = await axios.get(`${API_BASE}/student/weakspots`, {
      params: { student_id: studentId },
    });
    return response.data;
  },

  /**
   * Gets list of topics due for review today.
   */
  getTodaySchedule: async (studentId) => {
    const response = await axios.get(`${API_BASE}/schedule/today`, {
      params: { student_id: studentId },
    });
    return response.data;
  },
};
