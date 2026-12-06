import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import { loadGuardian } from './guardian.js'
import './styles.css'

const root = createRoot(document.getElementById('root'))
if (import.meta.env.DEV && new URLSearchParams(window.location.search).get('preview') === 'assessment') {
  import('./AssessmentPreview.jsx').then(({ AssessmentPreview }) => {
    const guardian = loadGuardian()
    root.render(<AssessmentPreview childName={guardian.token ? guardian.profileName : ''} />)
  })
} else {
  root.render(<App />)
}
