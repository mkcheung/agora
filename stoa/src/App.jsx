import './App.css'
import ResultView from './components/ResultView'
import RequestForm from './components/RequestForm'
import RequestStatus from './components/RequestStatus'

function App() {
  return (
    <main className="app">
      <RequestForm />
      <RequestStatus />
      <ResultView />
    </main>
  )
}

export default App
