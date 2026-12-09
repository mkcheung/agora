import { useSelector } from 'react-redux'
import { selectResult, selectSubmittedPrompt } from '../features/request/selectors'

const ResultView = () => {
    const result = useSelector(selectResult)
    const prompt = useSelector(selectSubmittedPrompt)

    if (!result) {
        return null
    }

    return (
        <section className="result" aria-labelledby="result-heading">
            <h2 id="result-heading">
                Result
            </h2>
            <p className="result-prompt">You asked: {prompt}</p>
            <p className="result-kind">{result.kind}</p>
            <div className="result-text">{result.text}</div>
        </section>
    )
}
export default ResultView
