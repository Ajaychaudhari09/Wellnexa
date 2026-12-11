import './health-loading.css';

export function PulseMascot({animated = false, size}: {animated?: boolean; size?: number}) {
  return <svg className={animated ? 'pulse-mascot pulse-mascot--animated' : 'pulse-mascot'}
    width={size} height={size} viewBox="0 0 96 96" aria-hidden="true" focusable="false">
    <ellipse className="pulse-shadow" cx="48" cy="87" rx="25" ry="4"/>
    <path className="pulse-glint pulse-glint--left" d="M14 18v8m-4-4h8"/>
    <path className="pulse-glint pulse-glint--right" d="M78 13v10m-5-5h10"/>
    <g className="health-loading-body">
      <path className="pulse-foot" d="M30 75h14v9H27c-4 0-4-6 3-9Zm22 0h14c7 3 7 9 3 9H52Z"/>
      <path className="pulse-coat" d="M27 61c0-8 9-13 21-13s21 5 21 13l-3 16c-5 5-31 5-36 0Z"/>
      <path className="pulse-lapel" d="m39 57 9 9 9-9m-9 9v12"/>
      <g className="pulse-arm">
        <path className="pulse-coat" d="M64 61c5-2 10-4 14-10a5 5 0 0 1 8 5c-4 9-11 15-19 16"/>
        <path className="pulse-mitt" d="M77 52c-.7-4 0-10 1.8-12.4a2 2 0 0 1 3.4 1.5l-.2 3.8c1.9-3 4.1-3.9 5.3-2.2 1.5 1.9-.2 7.8-3.4 11.4"/>
      </g>
      <path className="pulse-head" d="M16 37c0-13 9-22 22-22h20c13 0 22 9 22 22 0 14-10 22-22 22H38c-12 0-22-8-22-22Z"/>
      <path className="pulse-highlight" d="M23 30c2-6 7-9 13-10"/>
      <rect className="pulse-screen" x="24" y="25" width="48" height="27" rx="13.5"/>
      <g className="pulse-eyes">
        <path d="M36 36c0-2 1-3 2.5-3s2.5 1 2.5 3v2c0 2-1 3-2.5 3S36 40 36 38Zm19 0c0-2 1-3 2.5-3s2.5 1 2.5 3v2c0 2-1 3-2.5 3S55 40 55 38Z"/>
        <circle className="pulse-eye-light" cx="39" cy="35.5" r=".8"/>
        <circle className="pulse-eye-light" cx="58" cy="35.5" r=".8"/>
      </g>
      <path className="pulse-blush" d="M30 43h4m28 0h4"/>
      <path className="pulse-smile" d="M44 42q4 6 8 0"/>
      <g className="pulse-badge">
        <circle cx="58" cy="69" r="6.5"/>
        <path d="M58 66v6m-3-3h6"/>
      </g>
      <path className="pulse-clipboard" d="m15 59 15-4 5 15-15 4Z"/>
      <path className="pulse-clip" d="m20 58-.5-2 6-1.6.6 2m-4 9 2.5 1.6 3-5"/>
      <path className="pulse-mitt" d="M16 63c-2 1-2 3-.6 5 1.2 2 3.5 2 5.5.5 1.4-1.1.6-2.9-.5-3.8-1.2-.8-2.8-2.4-4.4-1.7Z"/>
    </g>
  </svg>;
}

export function HealthLoading({message, size = 'compact'}: {message: string; size?: 'compact' | 'panel'}) {
  return <div className={'health-loading health-loading--' + size} role="status" data-health-loader>
    <div className="health-loading-mascot">
      <PulseMascot animated/>
      {size === 'panel' && <span className="health-loading-hover" aria-hidden="true"><i/><i/><i/></span>}
    </div>
    <div className="health-loading-caption">
      <span>{message}</span>
      <span className="health-loading-dots" aria-hidden="true"><i/><i/><i/></span>
    </div>
  </div>;
}
