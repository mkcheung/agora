import {
    describe,
    it,
    expect
} from 'vitest'
import reducer, {
    requestStarted,
    jobObserved,
    requestSucceeded,
    observationFailed
} from './requestSlice'

it('ignores a result for an old request', () => {
    let state = reducer(undefined, requestStarted({ requestId: 'B', prompt: 'q' }))
    state = reducer(state, requestSucceeded({ requestId: 'A', result: { kind: 'answer', text: 'old' } }))
    expect(state.result).toBeNull()
})

describe('job phases', () => {
    const started = () =>
        reducer(undefined, requestStarted({ requestId: 'A', prompt: 'q' }));

    it('starts in submitting, with no server status yet', () => {
        const state = started();
        expect(state.phase).toBe('submitting');
        expect(state.serverStatus).toBeNull();
    });

    it('moves to observing when the server reports the job', () => {
        const state = reducer(
            started(),
            jobObserved({ requestId: 'A', serverStatus: 'running' })
        );
        expect(state.phase).toBe('observing');
        expect(state.serverStatus).toBe('running');
    });

    it('ignores a report about another ticket', () => {
        const state = reducer(
            started(),
            jobObserved({ requestId: 'B', serverStatus: 'running' })
        );
        expect(state.phase).toBe('submitting');
        expect(state.serverStatus).toBeNull();
    });

    it('keeps the ticket, prompt and last status when watching breaks', () => {
        let state = reducer(
            started(),
            jobObserved({ requestId: 'A', serverStatus: 'running' })
        );
        state = reducer(
            state,
            observationFailed({
                requestId: 'A',
                error: { code: 'NETWORK_ERROR', message: 'Could not reach Agora.' },
            })
        );
        expect(state.phase).toBe('observationError');
        expect(state.requestId).toBe('A');
        expect(state.submittedPrompt).toBe('q');
        expect(state.serverStatus).toBe('running');
    });
});