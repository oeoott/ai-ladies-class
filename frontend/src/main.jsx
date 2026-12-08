import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import './styles.css'

const render = () => createRoot(document.getElementById('root')).render(<App />)

// 개발 모드에서만: VITE_RESET_ON_LOAD=true 또는 ?reset=1이면 저장소를 비운 뒤 그린다 (src/devReset.js).
// 배포 빌드에서는 이 분기와 devReset.js가 빠진다.
if (import.meta.env.DEV) {
  import('./devReset.js')
    .then(({ devReset }) => devReset())
    .catch(() => {})
    .finally(render)
} else {
  render()
}
