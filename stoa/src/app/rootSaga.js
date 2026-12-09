import {
    all
} from 'redux-saga/effects'
import {
    watchSubmit
} from '../features/request/sagas'

export default function* rootSaga(api) {
    yield all([watchSubmit(api)])
}