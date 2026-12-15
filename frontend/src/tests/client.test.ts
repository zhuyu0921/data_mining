import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest';
import { ApiClient, ApiError } from '../api/client';

describe('ApiClient', () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    globalThis.fetch = vi.fn();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it('sends JSON with same-origin credentials and parses useful API errors', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: [{ message: 'bad query' }] }), {
        status: 422,
        headers: { 'content-type': 'application/json' },
      }),
    );
    const api = new ApiClient('/api');

    await expect(api.request('/sql/execute', { method: 'POST', body: JSON.stringify({ statement: 'select 1' }) })).rejects.toMatchObject({
      status: 422,
      message: 'bad query',
    } satisfies Partial<ApiError>);
    const init = vi.mocked(fetch).mock.calls[0]?.[1] as RequestInit;
    expect(init.credentials).toBe('same-origin');
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/json');
  });

  it('does not add a JSON content type to FormData uploads', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({ id: 'd1' }), { status: 201 }));
    const api = new ApiClient('/api');
    const form = new FormData();
    form.append('file', new File(['a,b\n1,2'], 'data.csv', { type: 'text/csv' }));

    await expect(api.request('/projects/p1/datasets', { method: 'POST', body: form })).resolves.toEqual({ id: 'd1' });
    const init = vi.mocked(fetch).mock.calls[0]?.[1] as RequestInit;
    expect(new Headers(init.headers).has('Content-Type')).toBe(false);
  });

  it('renders FastAPI validation details without leaking rejected inputs', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({ detail: [
      { loc: ['body', 'name'], msg: 'Field required', type: 'missing', input: 'private-value' },
      { message: 'Invalid connection' },
    ] }), { status: 422 }));

    await expect(new ApiClient('/api').request('/projects')).rejects.toMatchObject({
      status: 422,
      message: 'body.name: Field required; Invalid connection',
    });
  });

  it('serializes structured errors that have no message field', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(JSON.stringify({ detail: [
      { reason: 'unsupported operator' },
    ] }), { status: 400 }));

    await expect(new ApiClient('/api').request('/workflows')).rejects.toMatchObject({
      message: '{"reason":"unsupported operator"}',
    });
  });

  it('returns blobs and text without treating them as JSON', async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce(new Response('download', { status: 200 }))
      .mockResolvedValueOnce(new Response('preview', { status: 200 }));
    const api = new ApiClient('/api');
    const blob = await api.download('/datasets/d1/content');
    expect(blob.size).toBe(new TextEncoder().encode('download').length);
    expect(Object.prototype.toString.call(blob)).toBe('[object Blob]');
    await expect(api.text('/datasets/d1/preview')).resolves.toBe('preview');
  });
});
