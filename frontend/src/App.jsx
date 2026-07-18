import React, { useState, useEffect, useRef } from 'react'
import axios from 'axios'
import { FileVideo, Download, AlertTriangle, RefreshCw, Sparkles, CheckCircle2 } from 'lucide-react'
import UploadBox from './components/UploadBox.jsx'
import ProgressBar from './components/ProgressBar.jsx'

// Dynamically resolve backend API endpoint
const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8001'

export default function App() {
  const [file, setFile] = useState(null)
  const [error, setError] = useState(null)
  
  // Job Flow State
  const [jobId, setJobId] = useState(null)
  const [jobStatus, setJobStatus] = useState(null) // 'uploading' | 'queued' | 'processing' | 'ready' | 'failed'
  const [progress, setProgress] = useState(0)
  const [statusLabel, setStatusLabel] = useState('')
  const [downloadUrl, setDownloadUrl] = useState(null)

  const pollingRef = useRef(null)

  // Clear polling on unmount
  useEffect(() => {
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current)
    }
  }, [])

  // File size formatter utility
  const formatBytes = (bytes, decimals = 2) => {
    if (bytes === 0) return '0 Bytes'
    const k = 1024
    const dm = decimals < 0 ? 0 : decimals
    const sizes = ['Bytes', 'KB', 'MB', 'GB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i]
  }

  // Handle local file selection and client-side validation
  const handleFileSelected = (selectedFile) => {
    setError(null)
    
    // Validate MIME types
    const allowedTypes = ['video/mp4', 'video/quicktime', 'video/webm']
    if (!allowedTypes.includes(selectedFile.type)) {
      setError("Unsupported format. Please select an MP4, MOV, or WebM video.")
      return
    }

    // Validate size (500 MB max)
    const maxSizeBytes = 500 * 1024 * 1024
    if (selectedFile.size > maxSizeBytes) {
      setError("File exceeds 500 MB limit. Please upload a smaller video.")
      return
    }

    setFile(selectedFile)
    startUpload(selectedFile)
  }

  // Upload video file to server
  const startUpload = async (uploadFile) => {
    setJobStatus('uploading')
    setProgress(0)
    setStatusLabel('Uploading video to server...')

    const formData = new FormData()
    formData.append('file', uploadFile)

    try {
      const response = await axios.post(`${API_URL}/upload`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data'
        },
        onUploadProgress: (progressEvent) => {
          const percentCompleted = Math.round(
            (progressEvent.loaded * 100) / progressEvent.total
          )
          setProgress(percentCompleted)
        }
      })

      const { job_id, status } = response.data
      setJobId(job_id)
      setJobStatus(status)
      setProgress(0)
      setStatusLabel('Video queued for processing...')
      
      // Start polling for processing status
      startPolling(job_id)

    } catch (err) {
      setJobStatus('failed')
      const msg = err.response?.data?.detail || "Upload failed. Please check your network and try again."
      setError(msg)
    }
  }

  // Poll job status endpoint
  const startPolling = (id) => {
    if (pollingRef.current) clearInterval(pollingRef.current)

    pollingRef.current = setInterval(async () => {
      try {
        const response = await axios.get(`${API_URL}/status/${id}`)
        const { status, progress, download_url, error } = response.data

        setJobStatus(status)
        setProgress(progress)

        if (status === 'queued') {
          setStatusLabel('In queue (waiting for available processor slot)...')
        } else if (status === 'processing') {
          setStatusLabel('Removing Gemini watermark (AI inpainting)...')
        } else if (status === 'ready') {
          setStatusLabel('Watermark successfully removed!')
          setDownloadUrl(download_url.startsWith('http') ? download_url : `${API_URL}${download_url}`)
          clearInterval(pollingRef.current)
        } else if (status === 'failed') {
          setError(error || "Processing pipeline failed.")
          clearInterval(pollingRef.current)
        }

      } catch (err) {
        console.error("Polling error:", err)
        // Keep polling in case it's a temporary network hiccup
      }
    }, 2000) // Poll every 2 seconds
  }

  // Reset page state to process a new video
  const handleReset = () => {
    if (pollingRef.current) clearInterval(pollingRef.current)
    setFile(null)
    setError(null)
    setJobId(null)
    setJobStatus(null)
    setProgress(0)
    setStatusLabel('')
    setDownloadUrl(null)
  }

  // Determine indicator colors based on job status
  const getBadgeClass = () => {
    switch(jobStatus) {
      case 'uploading': return 'queued';
      case 'queued': return 'queued';
      case 'processing': return 'processing';
      case 'ready': return 'ready';
      case 'failed': return 'failed';
      default: return '';
    }
  }

  return (
    <div className="app-container">
      {/* Header */}
      <div className="header">
        <h1>Gemini Watermark Remover</h1>
        <p>AI-powered video object removal in 100% original quality</p>
      </div>

      {/* Main Action Card */}
      {!file ? (
        <UploadBox onFileSelected={handleFileSelected} disabled={false} />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          {/* Selected File Details */}
          <div className="file-info">
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px', minWidth: 0 }}>
              <FileVideo style={{ color: 'var(--color-primary)', flexShrink: 0 }} size={28} />
              <div className="file-meta">
                <span className="file-name">{file.name}</span>
                <span className="file-size">{formatBytes(file.size)}</span>
              </div>
            </div>
            {jobStatus === 'ready' && (
              <CheckCircle2 style={{ color: 'var(--success)', flexShrink: 0 }} size={24} />
            )}
          </div>

          {/* Job Processing State Card */}
          {jobStatus && (
            <div className="status-card">
              <div className="status-header">
                <span className="status-text">{statusLabel}</span>
                <span className={`status-badge ${getBadgeClass()}`}>{jobStatus}</span>
              </div>

              {jobStatus !== 'ready' && jobStatus !== 'failed' && (
                <ProgressBar 
                  progress={progress} 
                  label={jobStatus === 'uploading' ? 'Uploading to server...' : 'AI Processing...'} 
                />
              )}

              {/* Ready State Action */}
              {jobStatus === 'ready' && downloadUrl && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginTop: '4px' }}>
                  <a 
                    href={downloadUrl} 
                    className="btn btn-primary" 
                    style={{ textDecoration: 'none' }}
                    download
                  >
                    <Download size={20} />
                    Download Clean Video
                  </a>
                  <button onClick={handleReset} className="btn btn-danger">
                    <RefreshCw size={16} />
                    Process Another Video
                  </button>
                </div>
              )}

              {/* Failed State Action */}
              {jobStatus === 'failed' && (
                <button onClick={handleReset} className="btn btn-danger" style={{ width: '100%' }}>
                  <RefreshCw size={16} />
                  Try Again
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {/* Error Banner */}
      {error && (
        <div className="error-bar">
          <AlertTriangle size={18} style={{ flexShrink: 0 }} />
          <span>{error}</span>
        </div>
      )}
    </div>
  )
}
