"use client";
import { useState, useEffect, useRef } from "react";
import AssistantExtras from "@/components/chat/AssistantExtras";
import AuthPromptCard from "@/components/chat/AuthPromptCard";
import SendErrorBanner from "@/components/chat/SendErrorBanner";
import { DEMARCHES, type FailedSend, type UiMessage } from "@/components/chat/chatTypes";
import {
  CHAT_MESSAGE_MAX_LENGTH,
  sendMessage,
} from "@/lib/api";
import { getOrCreateGuestSession } from "@/lib/guestSession";
import Navbar from "@/components/Navbar";

export default function Home() {
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [failed, setFailed] = useState<FailedSend | null>(null);
  const [demarche, setDemarche] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [session, setSession] = useState<{ id: string; token: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [isInitializing, setIsInitializing] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Initialiser une session visiteur au chargement (avec réutilisation)
  useEffect(() => {
    let active = true;

    async function init() {
      const welcomeMessage = "Bonjour ! Je suis SmartCampus AI. Je suis là pour vous aider à trouver la formation idéale à l'IIT ou à l'ISB. Que souhaitez-vous savoir ?";

      try {
        const data = await getOrCreateGuestSession();
        if (!active) return;

        setSession({ id: data.guest_session_id, token: data.guest_token });
        setMessages([{ role: "assistant", content: welcomeMessage }]);
      } catch (error) {
        if (!active) return;
        const message =
          error instanceof Error
            ? error.message
            : "Impossible d'initialiser la session visiteur.";
        setMessages([{ role: "assistant", content: message }]);
      } finally {
        if (active) setIsInitializing(false);
      }
    }

    void init();
    return () => {
      active = false;
    };
  }, []);

  // Scroll automatique vers le bas
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  // `retry` : le message utilisateur est déjà affiché, on le renvoie sans le dupliquer.
  const submit = async (text: string, retry = false) => {
    if (!text.trim() || !session || loading) return;
    setFailed(null);
    if (!retry) setMessages((prev) => [...prev, { role: "user", content: text }]);
    setLoading(true);

    try {
      const data = await sendMessage(session.id, session.token, text);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.answer,
          sources: data.sources ?? [],
          clarificationQuestions: data.clarification_questions ?? [],
          degraded: data.degraded ?? false,
        },
      ]);
    } catch (error) {
      setFailed({
        text,
        reason:
          error instanceof Error && error.message
            ? `Votre message n'a pas pu être envoyé : ${error.message}`
            : "Votre message n'a pas pu être envoyé. Vérifiez votre connexion.",
      });
    } finally {
      setLoading(false);
      // Remettre le focus sur l'input
      setTimeout(() => inputRef.current?.focus(), 100);
    }
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    const userMsg = input;
    setInput("");
    await submit(userMsg);
  };

  const lastUserMessage = [...messages].reverse().find((m) => m.role === "user")?.content;
  const pickClarification = (question: string) => {
    setInput(`À la question « ${question} » : `);
    inputRef.current?.focus();
  };

  return (
    <div className="candidate-shell flex h-screen flex-col font-sans selection:bg-indigo-100">
      <Navbar />

      {/* 💬 Zone de Chat */}
      <main className="flex-1 overflow-y-auto w-full max-w-3xl mx-auto px-4 py-8 flex flex-col gap-6 scrollbar-thin scrollbar-thumb-slate-300 scrollbar-track-transparent">
        
        {isInitializing && (
          <div className="flex flex-col justify-center items-center h-full gap-4">
            <div className="animate-spin rounded-full h-12 w-12 border-[3px] border-indigo-100 border-t-indigo-500 shadow-lg shadow-indigo-100"></div>
            <p className="text-sm text-slate-500 font-medium animate-pulse">Initialisation de votre session sécurisée...</p>
          </div>
        )}

        {/* Accueil visiteur : bandeau + suggestions */}
        {!isInitializing && messages.length <= 1 && (
          <section className="sc-hero px-6 py-7 sm:px-8">
            <span className="sc-glass inline-flex rounded-full px-3 py-1 text-[11px] font-semibold tracking-wide">
              Orientation IIT &amp; ISB ✦
            </span>
            <h2 className="mt-4 text-2xl font-bold tracking-tight sm:text-3xl">
              Trouvez la formation faite pour vous
            </h2>
            <p className="mt-2 max-w-xl text-sm leading-6 text-violet-100/90">
              Posez vos questions en français, en tunisien ou en arabizi : formations, frais,
              conditions d&apos;admission, débouchés.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {[
                "Quelles formations propose l'IIT ?",
                "Combien coûte la formation Architecture ?",
                "Quelles sont les conditions d'admission ?",
                "9adeh soum el génie civil ?",
              ].map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => {
                    setInput(suggestion);
                    inputRef.current?.focus();
                  }}
                  className="sc-glass rounded-full px-3.5 py-2 text-xs font-medium text-white transition hover:bg-white/25"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </section>
        )}

        {!isInitializing && messages.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"} animate-in fade-in slide-in-from-bottom-4 duration-500`}>
            
            {/* Avatar de l'IA */}
            {msg.role === "assistant" && (
              <div className="w-10 h-10 bg-gradient-to-br from-indigo-500 to-violet-600 rounded-2xl flex items-center justify-center mr-4 mt-1 flex-shrink-0 shadow-md shadow-indigo-300/50">
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" className="w-6 h-6 text-white">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M4.26 10.147a60.436 60.436 0 00-.491 6.347A48.627 48.627 0 0112 20.904a48.627 48.627 0 018.232-4.41 60.46 60.46 0 00-.491-6.347m-15.482 0a50.57 50.57 0 00-2.658-.813A59.905 59.905 0 0112 3.493a59.902 59.902 0 0110.499 5.229 50.552 50.552 0 00-2.658.813m-15.482 0A50.57 50.57 0 0112 13.489a50.57 50.57 0 017.74-3.342M6.75 15a.75.75 0 100-1.5.75.75 0 000 1.5zm0 0v-3.675A55.378 55.378 0 0112 8.443m-7.007 11.55A5.981 5.981 0 006.75 15.75v-1.5" />
                </svg>
              </div>
            )}
            
            <div 
              className={`max-w-[85%] md:max-w-[75%] p-4 text-[15px] leading-relaxed shadow-sm ${
                msg.role === "user" 
                  ? "rounded-2xl rounded-tr-md bg-gradient-to-br from-indigo-600 to-violet-500 text-white shadow-md shadow-indigo-300/40"
                  : "rounded-2xl rounded-tl-md border border-[#ebe8fa] bg-white text-slate-700 shadow-[0_10px_28px_-18px_rgba(63,43,196,0.35)]"
              }`}
            >
              {msg.content}
              <AssistantExtras
                message={msg}
                onPickClarification={pickClarification}
                onRetry={lastUserMessage ? () => void submit(lastUserMessage, true) : undefined}
                retryDisabled={loading}
              />
            </div>
          </div>
        ))}

        {/* Indicateur de frappe (Loading) */}
        {loading && (
          <div className="flex justify-start animate-in fade-in slide-in-from-bottom-2">
            <div className="w-10 h-10 bg-gradient-to-br from-indigo-500 to-violet-600 rounded-2xl flex items-center justify-center mr-4 mt-1 flex-shrink-0 shadow-md shadow-indigo-300/50">
              <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor" className="w-6 h-6 text-white">
                <path strokeLinecap="round" strokeLinejoin="round" d="M4.26 10.147a60.436 60.436 0 00-.491 6.347A48.627 48.627 0 0112 20.904a48.627 48.627 0 018.232-4.41 60.46 60.46 0 00-.491-6.347m-15.482 0a50.57 50.57 0 00-2.658-.813A59.905 59.905 0 0112 3.493a59.902 59.902 0 0110.499 5.229 50.552 50.552 0 00-2.658.813m-15.482 0A50.57 50.57 0 0112 13.489a50.57 50.57 0 017.74-3.342M6.75 15a.75.75 0 100-1.5.75.75 0 000 1.5zm0 0v-3.675A55.378 55.378 0 0112 8.443m-7.007 11.55A5.981 5.981 0 006.75 15.75v-1.5" />
              </svg>
            </div>
            <div className="bg-white border border-slate-200/60 p-4 rounded-[20px] rounded-tl-[4px] shadow-sm flex gap-1.5 items-center h-[52px]">
              <div className="w-2 h-2 bg-slate-300 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></div>
              <div className="w-2 h-2 bg-slate-300 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></div>
              <div className="w-2 h-2 bg-slate-300 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></div>
            </div>
          </div>
        )}
        <div ref={bottomRef} className="h-4" />
      </main>

      {/* ⌨️ Barre de saisie (Input) Moderne */}
      <footer className="sticky bottom-0 z-10 border-t border-[#ece9fb] bg-white/80 py-5 backdrop-blur-xl">
        <div className="max-w-3xl mx-auto px-4 md:px-6">
          {failed && (
            <SendErrorBanner
              reason={failed.reason}
              disabled={loading}
              onRetry={() => void submit(failed.text, true)}
              onDismiss={() => setFailed(null)}
            />
          )}
          {demarche && <AuthPromptCard demarcheKey={demarche} onClose={() => setDemarche(null)} />}
          <div className="mb-3 flex flex-wrap items-center gap-2" aria-label="Démarches personnelles">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Démarches</span>
            {DEMARCHES.map((item) => (
              <button key={item.key} type="button" onClick={() => setDemarche(item.key)}
                className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:border-indigo-300 hover:text-indigo-700">
                {item.label}
              </button>
            ))}
          </div>
          <form 
            onSubmit={handleSend} 
            className="relative flex items-end gap-2 rounded-2xl border border-slate-200 bg-white p-2.5 shadow-[0_4px_16px_rgba(15,23,42,0.06)] transition focus-within:border-indigo-300 focus-within:ring-4 focus-within:ring-indigo-500/10"
          >
            <input
              ref={inputRef}
              type="text"
              value={input}
              maxLength={CHAT_MESSAGE_MAX_LENGTH}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Posez votre question sur les formations, débouchés..."
              className="w-full bg-transparent text-slate-800 text-[15px] px-3 py-3.5 focus:outline-none placeholder:text-slate-400"
              disabled={loading || isInitializing}
            />
            <button 
              type="submit" 
              disabled={loading || !input.trim() || isInitializing} 
              className="sc-btn-primary group flex shrink-0 rounded-xl p-3.5 font-semibold disabled:cursor-not-allowed disabled:opacity-40"
            >
              {/* Icône d'envoi SVG */}
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 transition-transform duration-300">
                <path d="M3.478 2.404a.75.75 0 0 0-.926.941l2.432 7.905H13.5a.75.75 0 0 1 0 1.5H4.984l-2.432 7.905a.75.75 0 0 0 .926.94 60.519 60.519 0 0 0 18.445-8.986.75.75 0 0 0 0-1.218A60.517 60.517 0 0 0 3.478 2.404Z" />
              </svg>
            </button>
          </form>
          
          <p className="text-center text-[11px] text-slate-400 mt-4 font-medium">
            SmartCampus AI est une IA. Vérifiez toujours les informations importantes auprès de l&apos;administration.
          </p>
        </div>
      </footer>
    </div>
  );
}