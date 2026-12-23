import {
    createSlice,
    type PayloadAction
} from '@reduxjs/toolkit'
import type {
    InquiryResult,
    PlainError,
    Phase,
    UnfinishedJobStatus
} from '../../api/types'

export interface RequestState {
    phase: Phase
    serverStatus: UnfinishedJobStatus | null
    requestId: string | null
    submittedPrompt: string
    result: InquiryResult | null
    error: PlainError | null
}

interface StartedPayload {
    requestId: string;
    prompt: string;
}

interface ObservedPayload {
    requestId: string;
    serverStatus: UnfinishedJobStatus;
}

interface SucceededPayload {
    requestId: string;
    result: InquiryResult;
}

interface FailedPayload {
    requestId: string;
    error: PlainError;
}

const initialState: RequestState = {
    phase: 'idle',
    serverStatus: null,
    requestId: null,
    submittedPrompt: '',
    result: null,
    error: null
}

const requestSlice = createSlice({
    name: 'request',
    initialState,
    reducers: {
        requestSubmitted(_state, _action: PayloadAction<StartedPayload>) { },

        requestStarted(state, action: PayloadAction<StartedPayload>) {
            const { requestId, prompt } = action.payload;
            state.phase = 'submitting';
            state.serverStatus = null;
            state.requestId = requestId;
            state.submittedPrompt = prompt;
            state.result = null;
            state.error = null;
        },

        jobObserved(state, action: PayloadAction<ObservedPayload>) {
            if (action.payload.requestId !== state.requestId) return;
            state.phase = 'observing';
            state.serverStatus = action.payload.serverStatus;
        },

        requestSucceeded(state, action: PayloadAction<SucceededPayload>) {
            if (action.payload.requestId !== state.requestId) return;
            state.phase = 'succeeded';
            state.serverStatus = null;
            state.result = action.payload.result;
        },

        requestFailed(state, action: PayloadAction<FailedPayload>) {
            if (action.payload.requestId !== state.requestId) return;
            state.phase = 'failed';
            state.serverStatus = null;
            state.error = action.payload.error;
        },

        observationFailed(state, action: PayloadAction<FailedPayload>) {
            if (action.payload.requestId !== state.requestId) return;
            state.phase = 'observationError';
            state.error = action.payload.error;
        },
    },
});

export const {
    requestSubmitted,
    requestStarted,
    jobObserved,
    requestSucceeded,
    requestFailed,
    observationFailed,
} = requestSlice.actions;

export default requestSlice.reducer;