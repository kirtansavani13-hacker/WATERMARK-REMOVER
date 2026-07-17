import React from 'react'

export default function ProgressBar({ progress, label }) {
  // Clamp progress percentage between 0 and 100
  const clampedProgress = Math.min(Math.max(progress, 0), 100)

  return (
    <div className="progress-container">
      <div className="progress-info">
        <span>{label || 'Processing...'}</span>
        <span>{clampedProgress}%</span>
      </div>
      <div className="progress-track">
        <div 
          className="progress-fill" 
          style={{ width: `${clampedProgress}%` }}
        />
      </div>
    </div>
  )
}
