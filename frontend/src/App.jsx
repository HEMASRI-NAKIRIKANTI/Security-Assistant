
import { useAuth0 } from "@auth0/auth0-react";
import { useState, useRef, useEffect } from "react";

export default function App() {
  const { loginWithRedirect, logout, isAuthenticated, getAccessTokenSilently } = useAuth0();
  const [query, setQuery] = useState("");
  const [responseText, setResponseText] = useState("");
  const [messages, setMessages] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [status, setStatus] = useState(null);
  const controllerRef = useRef(null);
  const [feedback, setFeedback] = useState(null); // 'up' | 'down' | null
  const [feedbackByIndex, setFeedbackByIndex] = useState({});
  const [copied, setCopied] = useState(false);

  // Send request and stream response incrementally to the UI (multi-turn)
  async function send() {
    if (!query.trim()) return;

    // prepare history to send (previous messages only)
    const history = messages.map((m) => ({ role: m.role, text: m.text }));

    // add user message to local conversation immediately
    setMessages((prev) => [...prev, { role: 'user', text: query }]);
    setResponseText("");
    setStatus(null);
    setIsLoading(true);
    setFeedback(null);

    try {
      const token = await getAccessTokenSilently();

      const res = await fetch("http://localhost:8000/api/ai-assistant", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer " + token
        },
        body: JSON.stringify({ message: query, history })
      });

      setStatus(res.status);

      if (!res.ok) {
        const txt = await res.text();
        setResponseText(`Error ${res.status}: ${txt}`);
        setIsLoading(false);
        return;
      }

      // streaming reader
      if (!res.body) {
        const txt = await res.text();
        // push assistant message
        setMessages((prev) => [...prev, { role: 'assistant', text: txt }]);
        setIsLoading(false);
        setResponseText("");
        setQuery("");
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let done = false;
      let acc = "";

      // While streaming, show the partial assistant reply in the panel
      while (!done) {
        const { value, done: d } = await reader.read();
        if (value) {
          const chunk = decoder.decode(value, { stream: true });
          acc += chunk;
          setResponseText(acc);
        }
        done = d;
      }

      // streaming finished — append assistant message to conversation
      setMessages((prev) => [...prev, { role: 'assistant', text: acc }]);
      setIsLoading(false);
      setResponseText("");
      setQuery("");

    } catch (err) {
      console.error("SEND ERROR:", err);
      setResponseText(`Request failed: ${err.message}`);
      setIsLoading(false);
    }
  }

  function clear() {
    setQuery("");
    setResponseText("");
    setStatus(null);
    setMessages([]);
  }

  async function copyResponse() {
    try {
      // prefer the streaming responseText if present, otherwise the last assistant message
      let toCopy = responseText;
      if (!toCopy) {
        const last = [...messages].reverse().find((m) => m.role === 'assistant');
        toCopy = last ? last.text : '';
      }
      if (!toCopy) return;
      await navigator.clipboard.writeText(toCopy);
      setCopied(true);
      setTimeout(() => setCopied(false), 1400);
    } catch (e) {
      console.error("Copy failed", e);
    }
  }

  async function handleFeedback(type) {
    // toggle locally
    const next = feedback === type ? null : type;
    setFeedback(next);

    // Only send feedback when user explicitly marks up/down (not when toggling off)
    if (!next) return;

    try {
      const token = await getAccessTokenSilently();
      // pick latest question and response
      const lastUser = [...messages].reverse().find((m) => m.role === 'user') || { text: query };
      const lastAssistant = responseText || [...messages].reverse().find((m) => m.role === 'assistant')?.text || null;

      await fetch("http://localhost:8000/api/feedback", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer " + token,
        },
        body: JSON.stringify({ feedback: next, question: lastUser?.text || null, response: lastAssistant || null }),
      });
    } catch (err) {
      console.error("Feedback submit failed", err);
    }
  }

  // Per-message feedback (small thumbs inside assistant bubbles)
  async function handleMessageFeedback(index, type) {
    // toggle locally
    setFeedbackByIndex((prev) => {
      const current = prev[index];
      const next = current === type ? null : type;
      return { ...prev, [index]: next };
    });

    // if toggled off, don't send
    const currentForIndex = feedbackByIndex[index];
    const nextIsOn = currentForIndex !== type;
    if (!nextIsOn) return;

    // find assistant message text and its preceding user question
    const assistant = messages[index];
    if (!assistant || assistant.role !== 'assistant') return;
    // find preceding user
    let question = null;
    for (let i = index - 1; i >= 0; --i) {
      if (messages[i].role === 'user') { question = messages[i].text; break; }
    }

    try {
      const token = await getAccessTokenSilently();
      await fetch("http://localhost:8000/api/feedback", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer " + token,
        },
        body: JSON.stringify({ feedback: type, question: question || null, response: assistant.text || null }),
      });
    } catch (err) {
      console.error("Feedback submit failed", err);
    }
  }

  const panelRef = useRef(null);

  useEffect(() => {
    // scroll response panel to bottom on new message or streaming update
    if (panelRef.current) {
      try {
        panelRef.current.scrollTop = panelRef.current.scrollHeight;
      } catch (e) {
        // ignore
      }
    }
    return () => {
      // cleanup if any
    };
  }, [messages, responseText, isLoading]);

  return (
    <div className="app-container" style={{ padding: 24, maxWidth: 920, margin: "20px auto", fontFamily: 'Segoe UI, Roboto, Arial', color: '#222' }}>
      {!isAuthenticated ? (
        <div style={{ textAlign: 'center', padding: 40 }}>
          <button onClick={() => loginWithRedirect()} style={{ padding: '10px 20px', fontSize: 16, borderRadius: 6, cursor: 'pointer' }}>Login</button>
          <div style={{ marginTop: 10, color: '#666' }}>Please sign in to use the assistant.</div>
        </div>
      ) : (
        <>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 18 }}>
            <div>
              <h1 style={{ margin: 0, fontSize: 22 }}>AI DevSecOps Assistant</h1>
              <div style={{ color: '#666', fontSize: 13, marginTop: 4 }}>Classic UI — concise, readable, and focused on the response.</div>
            </div>
            <div>
              <button onClick={() => logout({ logoutParams: { returnTo: window.location.origin } })} style={{ padding: '8px 12px', borderRadius: 6 }}>Logout</button>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 0, height: '100vh', overflow: 'hidden' }}>
            <div style={{ background: '#fff', borderRadius: 0, padding: 14, flex: 1, border: 'none', boxShadow: 'none', overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, paddingBottom: 10, borderBottom: '1px solid #eee' }}>
                <strong style={{ fontSize: 15 }}>Conversation</strong>
                <div style={{ fontSize: 12, color: '#666' }}>{isLoading ? 'Streaming...' : (status ? `HTTP ${status}` : '')}</div>
              </div>

              <div ref={panelRef} className="response-panel" style={{ whiteSpace: 'pre-wrap', fontFamily: 'Georgia, "Times New Roman", serif', fontSize: 14, lineHeight: 1.5, flex: 1, overflow: 'auto', color: '#111' }}>
                <div className="chat-list">
                  {messages.length === 0 && !responseText && (
                    <div style={{ color: '#999' }}>No conversation yet — ask a question to start.</div>
                  )}

                  {messages.map((m, idx) => (
                    <div key={idx} className={`chat-row ${m.role}`}>
                      <div className={`avatar ${m.role}`} aria-hidden>{m.role === 'user' ? 'You' : 'AI'}</div>
                      <div className={`chat-bubble ${m.role}`}>
                        <div className="bubble-text">{m.text}</div>
                        {m.role === 'assistant' && (
                          <div className="msg-thumbs">
                            <button
                              className={`msg-thumb up ${feedbackByIndex[idx] === 'up' ? 'selected' : ''}`}
                              title="Helpful"
                              onClick={() => handleMessageFeedback(idx, 'up')}
                            >
                              👍
                            </button>
                            <button
                              className={`msg-thumb down ${feedbackByIndex[idx] === 'down' ? 'selected' : ''}`}
                              title="Not helpful"
                              onClick={() => handleMessageFeedback(idx, 'down')}
                            >
                              👎
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}

                  {isLoading && responseText && (
                    <div className="chat-row assistant">
                      <div className={`avatar assistant`} aria-hidden>AI</div>
                      <div className="chat-bubble assistant partial">
                        <div className="bubble-text">{responseText}<span className="cursor">▍</span></div>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* removed global feedback buttons - using per-message thumbs */}
            </div>

            {/* Chat input footer - static, not fixed */}
            <div className="chat-footer-static" style={{ flexShrink: 0, borderTop: '1px solid #eee', borderRadius: 0 }}>
              <div className="refs">
                <div className="refs-label">Try suggestions:</div>
                <div className="ref-chips">
                  {[
                    'Summarize recent CVEs in my report',
                    'How to remediate dependency vulnerability',
                    'Steps to run a quick container scan'
                  ].map((r, i) => (
                    <button key={i} className="ref-chip" onClick={() => { setQuery(r); }}>
                      {r}
                    </button>
                  ))}
                </div>
              </div>

              <div className="chat-input-row">
                <input
                  className="chat-input"
                  placeholder="Type your question here..."
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } }}
                />

                <div style={{ display: 'flex', gap: 8 }}>
                  <button onClick={send} className="btn-primary" disabled={isLoading || !query.trim()}>{isLoading ? 'Sending...' : 'Send'}</button>
                  <button onClick={clear} className="btn-ghost">Clear</button>
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
