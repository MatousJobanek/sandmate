import React, { useState, useRef, useEffect, useCallback } from 'react';
import { flushSync } from 'react-dom';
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
    NEW_SESSION: 'new_session',
    CLEAR_SESSION: 'clear_session',
    ERROR: 'error',
    CHUNK: 'chunk',
    START: 'start',
    END: 'end',
    SESSION_INFO: 'session_info'
};

// Component to render markdown content
const MarkdownContent = ({ content, isStreaming }) => {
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
    const [sessionId, setSessionId] = useState(null);
    const [isConnected, setIsConnected] = useState(false);
    const [currentResponse, setCurrentResponse] = useState('');
    const currentResponseRef = useRef('');
    const messagesEndRef = useRef(null);
    const wsRef = useRef(null);
    const inputRef = useRef(null);

    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages, currentResponse]);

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
                createNewSession();
            };

            wsRef.current.onmessage = (event) => {
                try {
                    const data = JSON.parse(event.data);
                    console.log('WS Message:', data.type, data.content ? `"${data.content.substring(0, 50)}..."` : '');

                    switch (data.type) {
                        case MessageTypes.SESSION_INFO:
                            setSessionId(data.session_id);
                            setMessages([{
                                type: 'assistant',
                                content: data.message,
                                timestamp: new Date().toLocaleTimeString()
                            }]);
                            break;

                        case MessageTypes.START:
                            setSessionId(data.session_id);
                            currentResponseRef.current = '';
                            setCurrentResponse('');
                            setMessages(prev => [...prev, {
                                type: 'assistant',
                                content: '',
                                timestamp: new Date().toLocaleTimeString(),
                                isStreaming: true
                            }]);
                            break;

                        case MessageTypes.CHUNK:
                            // Debug logging
                            console.log('Received chunk:', data.content, 'Length:', data.content.length);

                            // Use ref to avoid stale closure issues
                            currentResponseRef.current += data.content;

                            // Force synchronous update to ensure streaming effect is visible
                            flushSync(() => {
                                setCurrentResponse(currentResponseRef.current);
                                setMessages(prev => {
                                    const newMessages = [...prev];
                                    const lastIndex = newMessages.length - 1;
                                    if (lastIndex >= 0 && newMessages[lastIndex].isStreaming) {
                                        newMessages[lastIndex] = {
                                            ...newMessages[lastIndex],
                                            content: currentResponseRef.current
                                        };
                                    }
                                    return newMessages;
                                });
                            });
                            break;

                        case MessageTypes.END:
                            setIsLoading(false);
                            currentResponseRef.current = '';
                            setCurrentResponse('');
                            setMessages(prev => {
                                const newMessages = [...prev];
                                const lastIndex = newMessages.length - 1;
                                if (lastIndex >= 0 && newMessages[lastIndex].isStreaming) {
                                    newMessages[lastIndex] = {
                                        ...newMessages[lastIndex],
                                        isStreaming: false
                                    };
                                }
                                return newMessages;
                            });
                            break;

                        case MessageTypes.ERROR:
                            setIsLoading(false);
                            currentResponseRef.current = '';
                            setCurrentResponse('');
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

    const createNewSession = () => {
        const success = sendWebSocketMessage({
            type: MessageTypes.NEW_SESSION
        });

        if (!success) {
            setMessages([{
                type: 'system',
                content: 'Failed to connect to the assistant. Please try again.',
                timestamp: new Date().toLocaleTimeString()
            }]);
        }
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
            message: inputValue,
            session_id: sessionId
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
        if (!sessionId || !isConnected) return;

        const success = sendWebSocketMessage({
            type: MessageTypes.CLEAR_SESSION,
            session_id: sessionId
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
                <h1>🤖 Developer Sandbox Assistant</h1>
                <div className="header-actions">
                    <div className={`connection-status ${isConnected ? 'connected' : 'disconnected'}`}>
                        {isConnected ? '🟢 Connected' : '🔴 Disconnected'}
                    </div>
                    <button
                        onClick={clearSession}
                        className="btn btn-secondary"
                        disabled={!isConnected || !sessionId}
                    >
                        Clear History
                    </button>
                    <button
                        onClick={createNewSession}
                        className="btn btn-secondary"
                        disabled={!isConnected}
                    >
                        New Session
                    </button>
                </div>
            </header>

            <div className="chat-container">
                <div className="messages">
                    {messages.map((message, index) => (
                        <div key={index} className={`message ${message.type}`}>
                            <div className="message-content">
                                <div className="message-text">
                                    {message.type === 'assistant' ? (
                                        <>
                                            <MarkdownContent content={message.content} isStreaming={message.isStreaming} />
                                            {message.isStreaming && (
                                                <span className="streaming-cursor">▊</span>
                                            )}
                                        </>
                                    ) : (
                                        message.content
                                    )}
                                </div>
                                <div className="message-time">{message.timestamp}</div>
                            </div>
                        </div>
                    ))}
                    {isLoading && messages.length > 0 && !messages[messages.length - 1]?.isStreaming && (
                        <div className="message assistant">
                            <div className="message-content">
                                <div className="message-text">
                                    <div className="typing-indicator">
                                        <span></span>
                                        <span></span>
                                        <span></span>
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
