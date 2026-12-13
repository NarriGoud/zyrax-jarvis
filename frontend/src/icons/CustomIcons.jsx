import React from 'react';

export function AnthropicIcon({ className = 'w-4 h-4' }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <path
        d="M14.6 4H17.2L22 20H19.3L18.3 16.5H13.5L12.5 20H9.8L14.6 4ZM14.2 14.2H17.6L15.9 8.1L14.2 14.2ZM7.4 4H10L14.8 20H12.1L7.4 4ZM2 20L6.8 4H9.4L4.6 20H2Z"
        fill="currentColor"
      />
    </svg>
  );
}

export function OpenAIIcon({ className = 'w-4 h-4' }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" className={className} aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 3v18M3.8 7.5l16.4 9M20.2 7.5l-16.4 9" strokeOpacity="0.65" />
    </svg>
  );
}

export function WaveformIcon({ className = 'w-4 h-4' }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className={className} aria-hidden="true">
      <path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4" />
    </svg>
  );
}
