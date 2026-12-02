import { useEffect } from 'react'
import { ScrollTrigger } from '@/lib/gsap'
import { initSmoothScroll } from '@/lib/smoothScroll'
import Cursor from '@/components/Cursor'
import Nav from '@/components/Nav'
import Hero from '@/components/Hero'
import Skills from '@/components/Skills'
import BusinessNeeds from '@/components/BusinessNeeds'
import Problem from '@/components/Problem'
import CityNetwork from '@/components/CityNetwork'
import Discovery from '@/components/Discovery'
import Match from '@/components/Match'
import Workflow from '@/components/Workflow'
import Reputation from '@/components/Reputation'
import ForStudents from '@/components/ForStudents'
import ForBusinesses from '@/components/ForBusinesses'
import ProjectShowcase from '@/components/ProjectShowcase'
import ProductReveal from '@/components/ProductReveal'
import HowItWorks from '@/components/HowItWorks'
import FinalCTA from '@/components/FinalCTA'
import Footer from '@/components/Footer'

export default function App() {
  // Continuous scroll position for the whole document. Everything downstream is
  // scrubbed off it, so this is what makes the site feel like one sequence
  // rather than a series of animations that each start and stop.
  useEffect(() => {
    const stop = initSmoothScroll()
    // One settling pass once every section has mounted: sort() reorders the
    // triggers by the document-position priorities, then refresh() measures
    // them top-down so stacked pins can't measure against each other's
    // stale spacers.
    const id = requestAnimationFrame(() => {
      ScrollTrigger.sort()
      ScrollTrigger.refresh()
    })
    return () => {
      cancelAnimationFrame(id)
      stop()
    }
  }, [])

  return (
    <div className="min-h-screen bg-paper text-ink">
      <Cursor />
      <Nav />
      <main>
        <Hero />
        <Skills />
        <BusinessNeeds />
        <Problem />
        <CityNetwork />
        <Discovery />
        <Match />
        <Workflow />
        <Reputation />
        <ForStudents />
        <ForBusinesses />
        <ProjectShowcase />
        <ProductReveal />
        <HowItWorks />
        <FinalCTA />
      </main>
      <Footer />
    </div>
  )
}
