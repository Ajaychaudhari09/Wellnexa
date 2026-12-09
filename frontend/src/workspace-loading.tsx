import { Brand } from './ui';
import './workspace-loading.css';

export function BootLoading() {
  return <main className="boot workspace-boot">
    <Brand/>
    <p role="status">Opening your workspace…</p>
    <div className="workspace-boot-track" aria-hidden="true"><span/></div>
  </main>;
}
