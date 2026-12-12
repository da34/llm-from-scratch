
## langgraph 



### State

每次运行的状态存储，会跟着整个会话，可以存储一些需要的指标，比如 llm调用次数, tool_call 次数，或者是一些 prompt

### Node
可以运行的节点，任意都能注册为节点，比如 llm 的回复， tool 的调用，


### Edge

将就 node 互相连接起来，比如 llm 通过条件连接，llm 如有tool call, 就连接到 tool
