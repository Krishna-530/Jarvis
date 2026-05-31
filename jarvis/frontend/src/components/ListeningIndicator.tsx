import React, { useEffect, useState } from 'react';
import io from 'socket.io-client';

// Adjust URL if backend runs on different host/port
const socket = io('http://localhost:8000');

const ListeningIndicator: React.FC = () => {
  const [listening, setListening] = useState(false);

  useEffect(() => {
    const handleListening = () => setListening(true);
    const handleIdle = () => setListening(false);
    const handleThinking = () => setListening(false);
    const handleError = () => setListening(false);

    socket.on('jarvis:listening', handleListening);
    socket.on('jarvis:idle', handleIdle);
    socket.on('jarvis:thinking', handleThinking);
    socket.on('jarvis:error', handleError);

    // Cleanup on unmount
    return () => {
      socket.off('jarvis:listening', handleListening);
      socket.off('jarvis:idle', handleIdle);
      socket.off('jarvis:thinking', handleThinking);
      socket.off('jarvis:error', handleError);
    };
  }, []);

  return (
    <div className="fixed bottom-4 right-4">
      {listening && (
        <div className="w-12 h-12 rounded-full bg-primary-500 animate-pulse shadow-lg"></div>
      )}
    </div>
  );
};

export default ListeningIndicator;
