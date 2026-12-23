import {
    call,
    delay,
    put,
    select,
    takeLeading
} from 'redux-saga/effects'
import {
    requestSubmitted,
    requestStarted,
    jobObserved,
    requestSucceeded,
    requestFailed,
    observationFailed
} from './requestSlice'
import {
    selectCanSubmit
} from './selectors'
import {
    toPlainError
} from '../../api/errors'

export const POLL_INTERVAL_MS = 2000

function* observeJob(api, requestId, firstJob) {
    let job = firstJob;

    while (job.status === 'queued' || job.status === 'running') {
        yield put(jobObserved({ requestId, serverStatus: job.status }));
        yield delay(POLL_INTERVAL_MS);
        job = yield call(api.getJob, requestId);
    }

    if (job.status === 'succeeded') {
        yield put(requestSucceeded({ requestId, result: job.result }));
    } else {
        yield put(requestFailed({ requestId, error: job.error }));
    }
}

function* submitWorker(api, action) {
    if (!(yield select(selectCanSubmit))) return;

    const { requestId, prompt } = action.payload;
    yield put(requestStarted({ requestId, prompt }));

    let admitted;
    try {
        admitted = yield call(api.createJob, requestId, prompt);
    } catch (err) {
        yield put(requestFailed({ requestId, error: toPlainError(err) }));
        return;
    }

    try {
        yield call(observeJob, api, requestId, admitted);
    } catch (err) {
        // the job was admitted and may still be running: this is not a failed job
        yield put(observationFailed({ requestId, error: toPlainError(err) }));
    }
}

export function* watchSubmit(api) {
    yield takeLeading(requestSubmitted.type, submitWorker, api)
}