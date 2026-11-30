export async function checkHealth(signal?: AbortSignal): Promise<boolean> {
  const response = await fetch('/api/v1/health/ready/', { signal, cache: 'no-store' });
  if (!response.ok) return false;
  const data: unknown = await response.json();
  return typeof data === 'object' && data !== null && 'status' in data && data.status === 'ok';
}
