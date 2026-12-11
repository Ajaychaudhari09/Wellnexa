import './health-loading.css';

export function HealthLoading({message, size = 'compact'}: {message: string; size?: 'compact' | 'panel'}) {
  return <div className={'health-loading health-loading--' + size} role="status" data-health-loader>
    <svg className="health-loading-icon" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <ellipse className="health-loading-shadow" cx="32" cy="56" rx="16" ry="3"/>
      <g className="health-loading-body">
        <path className="health-loading-heart" d="M32 52c-7-4-23-14-23-27 0-8 6-14 14-14 4 0 7 2 9 5 3-3 6-5 10-5 8 0 14 6 14 14 0 13-17 23-24 27Z"/>
        <path className="health-loading-shine" d="M15 25c0-4 3-8 7-9"/>
        <path className="health-loading-cheeks" d="M18 33h4m21 0h4"/>
        <path className="health-loading-face" d="M24 27v2m16-2v2m-12 5c2 4 6 4 8 0"/>
        <circle className="health-loading-badge" cx="48" cy="46" r="8"/>
        <path className="health-loading-cross" d="M48 42v8m-4-4h8"/>
      </g>
      <path className="health-loading-spark" d="M9 9v6m-3-3h6m43-7v8m-4-4h8"/>
    </svg>
    <div className="health-loading-caption">
      <span>{message}</span>
      <span className="health-loading-dots" aria-hidden="true"><i/><i/><i/></span>
    </div>
  </div>;
}
