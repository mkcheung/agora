import {
    useSelector
} from 'react-redux'
import {
    selectPhase,
    selectServerStatus,
    selectError
} from '../features/request/selectors'

function progressText(phase, serverStatus) {
    if (phase === 'submitting') return 'Sending your request...';
    if (phase === 'observing' && serverStatus === 'queued')
        return 'Waiting for Agora to start... (queued)';
    if (phase === 'observing') return 'Agora is working... (running)';
    return '';
}

function problemText(phase, error) {
    if (phase === 'failed') return error.message;
    if (phase === 'observationError') {
        return (
            `Lost contact with Agora while checking on your request: ${error.message}` +
            ' It may still be running, so sending again is turned off.'
        );
    }
    return '';
}

const RequestStatus = () => {
    const phase = useSelector(selectPhase);
    const serverStatus = useSelector(selectServerStatus);
    const error = useSelector(selectError);

    return (
        <>
            <p className="request-status" aria-live="polite">
                {progressText(phase, serverStatus)}
            </p>
            <p className="request-status" role="alert">
                {problemText(phase, error)}
            </p>
        </>
    );
};

export default RequestStatus;