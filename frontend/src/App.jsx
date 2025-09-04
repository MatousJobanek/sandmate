import React, { useState, useRef, useEffect, useCallback } from 'react';
import { marked } from 'marked';
import './App.css';

const API_BASE_URL = '/api';
// WebSocket URL that works for both development and production
const getWebSocketURL = () => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.hostname;

    // In development, frontend runs on port 3000, backend on 8000
    if (host === 'localhost' || host === '127.0.0.1') {
        return `${protocol}//${host}:8000/ws/chat`;
    }

    // In production, assume same host
    return `${protocol}//${window.location.host}/ws/chat`;
};

const WS_URL = getWebSocketURL();

// Configure marked options
marked.setOptions({
    breaks: true,  // Convert line breaks to <br>
    gfm: true,     // GitHub Flavored Markdown
    headerIds: false,  // Don't generate header IDs
    mangle: false      // Don't mangle autolinks
});

const MessageTypes = {
    CHAT: 'chat',
    CLEAR_SESSION: 'clear_session',
    ERROR: 'error',
    START: 'start',
    END: 'end',
    TOOL_CALL: 'tool_call',
    TOOL_CALL_RESULT: 'tool_call_result',
    SESSION_INFO: 'session_info',
    THOUGHT: 'thought',
    ACTION: 'action',
    OBSERVATION: 'observation',
    CHUNK: 'chunk',
    FINAL_ANSWER: 'final_answer'
};

// Component to render markdown content
const MarkdownContent = ({ content }) => {
    const htmlContent = marked(content || '');

    return (
        <div
            className="markdown-content"
            dangerouslySetInnerHTML={{ __html: htmlContent }}
        />
    );
};

function App() {
    const [messages, setMessages] = useState([]);
    const [inputValue, setInputValue] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    // Removed sessionId state since we now use a single conversation
    const [isConnected, setIsConnected] = useState(false);
    const [currentReactStep, setCurrentReactStep] = useState(null); // 'thinking', 'acting', 'observing', null

    const messagesEndRef = useRef(null);
    const wsRef = useRef(null);
    const inputRef = useRef(null);

    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages]);

    // Auto-focus the input field when the component mounts and when connected
    useEffect(() => {
        if (inputRef.current && isConnected) {
            inputRef.current.focus();
        }
    }, [isConnected]);

    // Auto-focus on initial mount
    useEffect(() => {
        if (inputRef.current) {
            inputRef.current.focus();
        }
    }, []);

    // WebSocket connection management
    const connectWebSocket = useCallback(() => {
        try {
            wsRef.current = new WebSocket(WS_URL);

            wsRef.current.onopen = () => {
                console.log('WebSocket connected');
                setIsConnected(true);
                // Welcome message will be sent automatically by the server
            };

            wsRef.current.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    console.log('WS Message:', data.type, data.content ? `"${data.content.substring(0, 50)}..."` : '');

                    switch (data.type) {
                        case MessageTypes.SESSION_INFO:
                            setMessages([{
                                type: 'assistant',
                                content: data.message,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;

                        case MessageTypes.START:
                            setIsLoading(true);
                            setCurrentReactStep('thinking');
                            break;

                        case MessageTypes.CHAT:
                            setMessages(prev => [...prev, {
                                type: 'assistant',
                                content: data.content,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;

                        case MessageTypes.TOOL_CALL:
                            setMessages(prev => [...prev, {
                                type: 'tool-call',
                                content: `🔧 **Tool Call:**\n\n\`\`\`bash\n${data.content}\n\`\`\``,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;

                        case MessageTypes.TOOL_CALL_RESULT:
                            setMessages(prev => [...prev, {
                                type: 'tool-result',
                                content: `📄 **Tool Result:**\n\n\`\`\`\n${data.content}\n\`\`\``,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;

                        case MessageTypes.THOUGHT:
                            setCurrentReactStep('thinking');
                            setMessages(prev => [...prev, {
                                type: 'thought',
                                content: `🤔 **Thinking:** ${data.content}`,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;

                        case MessageTypes.ACTION:
                            setCurrentReactStep('acting');
                            setMessages(prev => [...prev, {
                                type: 'action',
                                content: `⚡ **Action:**\n\n\`\`\`bash\n${data.content}\n\`\`\``,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;

                        case MessageTypes.OBSERVATION:
                            setCurrentReactStep('observing');
                            setMessages(prev => [...prev, {
                                type: 'assistant-observation',
                                content: data.content,
                                timestamp: new Date().toLocaleTimeString(),
                                isObservation: true
                            }]);
                            break;

                        case MessageTypes.FINAL_ANSWER:
                            setCurrentReactStep(null);
                            setMessages(prev => [...prev, {
                                type: 'final-answer',
                                content: `✅ **Final Answer:**\n\n${data.content}`,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;

                        case MessageTypes.END:
                            setIsLoading(false);
                            setCurrentReactStep(null);
                            break;

                        case MessageTypes.ERROR:
                            setIsLoading(false);
                            setCurrentReactStep(null);
                            setMessages(prev => [...prev, {
                                type: 'system',
                                content: `Error: ${data.error}`,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;
                    }
                } catch (error) {
                    console.error('Error parsing WebSocket message:', error);
                }
            };

            wsRef.current.onclose = () => {
                console.log('WebSocket disconnected');
                setIsConnected(false);
                setIsLoading(false);
                setTimeout(connectWebSocket, 3000);
            };

            wsRef.current.onerror = (error) => {
                console.error('WebSocket error:', error);
                setIsConnected(false);
                setIsLoading(false);
            };

        } catch (error) {
            console.error('Error creating WebSocket connection:', error);
            setIsConnected(false);
        }
    }, []);

    const sendWebSocketMessage = (messageData) => {
        if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify(messageData));
            return true;
        }
        return false;
    };



    const sendMessage = () => {
        if (!inputValue.trim() || isLoading || !isConnected) return;

        const userMessage = {
            type: 'user',
            content: inputValue,
            timestamp: new Date().toLocaleTimeString()
        };

        setMessages(prev => [...prev, userMessage]);
        setIsLoading(true);

        const success = sendWebSocketMessage({
            type: MessageTypes.CHAT,
            message: inputValue
        });

        if (!success) {
            setIsLoading(false);
            setMessages(prev => [...prev, {
                type: 'system',
                content: 'Failed to send message. Please check your connection.',
                timestamp: new Date().toLocaleTimeString()
            }]);
        }

        setInputValue('');

        // Re-focus the input field after sending
        setTimeout(() => {
            if (inputRef.current) {
                inputRef.current.focus();
            }
        }, 0);
    };

    const clearSession = () => {
        if (!isConnected) return;

        const success = sendWebSocketMessage({
            type: MessageTypes.CLEAR_SESSION
        });

        if (!success) {
            console.error('Failed to clear session');
        }
    };

    useEffect(() => {
        connectWebSocket();

        return () => {
            if (wsRef.current) {
                wsRef.current.close();
            }
        };
    }, [connectWebSocket]);

    const handleKeyPress = (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    };

    return (
        <div className="app">
            <header className="app-header">
                <h1>🤖 ReAct Developer Assistant</h1>
                <div className="header-actions">
                    <div className={`connection-status ${isConnected ? 'connected' : 'disconnected'}`}>
                        {isConnected ? '🟢 Connected' : '🔴 Disconnected'}
                    </div>
                    <button
                        onClick={clearSession}
                        className="btn btn-secondary"
                        disabled={!isConnected}
                    >
                        Clear History
                    </button>
                </div>
            </header>

            <div className="chat-container">
                <div className="messages">
                    {messages.map((message, index) => (
                        <div key={index} className={`message ${message.type}`}>
                            <div className="message-content">
                                <div className="message-text">
                                    {message.isObservation && (
                                        <div className="observation-label">🔍 Observation</div>
                                    )}
                                    {(message.type === 'assistant' || message.type === 'assistant-observation' || message.type === 'tool-call' || message.type === 'tool-result' ||
                                        message.type === 'thought' || message.type === 'action' || message.type === 'observation' ||
                                        message.type === 'final-answer') ? (
                                        <MarkdownContent content={message.content} />
                                    ) : (
                                        message.content
                                    )}
                                </div>
                                <div className="message-time">{message.timestamp}</div>
                            </div>
                        </div>
                    ))}
                    {isLoading && (
                        <div className="message assistant">
                            <div className="message-content">
                                <div className="message-text">
                                    <div className="react-progress">
                                        <div className="react-step-indicator">
                                            {currentReactStep === 'thinking' && (
                                                <div className="react-step thinking">
                                                    🤔 Thinking...
                                                    <div className="typing-indicator">
                                                        <span></span>
                                                        <span></span>
                                                        <span></span>
                                                    </div>
                                                </div>
                                            )}
                                            {currentReactStep === 'acting' && (
                                                <div className="react-step acting">
                                                    ⚡ Acting...
                                                    <div className="action-indicator">
                                                        <span></span>
                                                    </div>
                                                </div>
                                            )}
                                            {currentReactStep === 'observing' && (
                                                <div className="react-step observing">
                                                    👀 Observing...
                                                    <div className="observation-indicator">
                                                        <span></span>
                                                    </div>
                                                </div>
                                            )}
                                            {!currentReactStep && (
                                                <div className="react-step">
                                                    Processing...
                                                    <div className="typing-indicator">
                                                        <span></span>
                                                        <span></span>
                                                        <span></span>
                                                    </div>
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    )}
                    <div ref={messagesEndRef} />
                </div>

                <div className="input-container">
                    <textarea
                        ref={inputRef}
                        value={inputValue}
                        onChange={(e) => setInputValue(e.target.value)}
                        onKeyPress={handleKeyPress}
                        placeholder={isConnected ? "Type your message here... (Press Enter to send)" : "Connecting..."}
                        disabled={isLoading || !isConnected}
                        rows="3"
                    />
                    <button
                        onClick={sendMessage}
                        disabled={isLoading || !inputValue.trim() || !isConnected}
                        className="btn btn-primary"
                    >
                        {isLoading ? 'Sending...' : 'Send'}
                    </button>
                </div>
            </div>
        </div>
    );
}

export default App;
