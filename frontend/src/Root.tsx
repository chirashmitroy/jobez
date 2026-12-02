import { BrowserRouter, Route, Routes } from 'react-router-dom'
import Landing from './App'
import AppRoutes, { BillingReturnRoute } from './app/Routes'

/**
 * Two worlds, one theme. `/` is the GSAP landing page, untouched. `/app/*` is
 * the product, talking to the real backend. They share only the design tokens
 * in index.css — no state, no providers, nothing that could make one re-render
 * because of the other.
 *
 * `/billing/return` is top-level on purpose: the payment provider sends the
 * user back to FRONTEND_ORIGIN + "/billing/return", which is not under /app.
 * Putting it anywhere else means a paid subscription lands on a blank page.
 */
export default function Root() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/billing/return" element={<BillingReturnRoute />} />
        <Route path="/app/*" element={<AppRoutes />} />
      </Routes>
    </BrowserRouter>
  )
}
