I'll read the video page to find the layers and what each one covers.

Expanding the description to find the transcript.

The video is Aish Reganti's "2,000+ Hours of Learning Agentic AI System Design in 20 Minutes". It uses an e-commerce customer support agent as the running example. The agent answers help-center questions, looks up orders, creates tickets, and escalates to a human when it's unsure. Here are the takeaways for each of the five layers, with timestamps.

## Layer 1: Scope and assumptions (1:21–4:25)

**Main idea:** Understand the problem before you pick any solution. Beginners jump straight to RAG, agents or multi-agent setups. Much of system design is scoping the problem and making your assumptions explicit.

**Four scoping questions:**

1. Who is the user, and what problem do they have?
2. What outcome are we trying to improve?
3. Which part of the workflow should the AI handle?
4. How much agency should the system have? This is the agency-control trade-off. Should it only draft replies for a human to approve, answer directly, or also take actions?

**Example answers:**

- The user is a customer who needs support, and many of their requests are repetitive.
- The outcome is to resolve more routine requests without a human agent.
- The AI answers FAQs, looks up orders, creates tickets, and escalates when it isn't confident.
- Low-risk actions are autonomous. High-risk actions, like refunds, need a policy check or human approval.

**Four assumption buckets:**

- **Data:** a few thousand help-center articles, mostly English.
- **Input types:** short requests, some semantic ("can I return this?"), some exact (order IDs, error codes). Usually one article is enough to answer.
- **Operating constraints:** thousands of customers per day, answers within a few seconds.
- **Action risk:** order lookup is safe, refunds are not.

**Takeaways:**

- In an interview, ask the interviewer as many assumption questions as you can. You're then designing against something explicit, not something in your head.
- These assumptions drive every later decision.

## Layer 2: Architecture, using KARC (4:25–11:08)

KARC is Aish's own framework: **K**now, **A**ct, **R**emember, **C**oordinate. Every part of the architecture should trace back to an assumption from Layer 1. (A commenter suggests KRAC, on the grounds that memory shapes permissions. That's the commenter's idea, not the video's.)

### Know: retrieval and RAG (5:01–6:36)

- The knowledge lives in unstructured documents: return, shipping and cancellation policies, and troubleshooting steps.
- The first job is to retrieve the right information before answering.
- A reasonable v1 pipeline is parse and chunk, create embeddings, then store them in a vector database.
- Use **hybrid retrieval**. Vector search handles semantic questions ("can I send this back?" maps to the return policy). BM25 keyword search handles exact things like SKUs and IDs.
- Add a **reranker** and pass only the most relevant chunks to the model.
- Don't start with GraphRAG or complex retrieval, because one article usually answers one question. Revisit if evals show many questions need several documents.

### Act: tools, permissions and trust boundaries (6:36–8:36)

- Four core tools: `lookup_order`, `create_ticket`, `check_refund_eligibility`, `escalate_to_human`.
- The tool is "check refund eligibility", not "issue refund". The agent only gathers information on high-risk actions, which follows from the agency decision in Layer 1.
- Apply four design questions to every tool:
    1. **Permissions:** least privilege. `lookup_order` gets read-only access, limited to the authenticated customer's orders.
    2. **Blast radius:** ask what happens if the tool misfires. Refunds and cancellations sit behind a deterministic policy and human approval.
    3. **Failure handling:** tools time out and APIs go down. Retry within a limit, then escalate to a human.
    4. **Trust boundaries:** treat user messages, retrieved documents and tool outputs as untrusted data. An instruction found inside a document shouldn't be executed, especially when the agent has private data and action-taking tools. This is prompt-injection defence.

### Remember: four types of memory (8:36–10:03)

|Type|What it holds|Needed in v1?|
|---|---|---|
|**Working**|The current conversation, retrieved info, intermediate tool results|Yes, required|
|**Semantic**|Persistent facts about the user or account (preferences, transaction info)|Some of it|
|**Episodic**|What happened before, such as "contacted yesterday, order already escalated" or a refund history|Yes, useful, so the agent doesn't repeat actions|
|**Procedural**|How the system should behave, learned from past patterns or preferences|Probably not in v1|

The point is that you don't have to use all four. Pick what your assumptions justify.

### Coordinate: tie it together (10:03–11:08)

- The v1 design is a **single agent** with hybrid RAG, a small set of scoped tools, and memory for the current conversation and relevant past actions.
- The request flow:
    1. Authenticate the user.
    2. Pull in retrieval and memory.
    3. Give the agent only the tools it's allowed to use.
    4. The agent then answers, calls a tool, asks for more information, or escalates.
- The prompt says high-risk actions go through a policy check or human approval.
- The loop has hard limits on retries, steps and timeouts, so the agent can't run forever.

## Layer 3: Observability, logging and evals (11:08–14:07)

**Main idea:** Observability is how you understand the system after you've built it. If something fails, you should be able to trace where it went wrong, not just see that the final answer was bad.

**Three questions:** What do we log? What evals sit on top of those logs? Which evals run online and which run offline?

**What to log:**

- model inputs and outputs
- what was retrieved
- which tools were called, with what arguments
- retry counts
- latency per step
- cost

**Evals must be actionable.** They are metrics that show how well one dimension of the system performs, so you know what to fix. Ask what can go wrong in each component:

|Component|Failure|Metrics|
|---|---|---|
|**Knowledge**|Irrelevant or missing context|Context precision, context recall|
|**Knowledge**|Good retrieval but a poor answer|Groundedness / faithfulness|
|**Tools**|Wrong tool, wrong arguments, or tool failure|Tool selection accuracy, argument accuracy, tool success rate, retry rate|
|**Overall agent**|Didn't escalate when it should have, or didn't complete the task|Resolution rate, escalation correctness, latency, cost per resolution, CSAT|

**Two ways to implement evals:**

- **Code-based metrics** for objective checks: right tool called, valid arguments, schema correct.
- **LLM judges** for subjective checks: groundedness, usefulness, brand voice. These need well-designed rubrics.

**Takeaway:** Observability gives you the feedback loop. Log what happened, evaluate where it fails, and use those signals to improve the architecture. The video mentions guardrails, which run online, versus offline evals in its description, but the spoken part only touches on this. For depth it points to Aish's separate evals video.

## Layer 4: Production and ops (14:07–16:38)

**Main idea:** Go back to your starting assumptions and ask what has to change when real users arrive. Think in five dimensions.

1. **Scale**
    - Keep the agent service **stateless**.
    - Store conversation state and memory externally.
    - Run multiple replicas behind a load balancer for horizontal scaling.
2. **Latency**
    - Use the traces from Layer 3 to find the bottleneck.
    - Set an overall latency budget and split it across components.
    - Optimize the slowest stage first (for example, order lookup taking 3–5 seconds).
    - Add timeouts so one slow dependency can't hold up the whole request.
3. **Reliability**
    - Use retries within limits, fallbacks, queues and graceful degradation.
    - If a tool keeps failing, escalate.
    - Queue requests during traffic spikes instead of letting the system fall over.
4. **Freshness**
    - Help-center articles change, so the ingestion pipeline must detect updates, re-parse content, regenerate embeddings and update the index.
    - Otherwise the agent retrieves correctly but from outdated documents.
5. **Security and auditability**
    - Authentication and authorization on every request.
    - Encryption in transit and at rest.
    - Secrets kept out of prompts and code.
    - An audit trail for sensitive actions. You should be able to answer: which customer triggered this, what data the agent accessed, which tools it called, and who approved a risky action.

## Layer 5: Optimization (16:38–19:27)

**Main idea:** Take a base system that already works and improve it based on the patterns and problems you actually see. Aish designed this layer for interviews, because it's where interviewers look for architecture trade-off judgment. She says it separates great candidates from good ones.

**Four optimization dimensions:** latency, cost, quality, and specific failure patterns. In each case, identify the bottleneck first.

- **Latency:**
    - Slow retrieval: use a faster index, fewer candidates, or a lighter reranker.
    - Slow model call: use a smaller model, keeping the same eval bar.
    - Slow tools: remove unnecessary tools, or run independent calls in parallel.
- **Cost:**
    - **Model routing:** send easy requests to smaller models and reserve large models for hard ones.
    - **Prompt caching:** reuse stable prompt parts such as system instructions and tool definitions, for lower charges.
    - **Semantic caching:** serve cached answers to repeated questions without calling the LLM at all.
- **Quality:**
    - Use the evals to find where quality is being lost. It could be the model for one class of requests, or the tool flow.
    - A stronger model is an option only if the model is actually the bottleneck.
- **Specific failure patterns:**
    - If the support scope grows (billing, returns, account security, troubleshooting), one agent may carry too much context and too many tools.
    - Specialist agents behind an orchestrator may then **earn** their complexity.

**Key interview takeaway:** Don't say "multi-agent" as your first answer. Every piece of complexity has to be earned and justified. Someone who understands the base system well can justify when to add it.

## The bigger lesson

- Don't memorize the customer-support architecture. Take the questions from each layer and apply them to a different use case, such as a coding assistant, a research agent, or a document-processing system.
- Every component in your design should trace back to an explicit assumption.
- The overall flow is: scope, then architecture, then observe, then productionize, then optimize.
- The video says the same framework is applied to nine other design problems in Aish's book, with solutions on her GitHub.

I can also save this as a note in your Obsidian vault, or turn one layer into a practice interview question with a worked answer. Say which you'd like.

Source: [2,000+ Hours of Learning Agentic AI System Design in 20 Minutes](https://www.youtube.com/watch?v=Mv7eiQFQQ1E) by Aish Reganti, YouTube, 22 Oct 2026.


## Standing rule (2026-12-24)

Before building any AI agent or AI system, follow this design framework, in order: scope and assumptions, architecture (KARC), observability and evals, production, optimization. Every component must trace back to a written assumption.
