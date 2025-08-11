import React, { useState, useRef, useEffect } from 'react';
import './App.css';

const API_BASE_URL = '/api';

function App() {
    const [messages, setMessages] = useState([]);
    const [inputValue, setInputValue] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const [sessionId, setSessionId] = useState(null);
    const messagesEndRef = useRef(null);

    const scrollToBottom = () => {
        messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages]);

    useEffect(() => {
        // Create a new session when the component mounts
        createNewSession();
    }, []);

    const createNewSession = async () => {
        try {
            const response = await fetch(`${API_BASE_URL}/session/new`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
            });

            if (response.ok) {
                const data = await response.json();
                setSessionId(data.session_id);
                setMessages([{
                    type: 'assistant',
                    content: data.message,
                    timestamp: new Date().toLocaleTimeString()
                }]);
            }
        } catch (error) {
            console.error('Error creating new session:', error);
            setMessages([{
                type: 'system',
                content: 'Failed to connect to the assistant. Please try again.',
                timestamp: new Date().toLocaleTimeString()
            }]);
        }
    };

    const sendMessage = async () => {
        if (!inputValue.trim() || isLoading) return;

        const userMessage = {
            type: 'user',
            content: inputValue,
            timestamp: new Date().toLocaleTimeString()
        };

        setMessages(prev => [...prev, userMessage]);
        setIsLoading(true);
        setInputValue('');

        try {
            const response = await fetch(`${API_BASE_URL}/chat`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    message: inputValue,
                    session_id: sessionId
                }),
            });

            if (response.ok) {
                const data = await response.json();
                const assistantMessage = {
                    type: 'assistant',
                    content: data.message,
                    timestamp: new Date().toLocaleTimeString()
                };
                setMessages(prev => [...prev, assistantMessage]);

                // Update session ID if it changed
                if (data.session_id !== sessionId) {
                    setSessionId(data.session_id);
                }
            } else {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
        } catch (error) {
            console.error('Error sending message:', error);
            const errorMessage = {
                type: 'system',
                content: 'Failed to send message. Please try again.',
                timestamp: new Date().toLocaleTimeString()
            };
            setMessages(prev => [...prev, errorMessage]);
        } finally {
            setIsLoading(false);
        }
    };

    const clearSession = async () => {
        if (!sessionId) return;

        try {
            const response = await fetch(`${API_BASE_URL}/session/${sessionId}`, {
                method: 'DELETE',
            });

            if (response.ok) {
                const data = await response.json();
                setMessages([{
                    type: 'system',
                    content: data.message,
                    timestamp: new Date().toLocaleTimeString()
                }]);
            }
        } catch (error) {
            console.error('Error clearing session:', error);
        }
    };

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
                    <button onClick={clearSession} className="btn btn-secondary">
                        Clear History
                    </button>
                    <button onClick={createNewSession} className="btn btn-secondary">
                        New Session
                    </button>
                </div>
            </header>

            <div className="chat-container">
                <div className="messages">
                    {messages.map((message, index) => (
                        <div key={index} className={`message ${message.type}`}>
                            <div className="message-content">
                                <div className="message-text">{message.content}</div>
                                <div className="message-time">{message.timestamp}</div>
                            </div>
                        </div>
                    ))}
                    {isLoading && (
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
                        value={inputValue}
                        onChange={(e) => setInputValue(e.target.value)}
                        onKeyPress={handleKeyPress}
                        placeholder="Type your message here... (Press Enter to send)"
                        disabled={isLoading}
                        rows="3"
                    />
                    <button
                        onClick={sendMessage}
                        disabled={isLoading || !inputValue.trim()}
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
