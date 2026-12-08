import {
    describe,
    it,
    expect
} from 'vitest'
import reducer, {
    requestStarted,
    requestSucceeded
} from './requestSlice'

it('ignores a result for an old request', () => {
    let state = reducer(undefined, requestStarted({ requestId: 'B', prompt: 'q' }))
    state = reducer(state, requestSucceeded({ requestId: 'A', result: { kind: 'answer', text: 'old' } }))
    expect(state.result).toBeNull()
})