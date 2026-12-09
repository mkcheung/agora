import { useSelector } from 'react-redux'
import { selectStatus, selectError } from '../features/request/selectors'

const RequestStatus = () => {
    const status = useSelector(selectStatus)
    const error = useSelector(selectError)

    if (status === 'loading') {
        return <p className="request-status" aria-live="polite">Asking Agora...</p>
    }
    if (status === 'failed') {
        return <p className="request-status" role="alert">{error.message}</p>
    }

    return null
}

export default RequestStatus