import { afterEach, describe, expect, it, vi } from 'vitest';
import {
    createJob,
    errorFromResponse,
    getJob,
    postInquiry,
    validateJob,
    validateResult
} from './httpApi'


describe('errorFromResponse', () => {
    it('uses the server envelope', () => {
        const err = errorFromResponse(500, {
            code: 'INTERNAL_ERROR',
            message: 'Agora hit an unexpected error.',
        });

        expect(err.code).toBe('INTERNAL_ERROR');
        expect(err.message).toBe('Agora hit an unexpected error.');
    });

    it('joins FastAPI 422 details', () => {
        const err = errorFromResponse(422, {
            detail: [{ msg: 'too short' }, { msg: 'too long' }],
        });

        expect(err.message).toBe('Please enter a question of 1 to 4,000 characters.');
    });

    it('treats an empty 502 as unreachable', () => {
        expect(errorFromResponse(502, null).code).toBe('NETWORK_ERROR');
    });

    it('falls back to a message with the status', () => {
        expect(errorFromResponse(418, null).message).toContain('418');
    });
});

describe('validateResult', () => {
    it('accepts a known kind with text', () => {
        expect(validateResult({ kind: 'answer', text: 'Hi' })).toEqual({
            kind: 'answer',
            text: 'Hi',
        });
    });

    it.each([
        null,
        { kind: 'poem', text: 'Hi' },
        { kind: 'answer', text: ' ' },
        { kind: 'answer' },
    ])('rejects %j', (body) => {
        expect(() => validateResult(body)).toThrow('could not read');
    });
});

describe('postInquiry', () => {
    afterEach(() => vi.unstubAllGlobals());

    it('returns the result on 200', async () => {
        vi.stubGlobal(
            'fetch',
            vi.fn(async () =>
                new Response(JSON.stringify({ kind: 'answer', text: 'Hi' }), {
                    status: 200,
                })
            )
        );

        await expect(postInquiry('q')).resolves.toEqual({
            kind: 'answer',
            text: 'Hi',
        });

        expect(fetch).toHaveBeenCalledWith(
            '/api/inquiry',
            expect.objectContaining({ method: 'POST' })
        );
    });

    it('maps an empty 502 to NETWORK_ERROR', async () => {
        vi.stubGlobal(
            'fetch',
            vi.fn(async () => new Response('', { status: 502 }))
        );

        await expect(postInquiry('q')).rejects.toMatchObject({
            code: 'NETWORK_ERROR',
        });
    });

    it('maps a thrown fetch to NETWORK_ERROR', async () => {
        vi.stubGlobal(
            'fetch',
            vi.fn(async () => {
                throw new TypeError('Failed to fetch');
            })
        );

        await expect(postInquiry('q')).rejects.toMatchObject({
            code: 'NETWORK_ERROR',
        });
    });

    it('times out', async () => {
        // a fetch that never answers, except to reject when aborted, like the real one
        vi.stubGlobal(
            'fetch',
            vi.fn(
                (url, { signal }) =>
                    new Promise((_, reject) => {
                        signal.addEventListener('abort', () =>
                            reject(new DOMException('aborted', 'AbortError'))
                        );
                    })
            )
        );

        await expect(postInquiry('q', { timeoutMs: 10 })).rejects.toMatchObject({
            code: 'TIMEOUT',
        });
    });

});

const ID = '11111111-1111-4111-8111-111111111111';

describe('validateJob', () => {
    it.each([
        { job_id: ID, status: 'queued', result: null, error: null },
        { job_id: ID, status: 'running', result: null, error: null },
        {
            job_id: ID,
            status: 'succeeded',
            result: { kind: 'translation', text: 'Hi' },
            error: null,
        },
        {
            job_id: ID,
            status: 'failed',
            result: null,
            error: { code: 'INTERNAL_ERROR', message: 'Boom' },
        },
    ])('accepts a $status job', (body) => {
        expect(validateJob(body, ID)).toEqual(body);
    });

    it.each([
        null,
        { job_id: ID, status: 'paused', result: null, error: null },
        { job_id: ID, status: 'succeeded', result: null, error: null },
        { job_id: ID, status: 'failed', result: null, error: null },
        { job_id: 'someone-else', status: 'queued', result: null, error: null },
    ])('rejects %j', (body) => {
        expect(() => validateJob(body, ID)).toThrow('could not read');
    });
});