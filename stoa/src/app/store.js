import {
    configureStore
} from '@reduxjs/toolkit'
import createSagaMiddleware from 'redux-saga'
import requestReducer from '../features/request/requestSlice'
import rootSaga from './rootSaga'
import { createFakeApi } from '../api/fakeApi'
import { postInquiry } from '../api/httpApi'

export function makeStore(api) {
    const sagaMiddleware = createSagaMiddleware()
    const store = configureStore({
        reducer: { request: requestReducer },
        middleware: (getDefault) => getDefault({ thunk: false }).concat(sagaMiddleware)
    })
    sagaMiddleware.run(rootSaga, api)
    return store
}

const api =
    import.meta.env.VITE_API_MODE === 'fake'
        ? createFakeApi()
        : { postInquiry };
export const store = makeStore(api)