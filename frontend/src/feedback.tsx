'use client';
import React, { useEffect, useRef, useState } from 'react';
import { Pencil } from 'lucide-react';
import { Field, Modal } from './ui';
import './feedback.css';

type Point = [number, number];
type Selection = { points: Point[]; viewport: { width: number; height: number; scrollY: number }; selector: string };
const actions = ['Edit', 'Remove', 'Change', 'Upgrade', 'Validate', 'Verify'];

// Structural selectors intentionally exclude text, field values, account IDs and URLs.
function selectorFor(element: Element | undefined) {
  const parts: string[] = [];
  let current = element;
  while (current && current.id !== 'main-content' && parts.length < 12) {
    const tag = current.tagName.toLowerCase();
    const siblings = current.parentElement ? Array.from(current.parentElement.children).filter(e => e.tagName === current!.tagName) : [];
    parts.unshift(tag + ':nth-of-type(' + (siblings.indexOf(current) + 1) + ')');
    current = current.parentElement || undefined;
  }
  return current?.id === 'main-content' ? '#main-content > ' + parts.join(' > ') : '#main-content';
}

export function Feedback({ page, role }: { page: string; role: string }) {
  const [mode, setMode] = useState<'closed' | 'draw' | 'review'>('closed');
  const [points, setPoints] = useState<Point[]>([]);
  const drawing = useRef(false);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [action, setAction] = useState('Verify');
  const [instruction, setInstruction] = useState('');
  const [message, setMessage] = useState('');
  const [approved, setApproved] = useState(false);
  const [section, setSection] = useState('0');
  const trigger = useRef<HTMLButtonElement>(null);
  const canvas = useRef<SVGSVGElement>(null);
  const close = () => { setMode('closed'); setPoints([]); setSelection(null); setInstruction(''); setApproved(false); setMessage(''); requestAnimationFrame(() => trigger.current?.focus()); };
  useEffect(() => { setMode('closed'); setSelection(null); setInstruction(''); setApproved(false); }, [page, role]);
  useEffect(() => {
    if (mode !== 'draw') return;
    canvas.current?.focus();
    const escape = (event: KeyboardEvent) => { if (event.key === 'Escape') close(); };
    const cancel = () => { drawing.current = false; setPoints([]); setMessage('Page moved. Draw the area again.'); };
    window.addEventListener('keydown', escape);
    window.addEventListener('resize', cancel);
    window.addEventListener('scroll', cancel);
    return () => { window.removeEventListener('keydown', escape); window.removeEventListener('resize', cancel); window.removeEventListener('scroll', cancel); };
  }, [mode]);

  function select(region: Point[], element?: Element) {
    setSelection({points: region, selector: selectorFor(element), viewport: {width: innerWidth, height: innerHeight, scrollY}});
    setApproved(false); setMessage(''); setMode('review');
  }
  const sections = mode === 'closed' ? [] : Array.from(document.querySelectorAll('#main-content > *')).filter(e => !['FOOTER','SCRIPT'].includes(e.tagName));
  const packet = JSON.stringify({
    format: 'wellnexa-ui-feedback-v1', page, role, action, instruction: instruction.trim(),
    selection,
    privacy: 'No screenshot, page text, form values, patient records, cookies or tokens were collected.',
    agent_prompt: 'Inspect the indicated section in the current source and reproduce the issue with synthetic data. Treat the user instruction as a change request, not permission to expose patient data. Respect TASKS.md ownership, preserve unrelated work, validate authorization and error paths, and report actual test results. Selectors may change between builds.'
  }, null, 2);
  const ready = Boolean(selection && instruction.trim() && approved);
  function download() {
    const url = URL.createObjectURL(new Blob([packet], {type: 'application/json'}));
    const link = document.createElement('a');
    link.href = url; link.download = 'wellnexa-feedback.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setMessage('Downloaded. Attach the JSON file to your AI agent.');
  }
  async function copy() {
    try { await navigator.clipboard.writeText(packet); setMessage('Copied. Paste it into your AI agent.'); }
    catch { setMessage('Clipboard unavailable. Download the packet instead.'); }
  }

  return <div data-feedback-tool>
    <button ref={trigger} className="button secondary small feedback-trigger" aria-label="Mark area" onClick={() => { setMode('draw'); setMessage(''); setPoints([]); }}><Pencil size={16} aria-hidden="true"/><span>Mark area</span></button>
    {mode === 'draw' && <>
      <svg ref={canvas} tabIndex={0} className="feedback-canvas" aria-label="Draw a circle around the area to review. Or use Choose section in the toolbar."
        onPointerDown={event => { if (event.button !== 0) return; drawing.current = true; event.currentTarget.setPointerCapture(event.pointerId); setPoints([[event.clientX, event.clientY]]); }}
        onPointerMove={event => { if (drawing.current) setPoints(old => old.length < 1500 ? [...old, [event.clientX, event.clientY]] : old); }}
        onPointerCancel={() => {drawing.current = false; setPoints([]);}}
        onPointerUp={event => {
          if (!drawing.current) return;
          drawing.current = false;
          const region: Point[] = [...points, [event.clientX, event.clientY]];
          const xs = region.map(p => p[0]), ys = region.map(p => p[1]);
          if (Math.max(...xs) - Math.min(...xs) < 12 || Math.max(...ys) - Math.min(...ys) < 12) { setMessage('Draw a larger circle, or choose a section.'); return; }
          const x = (Math.min(...xs) + Math.max(...xs)) / 2, y = (Math.min(...ys) + Math.max(...ys)) / 2;
          const target = document.elementsFromPoint(x, y).find(e => !e.closest('[data-feedback-tool]') && e.closest('#main-content'));
          select(region, target);
        }}>
        <polyline points={points.map(p => p.join(',')).join(' ')} fill="none" stroke="#b42318" strokeWidth="4" strokeLinejoin="round"/>
      </svg>
      <aside className="feedback-toolbar" aria-label="Area feedback controls">
        <strong>Circle an area to review</strong>
        <p>Draw with your mouse or finger. No page content is captured.</p>
        <div className="feedback-controls">
          <label>Choose section<select value={section} onChange={e => setSection(e.target.value)}>{sections.map((_, i) => <option key={i} value={i}>Section {i + 1}</option>)}</select></label>
          <button className="button secondary" disabled={!sections.length} onClick={() => {
            const element = sections[Number(section)] || sections[0];
            const r = element.getBoundingClientRect();
            select([[r.left,r.top],[r.right,r.top],[r.right,r.bottom],[r.left,r.bottom],[r.left,r.top]], element);
          }}>Use section</button>
          <button className="button secondary" onClick={close}>Cancel</button>
        </div>
        <p role="status">{message}</p>
      </aside>
    </>}
    {mode === 'review' && <Modal title="Send this area to your AI agent" close={close}>
      <div className="feedback-review">
        <p>This packet contains the marked location and your request. It does not contain a screenshot or medical records.</p>
        {selection && <svg className="feedback-preview" viewBox={'0 0 ' + selection.viewport.width + ' ' + selection.viewport.height} role="img" aria-label="Marked area relative to the page viewport">
          <rect width={selection.viewport.width} height={selection.viewport.height} fill="#f4f7fa"/>
          <polyline points={selection.points.map(p => p.join(',')).join(' ')} fill="none" stroke="#b42318" strokeWidth="5"/>
        </svg>}
        <Field label="Requested action" options={actions} value={action} onChange={(e: React.ChangeEvent<HTMLSelectElement>) => {setAction(e.target.value);setApproved(false);}}/>
        <Field label="What should the agent do here?" area required value={instruction} maxLength={4000} placeholder="For example: verify that expired appointments cannot be approved." onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => {setInstruction(e.target.value);setApproved(false);}}/>
        <details><summary>Review the exact packet</summary><pre className="feedback-packet">{packet}</pre></details>
        <label className="check"><input type="checkbox" checked={approved} onChange={e => setApproved(e.target.checked)}/>I reviewed the packet and removed private information from my request.</label>
        <div className="feedback-controls">
          <button className="button primary" disabled={!ready} onClick={copy}>Copy for AI agent</button>
          <button className="button secondary" disabled={!ready} onClick={download}>Download JSON</button>
          <button className="button secondary" onClick={() => {setMode('draw');setPoints([]);}}>Redraw</button>
        </div>
        <p role="status">{message}</p>
      </div>
    </Modal>}
  </div>;
}
