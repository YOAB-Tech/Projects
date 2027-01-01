export class ApiError extends Error {
  readonly name = 'ApiError';
  constructor(message: string, readonly status: number, readonly code?: string,
              readonly missingDirectories?: string[]) {
    super(message);
  }
}

export function request(path: string, options: RequestInit & {responseType: 'blob'}): Promise<Blob>;
export function request<T = unknown>(path: string, options?: RequestInit): Promise<T>;
export async function request(path: string, options: RequestInit & {responseType?: 'blob'} = {}) {
  const {responseType, ...init} = options;
  const url = new URL(path, location.href);
  if (url.origin !== location.origin) throw new TypeError('Studio requests must be same-origin.');
  let response: Response;
  try {
    response = await fetch(path, {...init, mode:'same-origin'});
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError('The local studio server is not responding.', 0);
  }
  if (response.ok && responseType === 'blob') return response.blob();
  const text = await response.text();
  let data: unknown;
  if (text) {
    try { data = JSON.parse(text); }
    catch {
      if (response.ok) throw new ApiError('Invalid JSON response.', response.status);
    }
  }
  if (!response.ok) {
    const body = data && typeof data === 'object' ? data as Record<string, unknown> : {};
    throw new ApiError(
      typeof body.error === 'string' && body.error || `Request failed (${response.status})`,
      response.status, typeof body.code === 'string' ? body.code : undefined,
      Array.isArray(body.missing_directories) ? body.missing_directories : undefined,
    );
  }
  return data;
}
