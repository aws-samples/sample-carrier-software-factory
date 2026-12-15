// Preview harness entry: renders the app page with fixture data and a Kiro Crew
// host theme. ?theme=kiro-light|kiro-dark picks the host theme, ?fc-theme=kiro|factory
// the page theme (stored the way the Settings switch stores it).
import { createRoot } from 'react-dom/client'
import App from 'fc-app'

const q = new URLSearchParams(location.search)
const theme = q.get('theme') || 'kiro-light'
const mode = theme.endsWith('dark') ? 'dark' : 'light'
document.documentElement.dataset.theme = theme
document.documentElement.dataset.mode = mode
document.documentElement.style.colorScheme = mode
if (q.get('fc-theme')) localStorage.setItem('factory-costs:theme', q.get('fc-theme')!)

createRoot(document.getElementById('root')!).render(<App />)
