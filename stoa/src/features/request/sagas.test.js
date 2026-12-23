import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { makeStore } from '../../app/store';
import { createFakeApi } from '../../api/fakeApi';
import { ApiError } from '../../api/errors';
import { requestSubmitted } from './requestSlice';
import { selectCanSubmit } from './selectors';

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

function setup() {
    const api = createFakeApi({ latencyMs: 0 });
    const store = makeStore(api);
    const submit = (requestId, prompt = 'q') =>
        store.dispatch(requestSubmitted({ requestId, prompt }));
    const request = () => store.getState().request;

    return { api, store, submit, request };
}

describe('the polling saga', () => {
    it('posts once, checks until the job is done, then stops', async () => {
        const { api, submit, request } = setup();
        submit('A');
        await vi.runAllTimersAsync();

        expect(request().phase).toBe('succeeded');
        expect(request().serverStatus).toBeNull();
        expect(request().result).toEqual({
            kind: 'translation',
            text: 'Fake translation of: q\n\nSecond paragraph.',
        });
        expect(api.calls.createJob).toBe(1);
        expect(api.calls.getJob).toBe(2);

        await vi.advanceTimersByTimeAsync(60_000);
        expect(api.calls.getJob).toBe(2);
    });

    it('waits two seconds between checks', async () => {
        const { api, submit, request } = setup();
        submit('A');

        await vi.advanceTimersByTimeAsync(1_999);
        expect(request().phase).toBe('observing');
        expect(request().serverStatus).toBe('queued');
        expect(api.calls.getJob).toBe(0);

        await vi.advanceTimersByTimeAsync(1);
        expect(api.calls.getJob).toBe(1);
    });

    it('ignores another submit while a job is being watched', async () => {
        const { api, store, submit, request } = setup();
        submit('A');

        await vi.advanceTimersByTimeAsync(1_000);
        expect(selectCanSubmit(store.getState())).toBe(false);

        submit('B');
        await vi.runAllTimersAsync();
        expect(api.calls.createJob).toBe(1);
        expect(request().requestId).toBe('A');
    });

    it('treats a failed job as a final answer, and allows a new request', async () => {
        const { api, store, submit, request } = setup();
        submit('A', 'Translate this #fail');
        await vi.runAllTimersAsync();

        expect(request().phase).toBe('failed');
        expect(request().error).toEqual({
            code: 'INTERNAL_ERROR',
            message: 'Agora could not answer.',
        });
        expect(selectCanSubmit(store.getState())).toBe(true);

        submit('B');
        await vi.runAllTimersAsync();
        expect(api.calls.createJob).toBe(2);
        expect(request().phase).toBe('succeeded');
    });

    it('does not call a broken check a failed job', async () => {
        const { api, store, submit, request } = setup();
        api.getJob = async () => {
            throw new ApiError('NETWORK_ERROR', 'Could not reach Agora.');
        };
        submit('A');
        await vi.runAllTimersAsync();

        expect(request().phase).toBe('observationError');
        expect(request().serverStatus).toBe('queued');
        expect(request().error.code).toBe('NETWORK_ERROR');
        expect(selectCanSubmit(store.getState())).toBe(false);

        submit('B');
        await vi.runAllTimersAsync();
        expect(api.calls.createJob).toBe(1);
    });

    it('treats a rejected POST as a failed request', async () => {
        const { api, submit, request } = setup();
        api.createJob = async () => {
            throw new ApiError('BUSY', 'Another job is still active.');
        };
        submit('A');
        await vi.runAllTimersAsync();

        expect(request().phase).toBe('failed');
        expect(request().error.code).toBe('BUSY');
        expect(api.calls.getJob).toBe(0);
    });
});