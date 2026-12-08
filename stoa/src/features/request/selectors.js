export const selectStatus = (state) => state.request.status
export const selectResult = (state) => state.request.result
export const selectCanSubmit = (state) => state.request.status !== 'loading'