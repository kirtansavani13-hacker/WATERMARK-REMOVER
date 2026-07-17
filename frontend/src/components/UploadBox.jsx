import React, { useState, useRef } from 'react'
import { UploadCloud, FileVideo } from 'lucide-react'

export default function UploadBox({ onFileSelected, disabled }) {
  const [dragActive, setDragActive] = useState(false)
  const inputRef = useRef(null)

  const handleDrag = (e) => {
    e.preventDefault()
    e.stopPropagation()
    if (disabled) return

    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true)
    } else if (e.type === "dragleave") {
      setDragActive(false)
    }
  }

  const handleDrop = (e) => {
    e.preventDefault()
    e.stopPropagation()
    setDragActive(false)
    if (disabled) return

    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      onFileSelected(e.dataTransfer.files[0])
    }
  }

  const handleChange = (e) => {
    e.preventDefault()
    if (disabled) return

    if (e.target.files && e.target.files[0]) {
      onFileSelected(e.target.files[0])
    }
  }

  const onButtonClick = () => {
    if (disabled) return
    inputRef.current.click()
  }

  return (
    <div 
      className={`dropzone ${dragActive ? "drag-active" : ""}`}
      onDragEnter={handleDrag}
      onDragOver={handleDrag}
      onDragLeave={handleDrag}
      onDrop={handleDrop}
      onClick={onButtonClick}
      style={{ pointerEvents: disabled ? 'none' : 'auto', opacity: disabled ? 0.6 : 1 }}
    >
      <input 
        ref={inputRef}
        type="file" 
        style={{ display: "none" }} 
        accept="video/mp4,video/quicktime,video/webm"
        onChange={handleChange}
        disabled={disabled}
      />
      
      <div className="upload-icon-container">
        <UploadCloud className="upload-icon" />
      </div>

      <div className="dropzone-text">
        <span className="dropzone-title">Drag & drop your video here</span>
        <span className="dropzone-subtitle">or click to browse files</span>
      </div>

      <div style={{ marginTop: '4px' }}>
        <button 
          type="button" 
          className="btn btn-primary"
          style={{ padding: '8px 20px', fontSize: '0.9rem' }}
          disabled={disabled}
        >
          Select File
        </button>
      </div>

      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: '8px' }}>
        Supports MP4, MOV, WebM (Max 500 MB)
      </div>
    </div>
  )
}
