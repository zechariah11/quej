import { Disc3, History, Plus, Settings } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink } from "react-router";

export function Brand() {
  return (
    <div className="brand">
      <span className="brand-dot" aria-hidden="true" />
      quej
    </div>
  );
}

export function Layout({ children, onCapture }: { children: ReactNode; onCapture: () => void }) {
  return (
    <div className="app">
      <nav className="sidebar" aria-label="Main">
        <Brand />
        <NavLink to="/" end className="side-link">
          <Disc3 size={20} aria-hidden="true" /> Crate
        </NavLink>
        <NavLink to="/history" className="side-link">
          <History size={20} aria-hidden="true" /> Been & gone
        </NavLink>
        <NavLink to="/settings" className="side-link">
          <Settings size={20} aria-hidden="true" /> Settings
        </NavLink>
        <button type="button" className="btn btn-primary" onClick={onCapture}>
          <Plus size={18} aria-hidden="true" /> Save something
        </button>
      </nav>
      {children}
      <nav className="tabbar" aria-label="Main">
        <NavLink to="/" end className="tab">
          <Disc3 size={24} aria-hidden="true" />
          Crate
        </NavLink>
        <button type="button" className="capture-fab" onClick={onCapture} aria-label="Save something">
          <Plus size={28} strokeWidth={2.4} aria-hidden="true" />
        </button>
        <NavLink to="/settings" className="tab">
          <Settings size={24} aria-hidden="true" />
          Settings
        </NavLink>
      </nav>
    </div>
  );
}
