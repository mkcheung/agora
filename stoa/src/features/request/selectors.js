export const selectError = (state) => state.request.error
export const selectStatus = (state) => state.request.status
export const selectSubmittedPrompt = (state) => state.request.submittedPrompt
export const selectResult = (state) => state.request.result
export const selectCanSubmit = (state) => state.request.status !== 'loading'