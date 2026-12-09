import {
    call,
    put,
    select,
    takeLeading
} from 'redux-saga/effects'
import {
    requestSubmitted,
    requestStarted,
    requestSucceeded,
    requestFailed
} from './requestSlice'
import {
    selectCanSubmit
} from './selectors'
import {
    toPlainError
} from '../../api/errors'

function* submitWorker(api, action) {
    if (!(yield select(selectCanSubmit))) return
    const {
        requestId,
        prompt
    } = action.payload
    yield put(requestStarted({ requestId, prompt }))
    try {
        const result = yield call(api.postInquiry, prompt)
        yield put(requestSucceeded({ requestId, result }))
    } catch (err) {
        yield put(requestFailed({ requestId, error: toPlainError(err) }))
    }
}

export function* watchSubmit(api) {
    yield takeLeading(requestSubmitted.type, submitWorker, api)
}