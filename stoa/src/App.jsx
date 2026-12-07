import './App.css'
import ResultView from './components/ResultView'
import ResultForm from './components/RequestForm'

function App() {
  return (
    <main className="app">
      <ResultForm onSubmitPrompt={(p) => console.log(p)} />
      <ResultView
        prompt="What does Mill mean by the harm principle?"
        kind="answer"
        text={"Testing 123 123 Testing 123 123Testing 123 123\n\n"}
      />
    </main>
  )
}

export default App
