import { Brand } from './ui';
import { HealthLoading } from './health-loading';
import './workspace-loading.css';

export function BootLoading() {
  return <main className="boot workspace-boot">
    <Brand/>
    <HealthLoading size="panel" message="Opening your workspace…"/>
  </main>;
}
