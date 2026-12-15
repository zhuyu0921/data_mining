export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

function errorDetail(payload: unknown): string | undefined {
  if (!payload || typeof payload !== 'object') return undefined;
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === 'string') return detail;
  if (detail !== undefined) {
    if (Array.isArray(detail)) {
      const messages = detail
        .map((item: unknown) => {
          if (!item || typeof item !== 'object') return String(item ?? '');
          const issue = item as { message?: unknown; msg?: unknown; loc?: unknown };
          const message = issue.message ?? issue.msg;
          if (typeof message === 'string') {
            const location = Array.isArray(issue.loc) ? issue.loc.join('.') : '';
            return location ? `${location}: ${message}` : message;
          }
          return JSON.stringify(item);
        })
        .filter(Boolean);
      if (messages.length) return messages.join('; ');
    }
    try {
      return JSON.stringify(detail);
    } catch {
      return String(detail);
    }
  }
  return undefined;
}

export class ApiClient {
  readonly baseUrl: string;

  constructor(baseUrl = '/services/dm-platform-api/api') {
    this.baseUrl = baseUrl.replace(/\/$/, '');
  }

  async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const headers = new Headers(options.headers);
    const body = options.body;
    if (body !== undefined && !(body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }
    const response = await fetch(this.url(path), {
      ...options,
      credentials: 'same-origin',
      headers,
    });
    if (!response.ok) {
      let payload: unknown;
      try {
        payload = await response.clone().json();
      } catch {
        payload = undefined;
      }
      throw new ApiError(response.status, errorDetail(payload) ?? (response.statusText || `Request failed (${response.status})`));
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  async download(path: string, signal?: AbortSignal): Promise<Blob> {
    const response = await this.raw(path, signal);
    return response.blob();
  }

  async text(path: string, signal?: AbortSignal): Promise<string> {
    const response = await this.raw(path, signal);
    return response.text();
  }

  private async raw(path: string, signal?: AbortSignal): Promise<Response> {
    const response = await fetch(this.url(path), { credentials: 'same-origin', signal });
    if (!response.ok) {
      let payload: unknown;
      try {
        payload = await response.clone().json();
      } catch {
        payload = undefined;
      }
      throw new ApiError(response.status, errorDetail(payload) ?? (response.statusText || `Request failed (${response.status})`));
    }
    return response;
  }

  private url(path: string): string {
    return `${this.baseUrl}/${path.replace(/^\//, '')}`;
  }
}
