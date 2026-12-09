import { createSlice } from '@reduxjs/toolkit'

const initialState = {
    status: 'idle',
    requestId: null,
    submittedPrompt: '',
    result: null,
    error: null
}

const requestSlice = createSlice({
    name: 'request',
    initialState,
    reducers: {
        requestSubmitted() { },
        requestStarted(state, action) {
            const { requestId, prompt } = action.payload
            state.status = 'loading'
            state.requestId = requestId
            state.submittedPrompt = prompt
            state.result = null
            state.error = null
        },
        requestSucceeded(state, action) {
            if (action.payload.requestId !== state.requestId) return
            const { result } = action.payload
            state.status = 'succeeded'
            state.result = result
        },
        requestFailed(state, action) {
            if (action.payload.requestId !== state.requestId) return
            state.status = 'failed'
            state.error = action.payload.error
        }
    }
})

export const {
    requestSubmitted,
    requestStarted,
    requestSucceeded,
    requestFailed
} = requestSlice.actions

export default requestSlice.reducer