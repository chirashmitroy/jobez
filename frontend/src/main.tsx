import { createRoot } from 'react-dom/client'
import './index.css'
import Root from './Root.tsx'

// Note: intentionally not using <StrictMode>. StrictMode double-invokes
// effects in development, and GSAP/ScrollTrigger manipulate the real DOM
// directly (pin spacers, inline transforms) outside React's own tracking —
// the mount→cleanup→mount cycle it triggers is a well-known source of
// ghosted/duplicated scroll animations in GSAP + React apps. The production
// build (`npm run build`) was never affected by this either way.
createRoot(document.getElementById('root')!).render(<Root />)
