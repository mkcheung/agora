import { afterEach, describe, expect, it, vi } from 'vitest';
import { errorFromResponse, postInquiry, validateResult } from './httpApi';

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

        expect(err.message).toBe('too short; too long');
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