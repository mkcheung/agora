import {
    useState
} from 'react'

const MAX_PROMPT = 4000

const RequestForm = ({ onSubmitPrompt }) => {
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
        onSubmitPrompt(prompt)
    }

    return (
        <form onSubmit={handleSubmit}>
            <label htmlFor='prompt'>Enter your question here:</label>
            <textarea id="prompt" value={draft} onChange={handleChange} rows={5} />
            {validationError && <p role="alert">{validationError}</p>}
            <button type="submit">Send Request:</button>
        </form >
    )
}

export default RequestForm

