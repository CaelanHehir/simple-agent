*This project has been created as part of the 42 curriculum by bturro, shapetit, chehir*

# Agent Smith
We've all heard about the bleak possibility of humanity creating an AI that ends up going rogue and trying to kill us all. We've read the books, we've watched the movies, we know that artificial intelligence is a potentially dangerous technology and that we should tread with caution.

Today, when people talk about AI, they're usually referring to a *specific type* of AI called Large Language Models, or LLMs for short, which are neural networks that (more or less) predict the next word in a given context. This may not sound like much, but an LLM with a good set of instructions can do all sorts of handy things, like answer questions, do people's homework, or count how many 'r's are in the word "strawberry" with 70% accuracy. What's more is that on top of being super useful, they're also relatively safe! There is no risk of an LLM taking over the world or sending evil robots back in time to kill us because they have no way of interacting with the outside world.

... It'd be pretty useful if they could though, wouldn't it?

---

## Description
> "For science. You monster." - GLaDOS, *Portal 2*

Our goal for this project is to build an autonomous AI agent capable of reasoning, generating, executing, and iterating on code to solve programming challenges in a secure, sandboxed environment. That's a whole lot of technical jargon just to say that we're giving an LLM access to our computer, but *safely*. We need to create a system that allows an LLM to interact with the outside world, and this system is called an Agent. An Agent Smith, if you will... Perchance.

For this to work, we will need three super special ingredients:
- An **LLM**, to generate responses, code, and tool calls
- An **MCP server**, to provide tools for the LLM
- A **sandbox**, to impose restrictions on the LLM (limited filesystem and commands, memory use limits, etc...)

These three components are used to create the agentic loop:
- **Thought**: The LLM thinks about the task it's been given, and what it needs to do next
- **Code**: It outputs a code block that it would like to run
- **Observation**: The code is executed by the sandbox, and the output is fed back into the LLM's context

This repeats until the task is solved, or the model exceeds the time (or token) limit.

Put all of this together and the result is an AI trapped in a controlled environment from which it can't escape, while we freely use it for our benefit. Sounds kind of familiar...


## Instructions
...



## Details
...

### System Architecture
...


### Agent Loop Explanation
...


### Sandbox Design
...


### Tool Implementation Details
...


### Benchmark Results & Analysis
...



## Resources

### Research
Creating an AI agent from scratch was quite the undertaking. None of us had worked on a project on this scale before, and there were a lot of moving parts we needed to incorporate into the finished product. On top of that, we're working with a very new and complex technology. All of this meant that we initally had no idea what we were doing, and a lot of research was needed before we understood the subject enough to start working on our implementation.

#### AI Agents & LLM:
- [Building Effective AI Agents \ Anthropic](https://www.anthropic.com/engineering/building-effective-agents)
- [A survey on large language model based autonomous agents | Frontiers of Computer Science | Springer Nature Link](https://link.springer.com/article/10.1007/s11704-024-40231-1)
- [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/pdf/2210.03629)
- [Python: Create a ReAct Agent from Scratch · YouTube](https://www.youtube.com/watch?v=hKVhRA9kfeM)
- [A practical guide to building agents | OpenAI](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/)
- [Agent Harness explained in 8min · YouTube](https://www.youtube.com/watch?v=1a1VXDdIyrk)
- [Generative Agents: Interactive Simulacra of Human Behavior](https://arxiv.org/pdf/2304.03442)

#### MCP:
- [What is the Model Context Protocol (MCP)?](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro)
- [How Model Context Protocol (MCP) actually works · YouTube](https://www.youtube.com/watch?v=cGuyrANVi4A)
- [Build an MCP server - Model Context Protocol](https://modelcontextprotocol.io/docs/2026-07-28/develop/build-server)
- [FastMCP](https://gofastmcp.com/getting-started/welcome)

#### Tool use:
- [Writing effective tools for AI agents—using AI agents \ Anthropic](https://www.anthropic.com/engineering/writing-tools-for-agents)
- [JSON-RPC Client · YouTube](https://www.youtube.com/watch?v=FmeyLUKHI4Q&t=22s)
- [Toolformer: Language Models Can Teach Themselves to Use Tools](https://arxiv.org/pdf/2302.04761)

#### Benchmarks:
- [[2310.06770] SWE-bench: Can Language Models Resolve Real-World GitHub Issues?](https://arxiv.org/abs/2310.06770)
- [Raising the bar on SWE-bench Verified with Claude 3.5 Sonnet](https://www.anthropic.com/news/swe-bench-sonnet)
- [SWE-bench Leaderboards](https://www.swebench.com/)

#### Sandbox:
- [Secure code execution · Hugging Face](https://huggingface.co/docs/smolagents/tutorials/secure_code_execution)
- [openedx/codejail: Secure code execution · GitHub (open source sandbox example)](https://github.com/openedx/codejail)
- [Sandboxing Untrusted Python Code: Secure Execution Strategies and UBOS Solutions](https://ubos.tech/news/sandboxing-untrusted-python-code-secure-execution-strategies-and-ubos-solutions/)
- [Introducing LangSmith Sandboxes: Secure Code Execution for Agents](https://www.langchain.com/blog/introducing-langsmith-sandboxes-secure-code-execution-for-agents#why-sandboxes)
- [Notes on sandboxing untrusted code - why Python can't be sandboxed · GitHub](https://gist.github.com/mavdol/2c68acb408686f1e038bf89e5705b28c)

#### Divers:
- [Introducing smolagents: simple agents that write actions in code](https://huggingface.co/blog/smolagents)
- [agents.py - huggingface/smolagents · GitHub (an example of a sandboxed agent)](https://github.com/huggingface/smolagents/blob/main/src/smolagents/agents.py)

---

### Documentation

#### Project Management
Given the large scale of the project, we deemed it important to focus on project management before writing any code. Using GitHub projects, we separated the project into 9 Milestones and 58 issues. We then created a layout with a Kanban board and a roadmap containing these issues, assigned at least one team member to each task, and set estimated dates and durations for each issue.

The goal here was not necessarily to set deadlines, but rather show the general order in which tasks needed to be completed. The dates were updated as we worked to reflect the real start and end dates, rather than the estimations. The inial project management drafts are in the `docs` folder:
- [GitHub issues draft](docs/ISSUES.md)
- [Project requirements](docs/REQUIREMENTS.md)


#### Technical Documentation
Sandbox docs (update once branches are merged):
- [File name](docs/sandbox/file_name)
- [File name](docs/sandbox/file_name)
- [File name](docs/sandbox/file_name)

Other (placeholder, might delete):
- [File name](docs/sandbox/file_name)
- [File name](docs/sandbox/file_name)

---

### AI Usage
Throughout our work on this project, we tried to maintain a mature use of AI in order to work faster without compromising our understanding of the subjects at hand. Our use cases for AI included:
- Asking for exaplanations for complicated topics
- Getting usage examples for unfamiliar libraries 
- Advice on how to fix certain bugs
- Having it evaluate our plans
- Drafting the project documentation files
