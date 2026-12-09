import {
    useState
} from 'react'
import {
    useDispatch, useSelector
} from 'react-redux'
import {
    requestSubmitted
} from '../features/request/requestSlice'
import {
    selectCanSubmit
} from '../features/request/selectors'

const MAX_PROMPT = 4000

const RequestForm = () => {
    const dispatch = useDispatch()
    const canSubmit = useSelector(selectCanSubmit)
    const [draft, setDraft] = useState('')
    const [validationError, setValidationError] = useState('')
    const handleChange = (e) => {
        setDraft(e.target.value)
        if (validationError) {
            setValidationError('')
        }
    }
    const handleSubmit = (e) => {
        e.preventDefault()
        const prompt = draft.trim()
        if (!prompt) {
            return setValidationError('Please enter a question.')
        }
        if (prompt.length > MAX_PROMPT) {
            return setValidationError('Prompt length exceeded.')
        }
        dispatch(requestSubmitted({
            requestId: crypto.randomUUID(), prompt
        }))
    }

    return (
        <form onSubmit={handleSubmit}>
            <label htmlFor='prompt'>Enter your question here:</label>
            <textarea id="prompt" value={draft} onChange={handleChange} rows={5} />
            {validationError && <p role="alert">{validationError}</p>}
            <button type="submit" disabled={!canSubmit}>Send Request:</button>
        </form >
    )
}

export default RequestForm

