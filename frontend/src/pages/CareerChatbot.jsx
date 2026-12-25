import React, { useState, useRef, useEffect } from 'react';
import { 
  Bot, 
  Send, 
  User, 
  Sparkles, 
  Clock, 
  CheckCircle2, 
  HelpCircle, 
  Loader2, 
  Layers,
  MessageSquare,
  Globe,
  Terminal,
  Copy,
  Check,
  ExternalLink
} from 'lucide-react';
import { sendChatMessage, fetchChatChannels, sendUniversalChatMessage } from '../api/client';

export default function CareerChatbot({ resumeData, matchingResult }) {
  const [messages, setMessages] = useState([
    {
      sender: 'bot',
      text: "👋 Hi! I am your **CareerFit AI Assistant**. Ask me about upcoming placement deadlines, how to prepare for interviews, why a specific company suits your profile, or how to boost your ATS score."
    }
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [suggestedChips, setSuggestedChips] = useState([
    "What opportunities do I have this week?",
    "What should I prepare for my interview?",
    "How do I improve my ATS score?",
    "Why is Software Engineer suitable for me?"
  ]);

  // Multi-channel adapter state (Point 17)
  const [channels, setChannels] = useState([]);
  const [selectedChannel, setSelectedChannel] = useState('telegram');
  const [adapterQuery, setAdapterQuery] = useState('What opportunities do I have this week?');
  const [adapterLoading, setAdapterLoading] = useState(false);
  const [adapterResult, setAdapterResult] = useState(null);
  const [copiedCmd, setCopiedCmd] = useState(false);

  const chatBottomRef = useRef(null);

  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  useEffect(() => {
    async function loadChannels() {
      try {
        const data = await fetchChatChannels();
        if (data?.channels) setChannels(data.channels);
      } catch {
        // Backend may be offline during initial load
      }
    }
    loadChannels();
  }, []);

  const handleTestAdapter = async (e) => {
    if (e) e.preventDefault();
    if (!adapterQuery.trim() || adapterLoading) return;
    setAdapterLoading(true);
    try {
      const res = await sendUniversalChatMessage({
        channel: selectedChannel,
        userId: selectedChannel === 'whatsapp' ? '919876543210' : selectedChannel === 'telegram' ? '123456789' : 'discord_user_42',
        message: adapterQuery,
        contextSkills: resumeData?.extracted_skills || [],
        contextCgpa: 7.8,
        contextTargetJob: matchingResult?.job_skills?.length ? 'Target Role' : 'Software Engineer',
      });
      setAdapterResult(res);
    } catch {
      setAdapterResult({ error: 'Could not reach /api/chat/universal. Make sure FastAPI backend is running.' });
    } finally {
      setAdapterLoading(false);
    }
  };

  const handleCopyCommand = () => {
    navigator.clipboard?.writeText(
      '$env:TELEGRAM_BOT_TOKEN="YOUR_BOTFATHER_TOKEN"; python backend/telegram_bot.py'
    );
    setCopiedCmd(true);
    setTimeout(() => setCopiedCmd(false), 2000);
  };

  const handleSend = async (messageText) => {
    const textToSend = messageText || input;
    if (!textToSend.trim() || loading) return;

    const userMessage = { sender: 'user', text: textToSend };
    setMessages((prev) => [...prev, userMessage]);
    setInput('');
    setLoading(true);

    try {
      const skills = resumeData?.extracted_skills || [];
      const res = await sendChatMessage({
        message: textToSend,
        contextSkills: skills,
        contextCgpa: 7.8,
        contextTargetJob: matchingResult?.job_skills?.length ? 'Target Role' : 'Software Engineer'
      });

      setMessages((prev) => [...prev, { sender: 'bot', text: res.reply }]);
      if (res.suggestions && res.suggestions.length > 0) {
        setSuggestedChips(res.suggestions);
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev, 
        { sender: 'bot', text: "⚠️ Sorry, I encountered an issue connecting to the CareerFit AI Core. Please check if the FastAPI backend is running." }
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      {/* Header */}
      <div>
        <div className="flex items-center space-x-2">
          <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
            Milestone 2 • Points 16 & 17
          </span>
          <span className="text-xs text-slate-400">|</span>
          <span className="text-xs text-slate-500 font-medium">Conversational Career Assistant</span>
        </div>
        <h2 className="text-xl font-bold text-slate-900 mt-1">Universal AI Career Chatbot</h2>
        <p className="text-xs text-slate-600 mt-1">
          Interactive natural language queries powered by the CareerFit Universal Chat API. Ask for deadlines, preparation plans, and profile guidance.
        </p>
      </div>

      {/* Live Telegram Launch Card (Mobile & Desktop) */}
      <div className="bg-gradient-to-r from-sky-600 to-indigo-600 text-white rounded-2xl p-4 sm:p-5 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center space-x-2">
            <span className="inline-flex items-center space-x-1.5 text-[10px] font-bold uppercase tracking-wider bg-white/20 px-2 py-0.5 rounded-full">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-300 animate-pulse" />
              <span>Live on Telegram</span>
            </span>
            <span className="text-xs font-mono text-sky-100">@Careerteam_bot</span>
          </div>
          <h3 className="text-sm sm:text-base font-bold">
            Use CareerFit in Telegram on Mobile or Desktop
          </h3>
          <p className="text-[11px] text-sky-100 leading-relaxed max-w-xl">
            Upload a PDF resume, edit wording (<code>/improve</code>), match jobs (<code>/match</code>), get courses (<code>/courses</code>), check placement readiness (<code>/readiness</code>), track drives (<code>/opportunities</code>), and more.
          </p>
        </div>

        <div className="flex flex-col sm:flex-row gap-2 shrink-0">
          <a
            href="https://t.me/Careerteam_bot"
            target="_blank"
            rel="noopener noreferrer"
            className="px-4 py-2.5 bg-white hover:bg-sky-50 text-sky-700 rounded-xl text-xs font-bold shadow-sm flex items-center justify-center space-x-2 transition-colors"
          >
            <Send size={14} />
            <span>Open in Telegram</span>
            <ExternalLink size={12} />
          </a>
          <a
            href="tg://resolve?domain=Careerteam_bot"
            className="px-3.5 py-2.5 bg-white/15 hover:bg-white/25 text-white border border-white/30 rounded-xl text-xs font-semibold flex items-center justify-center space-x-1.5 transition-colors"
          >
            <span>Open App Directly</span>
          </a>
        </div>
      </div>

      {/* Chat Container */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm flex flex-col h-[600px] overflow-hidden">
        {/* Chat Messages Log */}
        <div className="flex-1 p-5 overflow-y-auto space-y-4">
          {messages.map((msg, idx) => {
            const isBot = msg.sender === 'bot';
            return (
              <div 
                key={idx} 
                className={`flex items-start space-x-3 ${isBot ? '' : 'flex-row-reverse space-x-reverse'}`}
              >
                <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${
                  isBot ? 'bg-indigo-600 text-white shadow-sm' : 'bg-slate-800 text-white'
                }`}>
                  {isBot ? <Bot size={16} /> : <User size={16} />}
                </div>

                <div className={`max-w-[80%] rounded-2xl p-4 text-xs leading-relaxed ${
                  isBot 
                    ? 'bg-slate-50 border border-slate-200 text-slate-800 whitespace-pre-line' 
                    : 'bg-indigo-600 text-white shadow-sm'
                }`}>
                  {msg.text}
                </div>
              </div>
            );
          })}

          {loading && (
            <div className="flex items-center space-x-3 text-slate-400 text-xs py-2">
              <div className="w-8 h-8 rounded-full bg-indigo-50 border border-indigo-200 flex items-center justify-center text-indigo-600">
                <Loader2 size={16} className="animate-spin" />
              </div>
              <span>CareerFit AI Assistant is formulating response...</span>
            </div>
          )}

          <div ref={chatBottomRef} />
        </div>

        {/* Suggestion Chips */}
        {suggestedChips.length > 0 && (
          <div className="px-5 py-2.5 bg-slate-50 border-t border-slate-100 flex flex-wrap gap-1.5 items-center">
            <span className="text-[10px] font-bold uppercase text-slate-400 mr-1 flex items-center space-x-1">
              <Sparkles size={11} className="text-amber-500" />
              <span>Suggested:</span>
            </span>
            {suggestedChips.map((chip, idx) => (
              <button
                key={idx}
                onClick={() => handleSend(chip)}
                className="text-[11px] bg-white border border-slate-200 hover:border-indigo-400 text-slate-700 px-2.5 py-1 rounded-full font-medium transition-all hover:bg-indigo-50/50"
              >
                {chip}
              </button>
            ))}
          </div>
        )}

        {/* Chat Input Bar */}
        <form 
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          className="p-4 bg-white border-t border-slate-200 flex items-center space-x-2"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Type your placement question or prep query..."
            className="flex-1 text-xs border border-slate-300 rounded-xl px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="px-4 py-2.5 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white rounded-xl text-xs font-semibold shadow-sm flex items-center space-x-1.5 transition-colors"
          >
            <span>Send</span>
            <Send size={14} />
          </button>
        </form>
      </div>

      {/* Multi-Channel Adapter Panel (Point 17) */}
      <div className="bg-slate-900 text-slate-200 rounded-2xl p-5 space-y-4 border border-slate-800 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <div className="flex items-center space-x-2 text-indigo-400 font-bold text-xs">
              <Layers size={15} />
              <span>Point 17 — Universal Multi-Channel Chat Adapters</span>
            </div>
            <p className="text-[11px] text-slate-400 mt-1">
              Connect the exact same CareerFit AI Core to Telegram, WhatsApp, Discord, or any mobile app via <code>/api/chat/universal</code>.
            </p>
          </div>
          <span className="inline-flex items-center space-x-1.5 text-[10px] font-semibold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 px-2.5 py-1 rounded-full self-start sm:self-auto">
            <Globe size={11} />
            <span>Platform-Independent</span>
          </span>
        </div>

        {/* Channel Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
          {(channels.length ? channels : [
            { id: 'web', name: 'Web Chat', endpoint: '/api/chat/message', status: 'active' },
            { id: 'telegram', name: 'Telegram Bot', endpoint: '/api/chat/webhook/telegram', status: 'ready_for_token' },
            { id: 'whatsapp', name: 'WhatsApp', endpoint: '/api/chat/webhook/whatsapp', status: 'ready_for_token' },
            { id: 'discord', name: 'Discord / Generic', endpoint: '/api/chat/webhook/discord', status: 'active' },
          ]).map((ch) => {
            const isConfigured = ch.status === 'active' || ch.status === 'configured';
            return (
              <div
                key={ch.id}
                className="bg-slate-800/70 border border-slate-700/80 rounded-xl p-3 space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-white">{ch.name}</span>
                  <span
                    className={`w-2 h-2 rounded-full ${isConfigured ? 'bg-emerald-400' : 'bg-amber-400'}`}
                    title={ch.status}
                  />
                </div>
                <div className="text-[10px] text-slate-400 font-mono truncate">{ch.endpoint}</div>
                <div className={`text-[10px] font-medium ${isConfigured ? 'text-emerald-300' : 'text-amber-300'}`}>
                  {ch.status === 'active' ? 'Live' : ch.status === 'configured' ? 'Token Connected' : 'Add Token to Go Live'}
                </div>
              </div>
            );
          })}
        </div>

        {/* Interactive Channel Simulator */}
        <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-semibold text-slate-300 flex items-center space-x-1.5">
              <MessageSquare size={13} className="text-indigo-400" />
              <span>Test Universal Adapter Payload</span>
            </span>
            <div className="flex space-x-1.5">
              {['telegram', 'whatsapp', 'discord'].map((ch) => (
                <button
                  key={ch}
                  type="button"
                  onClick={() => {
                    setSelectedChannel(ch);
                    setAdapterResult(null);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-[10px] font-semibold capitalize transition-colors ${
                    selectedChannel === ch
                      ? 'bg-indigo-600 text-white'
                      : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                  }`}
                >
                  {ch}
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={handleTestAdapter} className="flex items-center space-x-2">
            <input
              type="text"
              value={adapterQuery}
              onChange={(e) => setAdapterQuery(e.target.value)}
              placeholder={`Simulate a ${selectedChannel} message...`}
              className="flex-1 bg-slate-900 border border-slate-700 text-slate-100 text-xs rounded-lg px-3 py-2 focus:outline-none focus:border-indigo-500"
            />
            <button
              type="submit"
              disabled={adapterLoading}
              className="px-3.5 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-semibold rounded-lg"
            >
              {adapterLoading ? 'Testing...' : 'Simulate'}
            </button>
          </form>

          {adapterResult && (
            <div className="bg-slate-900 border border-slate-800 rounded-lg p-3 text-[11px] font-mono overflow-x-auto">
              {adapterResult.error ? (
                <span className="text-rose-400">{adapterResult.error}</span>
              ) : (
                <pre className="text-emerald-300 whitespace-pre-wrap">
                  {JSON.stringify(adapterResult.platform_payload, null, 2)}
                </pre>
              )}
            </div>
          )}
        </div>

        {/* One-line Telegram Polling Command */}
        <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 flex items-center justify-between gap-3">
          <div className="flex items-center space-x-2 min-w-0">
            <Terminal size={14} className="text-indigo-400 shrink-0" />
            <code className="text-[11px] text-slate-300 truncate">
              $env:TELEGRAM_BOT_TOKEN=&quot;YOUR_BOTFATHER_TOKEN&quot;; python backend/telegram_bot.py
            </code>
          </div>
          <button
            type="button"
            onClick={handleCopyCommand}
            className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg text-[10px] font-semibold flex items-center space-x-1 shrink-0"
          >
            {copiedCmd ? <Check size={12} className="text-emerald-400" /> : <Copy size={12} />}
            <span>{copiedCmd ? 'Copied' : 'Copy'}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
