class FakeRunner {
    def __init__(self, output):
        self.output = output_parser
        self.calls = 0
    def invoke(self, graph_input, /):
        self.calls += 1
        return self.output
}