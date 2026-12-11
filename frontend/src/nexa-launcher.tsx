'use client';

import { Component, lazy, Suspense, useRef, useState, type ReactNode } from 'react';
import { ArrowUpRight, X } from 'lucide-react';
import { NexaMascot } from './nexa-mascot';
import './nexa-launcher.css';

const QuickChat = lazy(() => import('./assistant').then(module => ({ default: module.NexaQuickChat })));

class NexaLoadBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <p role="alert">Quick chat couldn’t load. Open the full assistant below or reload the page to retry.</p> : this.props.children;
  }
}

export function NexaLauncher({ openFull }: { openFull: () => void }) {
  const [opened, setOpened] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const close = useRef<HTMLButtonElement>(null);

  function open() {
    dialog.current?.showModal();
    close.current?.focus();
    setOpened(true);
  }

  return (
    <>
      <button className="nexa-launcher" type="button" ref={trigger} onClick={open} aria-haspopup="dialog" aria-label="Open Nexa AI health chat">
        <NexaMascot />
        <span>Nexa AI</span>
      </button>
      <dialog className="nexa-dialog" ref={dialog} aria-labelledby="nexa-title" aria-describedby="nexa-caption" onClose={() => trigger.current?.focus()}>
        <header className="nexa-header">
          <NexaMascot size={46} />
          <div><h2 id="nexa-title">Nexa AI</h2><p id="nexa-caption">Health assistant, not a clinician</p></div>
          <button className="icon-btn nexa-close" type="button" ref={close} onClick={() => dialog.current?.close()} aria-label="Close Nexa chat"><X size={20} /></button>
        </header>
        <div className="nexa-body">
          {opened && <NexaLoadBoundary><Suspense fallback={<p className="nexa-intro" role="status">Opening Nexa chat…</p>}><QuickChat onNavigate={() => dialog.current?.close()} /></Suspense></NexaLoadBoundary>}
        </div>
        <footer className="nexa-footer">
          <button type="button" className="text-button" onClick={openFull}>Open full assistant <ArrowUpRight size={15} aria-hidden="true" /></button>
        </footer>
      </dialog>
    </>
  );
}
