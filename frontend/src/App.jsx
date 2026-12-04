import { NavLink, Route, Routes } from 'react-router-dom'
import { ClipboardPlus, Map as MapIcon, ScanLine, ShieldCheck } from 'lucide-react'
import ScanPage from './pages/ScanPage.jsx'
import ReportPage from './pages/ReportPage.jsx'
import MapPage from './pages/MapPage.jsx'

const navigation = [
  { to: '/', label: 'Scan', icon: ScanLine, end: true },
  { to: '/report', label: 'Report', icon: ClipboardPlus },
  { to: '/map', label: 'Map', icon: MapIcon },
]

export default function App() {
  return (
    <div className="app-shell">
      <header className="site-header">
        <NavLink className="brand" to="/" aria-label="Khati home">
          <span className="brand-mark"><ShieldCheck size={23} strokeWidth={2.2} /></span>
          <span>khati<span className="brand-period">.</span></span>
        </NavLink>
        <nav className="desktop-nav" aria-label="Main navigation">
          {navigation.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
              <Icon size={17} aria-hidden="true" />{label}
            </NavLink>
          ))}
        </nav>
        <span className="header-note"><span className="status-dot" /> A little more informed</span>
      </header>

      <main className="main-content">
        <Routes>
          <Route path="/" element={<ScanPage />} />
          <Route path="/report" element={<ReportPage />} />
          <Route path="/map" element={<MapPage />} />
          <Route path="*" element={<ScanPage />} />
        </Routes>
      </main>

      <footer className="site-footer">
        <span>Built for Aethermind by BRAC University</span>
        <a href="https://github.com/NaosinLineya/Khati" target="_blank" rel="noreferrer">GitHub repository <span aria-hidden="true">↗</span></a>
      </footer>

      <nav className="mobile-tabs" aria-label="Main navigation">
        {navigation.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => `mobile-tab${isActive ? ' active' : ''}`}>
            <Icon size={21} aria-hidden="true" /><span>{label}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  )
}