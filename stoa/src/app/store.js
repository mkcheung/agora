import {
    configureStore
} from '@reduxjs/toolkit'
import createSagaMiddleware from 'redux-saga'
import requestReducer from '../features/request/requestSlice'
import rootSaga from './rootSaga'
import { createFakeApi } from '../api/fakeApi'

export function makeStore(api) {
    const sagaMiddleware = createSagaMiddleware()
    const store = configureStore({
        reducer: { request: requestReducer },
        middleware: (getDefault) => getDefault({ thunk: false }).concat(sagaMiddleware)
    })
    sagaMiddleware.run(rootSaga, api)
    return store
}

export const store = makeStore(createFakeApi())