const ResultView = ({ prompt, kind, text }) => {
    return (
        <section className="result" aria-labelledby="result-heading">
            <h2 id="result-heading">
                Result
            </h2>
            <p className="result-prompt">You asked: {prompt}</p>
            <p className="result-kind">{kind}</p>
            <div className="result-text">{text}</div>
        </section>
    )
}
export default ResultView
