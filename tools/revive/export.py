import sys,torch; from netc import Clean
class S(torch.nn.Module):
    def __init__(s,n): super().__init__(); s.n=n
    def forward(s,x): return torch.sigmoid(s.n(x))
n=Clean(); n.load_state_dict(torch.load(sys.argv[1])); n.eval()
torch.onnx.export(S(n),torch.zeros(1,2,256,256),"/home/claude/lovi/lovi/omr/revive.onnx",input_names=["x"],output_names=["y"],dynamic_axes={"x":{2:"h",3:"w"},"y":{2:"h",3:"w"}},opset_version=17,dynamo=False)
