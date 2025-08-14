# Sagent Frontend

A simple React frontend for the Sagent Developer Sandbox Assistant.

## Features

- Clean and modern chat interface
- Real-time communication with the Sagent backend
- Session management (new session, clear history)
- Responsive design that works on desktop and mobile
- Loading indicators and error handling

## Prerequisites

- Node.js (version 16 or higher)
- npm or yarn
- The Sagent backend running on port 8000

## Installation

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```

2. Install dependencies:
   ```bash
   npm install
   ```

## Development

1. Make sure the Sagent backend is running on port 8000:
   ```bash
   # In the main sandmate directory
   python main.py
   ```

2. Start the development server:
   ```bash
   npm run dev
   ```

3. Open your browser and navigate to `http://localhost:3000`

## Building for Production

1. Build the application:
   ```bash
   npm run build
   ```

2. Preview the production build:
   ```bash
   npm run preview
   ```

## Project Structure

```
frontend/
├── src/
│   ├── App.jsx          # Main React component
│   ├── App.css          # Styling for the app
│   ├── main.jsx         # React entry point
│   └── index.css        # Global styles
├── index.html           # HTML template
├── package.json         # Dependencies and scripts
├── vite.config.js       # Vite configuration
└── README.md           # This file
```

## API Integration

The frontend communicates with the backend through these endpoints:

- `POST /session/new` - Create a new chat session
- `POST /chat` - Send a message to the assistant
- `DELETE /session/{session_id}` - Clear session history

The Vite configuration includes a proxy that routes `/api/*` requests to `http://localhost:8000`.

## Technologies Used

- **React 18** - UI framework
- **Vite** - Build tool and development server
- **CSS3** - Styling with modern features like gradients and animations
- **JavaScript ES6+** - Modern JavaScript features
