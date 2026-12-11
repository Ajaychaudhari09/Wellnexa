// Retry reads only. Never repeat a health-record write after an ambiguous failure.
export function retryableRead(error) {
  return (error instanceof TypeError && error.status === undefined)
    || [408, 500, 502, 503, 504].includes(error?.status);
}

export function refreshFailure(status) {
  // Only an explicit authentication rejection means the session is gone.
  if (status === 401) return null;
  return Object.assign(new Error('Could not refresh your session right now. Please try again.'), {
    status: status >= 500 || status === 429 ? status : 503,
  });
}
