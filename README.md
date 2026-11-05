*This project has been created as part of the 42 curriculum by bturro, shapetit, chehir*

# Introduction
...



# Description
An autonomous AI agent capable of reasoning, generating, executing, and iterating on code to solve programming challenges in a secure, sandboxed environment.



# Instructions
...



# Details
...

## System Architecture
...


## Agent Loop Explanation
...


## Sandbox Design
...


## Tool Implementation Details
...


## Benchmark Results & Analysis
...



# Resources

### Research
Creating an AI agent from scratch was quite the undertaking. None of us had worked on a project on this scale before, and there were a lot of moving parts we needed to incorporate into the finished product. On top of that, we're working with a very new and complicated technology. All of this meant that we initally had no idea what we were doing, and a lot of research was needed before we understood the subject enough to start working on it. 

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
Given the large scale of the project, and that our group was composed of three people, we deemed it important to focus on project management before writing any code. Using GitHub projects, we separated the project into 9 Milestones and 58 issues. We then input these into a Kanban board and Roadmap, assigned at least one team member to each task, and set estimated dates and durations for each issue.

The point of the roadmap was not necessarily to set deadlines, but rather show the order in which tasks needed to be completed. The dates were updated as we worked to reflect the real start and end dates, rather than the estimations. The inial project management drafts are in the `docs` folder if you'd like to criticize them:
- [GitHub issues draft](docs/ISSUES.md)
- [Project requirements](docs/REQUIREMENTS.md)


#### Technical Documentation
Blablabla sandbox, mcp server, orchestrator blablabla

---

### AI Usage
Throughout our work on this project, we tried to maintain a mature use of AI in order to work faster without compromising our understanding of the subjects at hand. Our use cases for AI included:
- Asking for exaplanations about complicated problems
- Getting examples on how to use libraries we hadn't encountered before 
- Advice on how to fix certain bugs
- Having it evaluate our plans
- Drafting the project documentation files
