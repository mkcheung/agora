export const selectError = (state) => state.request.error;
export const selectPhase = (state) => state.request.phase;
export const selectServerStatus = (state) => state.request.serverStatus;
export const selectSubmittedPrompt = (state) => state.request.submittedPrompt;
export const selectResult = (state) => state.request.result;

const CAN_SUBMIT_IN = ['idle', 'succeeded', 'failed'];
export const selectCanSubmit = (state) =>
    CAN_SUBMIT_IN.includes(state.request.phase);