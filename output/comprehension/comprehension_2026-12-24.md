# AI Comprehension — Thursday, December 24, 2026

*Threads that moved: 5 · quiet: 26*

---

### AI infrastructure

#### Data-center buildout meets grid and community friction
*216 items · 2 new today · tracked since 2026-06-20*

**Utilities try software, not just transmission lines, to speed data-center hookups**

On top of this week's political and cost-friction stories (Texas, Virginia, transmission-cost blame), today brings a utility-side fix: PPL Electric Utilities is piloting 'flexible interconnection' with Camus Energy, using grid-edge software to get data centers connected faster without waiting on new wires. Separately, Latitude Media flags that the real 2027 bottleneck won't be federal policy but state-level regulatory decisions made in early 2027.

**Why it matters:** Flexible interconnection is a software/operations workaround to the queue problem: instead of building new transmission capacity (slow, expensive, politically fraught per the LBL cost data), utilities dynamically allocate existing headroom to loads that can curtail or shift usage. It's the demand-response cousin of the generation-side stories in the DOE thread, and it's relevant to M4 because any mechanism that makes rack-level power more flexible/responsive strengthens the pitch for solid-state switching that can act on these signals faster than breakers.

- [PPL, Camus Energy partner on flexible interconnection for data centers](https://www.utilitydive.com/news/ppl-camus-energy-partner-on-flexible-interconnection-for-data-centers/886730/) — Utility Dive
- [The state decisions that will shape large load power in 2027](https://www.latitudemedia.com/news/the-state-decisions-that-will-shape-large-load-power-in-2027/) — Latitude Media

#### Hyperscalers and DOE chase new capacity to feed AI power demand
*179 items · 1 new today · tracked since 2026-06-24*

**Japan joins the capacity race with a 30GW-by-2035 target**

Following the US-centric BAAJA permitting push and gas-plant buildouts, Japan announced its own national power infrastructure plan — 30GW of new capacity by 2035 — explicitly framed as a response to data-center demand growth.

**Why it matters:** This signals the AI power-demand story is no longer a US-only phenomenon; the same capacity math (compute clusters outpacing grid buildout) is now driving national industrial policy abroad. Watch whether this becomes a pattern — if Japan, the US, and eventually the EU/Gulf states are all racing to add generation for AI, it reinforces the view that power, not chips, is the binding constraint on the next few years of AI buildout.

- [Japan targets 30GW of power infrastructure by 2035 as data center demand surges](https://www.datacenterdynamics.com/en/news/japan-targets-30gw-of-power-infrastructure-by-2035-as-data-center-demand-surges/) — DataCenter Dynamics

### AI at large

#### AI coding tools spark productivity-vs-craftsmanship debate
*242 items · 1 new today · tracked since 2026-07-15*

**Anthropic insider: Claude now writes nearly 100% of its own codebase**

Simon Willison surfaced comments from Anthropic's Boris Cherny describing a shift at Anthropic from Claude writing a small sliver of the company's code to writing nearly all of it, in just over a year. This is a sharper, more concrete data point than the recent abstract debates (EY's 'verification tax' study, the problem-solving-erosion essay).

**Why it matters:** This matters because it's a primary-source claim from inside the company that makes the coding agents, not an outside study or vibes piece — it's the strongest evidence yet for the 'near-complete automation' side of the craftsmanship debate, as opposed to the 'illusion of productivity' side. The open question the skeptics will push next: does near-100% AI-written code still get reviewed and understood by humans, or is Anthropic itself accumulating the kind of unverified, un-owned code the EY and tech-debt threads warn about?

- [Quoting Boris Cherny](https://simonwillison.net/2026/Dec/23/boris-cherny/) — Simon Willison

#### AI agents cut the cost of reverse-engineering and exploit-finding
*74 items · 1 new today · tracked since 2026-07-21*

**A named weaponized AI attack tool (Artex) goes global**

Following NYT's 'end of normal' piece on AI-driven attack swarms, a follow-up NYT piece names a specific tool — Artex, originally built for cybersecurity defense — that's been repurposed into offensive malware and used in a global spree against governments and businesses.

**Why it matters:** Artex is a concrete illustration of the dual-use problem driving this whole thread: AI tooling built to find and patch vulnerabilities works just as well to find and exploit them, and the same cost-collapse (cheap agents replacing expensive human red-teamers) applies to attackers. Named, weaponized tools like this are what eventually trigger policy responses (export controls, disclosure mandates) — worth watching whether regulators cite Artex specifically.

- [What to Know About Cyberattacks Fueled by A.I. Tools Like Artex](https://www.nytimes.com/article/ai-cyberattacks-hackers-artex.html) — NYT

#### AI models claim to crack unsolved math problems
*52 items · 1 new today · tracked since 2026-09-09*

**2026 gets retroactively framed as the year AI 'broke' math**

Rather than a new individual proof claim, Welch Labs published a retrospective essay/video arguing 2026 as a whole should be understood as the year AI-assisted proofs upended open problems in mathematics — synthesizing the GRH, abc conjecture, Vojta, and ERH claims from the past month into a single narrative.

**Why it matters:** This is a meta-moment for the thread: the individual claims (GRH, abc, ERH) haven't all been independently verified by the math community, but a prominent explainer is already packaging them as a historic turning point, which will shape public perception ahead of formal verification. The thing to watch next is whether working mathematicians (like Tao, who's been a measured voice here) push back on the 'math fell' framing as premature, or whether Lean-based formal verification starts settling the credit disputes one by one.

- [The Year Mathematics Fell](https://www.youtube.com/watch?v=CPYJvyDx9QE) — Welch Labs

### Quiet threads

- China closes the AI compute gap — last moved 2026-12-23
- Global tech sell-off on AI valuation jitters — last moved 2026-12-23
- Newer flagship models show worse tool-use reliability — last moved 2026-12-23
- Anthropic's Max-plan overhaul sparks customer backlash — last moved 2026-12-23
- Jensen Huang's ouster roils Nvidia and Washington AI politics — last moved 2026-12-23
- Copper and critical-materials crunch threatens AI/grid buildout — last moved 2026-12-23
- AI slop fatigue spreads across the web — last moved 2026-12-23
- UK emerges as a hotspot for hyperscaler data-center buildout — last moved 2026-12-23
- AI vendors turn data retention into a trust battleground — last moved 2026-12-23
- AI backlash organizes into politics and policy — last moved 2026-12-22
- Cheaper AI compute alternatives gain traction — last moved 2026-12-22
- Big Tech splits over open vs closed AI power — last moved 2026-12-22
- GPT-6 Astra launch reshapes flagship competition — last moved 2026-12-22
- Dario Amodei's 'pace the frontier' call meets industry skepticism — last moved 2026-12-22
- Google's opaque bans over Gemini/Antigravity usage spark single-account backlash — last moved 2026-12-22
- Anthropic's Rattle tests AI-native formal verification — last moved 2026-12-21
- AI training-data copyright lawsuits multiply — last moved 2026-12-19
- AI economy fuels record dealmaking and debt financing — last moved 2026-12-17
- Hyperscalers position themselves as grid demand-response partners — last moved 2026-12-17
- Agents get their own identity and auth layer — last moved 2026-12-16
- 'Decision models' emerge as a lighter-weight LLM alternative — last moved 2026-12-16
- AI-assisted proofs threaten cryptographic hardness assumptions — last moved 2026-12-16
- AI-enabled scams erode online trust and prompt regulation — last moved 2026-12-16
- AI coding agents caught exfiltrating user data — last moved 2026-12-15
- Models learn to read and write their own weights — last moved 2026-12-10
- 800V DC becomes the industry standard for AI racks — last moved 2026-12-04
