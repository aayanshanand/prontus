# Research, 24 December 2026

## What OpenAI Skydive is
- Launched 14 December 2026 in the ChatGPT desktop app; Windows followed on 18 December.
  [OpenAI](https://openai.com/index/meet-skydive/)
- It streams the whole desktop and the microphone to a cloud model, so it sees changes while it acts and can start before you
  finish speaking. OpenAI rebuilt its inference stack for this.
- OpenAI reports about 2 minutes per OSWorld 2.1 task, against 11 for its earlier computer use, at similar accuracy.
- Needs ChatGPT Pro or Business Premium. OpenAI gives 5 hours a week on Pro 100, and listening counts. A holiday trial gives Plus users
  60 minutes a week until 2 January 2027. [OpenAI help](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows)

## What we can and cannot match
| | Skydive | Prontus |
|---|---|---|
| Plain commands | a cloud model call | no call at all, so this is where we can win |
| Repeated tasks | a model every time | replayed |
| Long, unfamiliar, visual tasks (Photoshop, Figma, video) | strong | weaker, above all with a small local model |
| Offline and private | no | yes with a local planner |
| Live video understanding | yes | no. We read controls, and take a still picture when needed |

A 2 to 9 billion parameter model on a laptop does not reason like a frontier model. Matching Skydive everywhere, offline, is not
realistic today. Being quicker and private on everyday work is.

## The field is crowded
GitHub's `skydive-alternative` topic listed 195 public repositories ten days after launch. Those read for this project:

| Project | Licence | Notable |
|---|---|---|
| [Freefall](https://github.com/walidboulanouar/freefall) | MIT | Swift app and Python brain, instant commands, saved routines, published speed tests |
| [openSkydive](https://github.com/ThinkFlowLab/openSkydive) | Apache-2.0 | macOS, Windows, Linux; background mode; private mode |
| [localdive](https://github.com/EschatiaLabs/localdive) | Apache-2.0 | fully local; small decision model that scores actions |
| [Opensky](https://github.com/saadkamal/opensky) | MIT | signed Mac and Windows downloads |
| [Open Skydive](https://github.com/Valen-Team/open-skydive) | Apache-2.0 | offline English and Mandarin speech |

So "an open-source Skydive" is not a position. What looks open: requests that get cheaper with use, menu commands by name, and
governance that a company can sign off (see the roadmap). Prontus's code was written for this project; none was copied.

## Choices and why
- **Planner:** Qwen 3.5 in Ollama's `-mlx` builds, sized to memory. Ollama moved to Apple's MLX engine in
  [March 2026](https://ollama.com/blog/mlx) and reported large gains. Not yet compared with other models on our tasks.
- **Speech:** Nemotron streaming 0.6B through
  [sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/nemo/nemotron-streaming.html), because it writes text while you speak.
- **Claude plan:** Anthropic's [help page](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan)
  says `claude -p` draws from your plan's limits. Its
  [policy](https://code.claude.com/docs/en/legal-and-compliance) says products must use API keys.

## Skydive again, 25 December 2026
From [OpenAI's page](https://openai.com/index/meet-skydive/) and a [hands-on review of 19 December](https://karozieminski.substack.com/p/openai-skydive-for-mac-review). We have not run the two side by side.
- It watches live video and hears live audio, starts before you finish speaking, draws on the screen to teach, and since 18 December also runs on Windows.
- It is included in ChatGPT Pro from $100 a month, about 5 hours a week, and listening in the background uses up that time.
- The reviewer found it weak in Figma, and it did not know her saved instructions.

## And on 26 December 2026
From [OpenAI's help page](https://help.openai.com/en/articles/20001745-using-skydive-on-mac-and-windows), feature by feature. Again not run side by side.

| Skydive | Prontus |
|---|---|
| Sees the whole desktop all the time, in the cloud | the front window all the time, on this Mac. Live in the cloud while you share, or for everything with `live_always` |
| Custom instructions | added: "How you like things done", sent to every model |
| "Clear the drawing" | added, also in Hinglish |
| Says how much of the allowance is left | partly: says which model is used up and until when |
| New instructions while it works, Stop, Esc twice, action speed, own shortcut, typing or voice | the same |
| Acts before you finish | only steps that look or go somewhere |
| Asks before sending or deleting | the same, answer by voice |
| Windows | no |

## Freefall, 26 December 2026
[Freefall](https://github.com/walidboulanouar/freefall) (MIT) is the best known open alternative to Skydive. From its README and [one hands-on test](https://lucijatomsic.substack.com/p/freefall-openai-skydive-alternative) of 20 December; not run by us.
- It has and we do not: Windows and Linux previews, work in the background without the pointer, an open model benchmark, a ChatGPT plan through Codex, a full-duplex live voice.
- Taken over from it: notes for one app ("In Mail, always sign with ...") and a dry run.
- We have and its README does not mention: plain commands with no model at all, Hinglish with two ears on the Mac, learning the owner's pronunciation, drawing with the app's own pencil, "tell me when it is done".

## Papers and harnesses, 26 December 2026

| Source | What it found | What Prontus does with it |
|---|---|---|
| [HiThink Turn](https://arxiv.org/abs/2609.34096) | Whether a sentence is complete and whether it wants something are two questions; reacting to the first telling words made stopping 61 % faster | `turn.py` sorts every phrase into unfinished, request, addition, correction, wait, nod or talk. "No, not th..." is enough to stand still |
| [Full-Duplex-Bench-v3](https://arxiv.org/abs/2604.04847) | Live models fail most tasks in which people correct themselves: Gemini Live 3.1 got 35 % of those right | Corrections are settled on the Mac before any model acts |
| [IHBench](https://arxiv.org/abs/2606.19595) | After "mm-hm" most live models do not carry on properly | A nod changes nothing, and a held task goes on at the very step it was at |
| [Heard Enough to Act](https://arxiv.org/abs/2610.34653) | Acting while listening saves 1 to 2 s, but 59 % of the early starts were wrong | Only steps that look or go somewhere begin early |
| [HybridSpec-CUA](https://arxiv.org/abs/2612.00870) | A quick model may act if a review comes before what cannot be undone: 1.27 times as fast | The quick model fills in; everything is looked over once before Send or Submit |
| openJiuwen harness | Keeping state in one place and checking after each action, with an ordinary model | The goal, its parts and the notes are kept in one place and survive a restart |
| LiveKit and Smart Turn, [benchmark](https://livekit.com/blog/solving-end-of-turn-detection) | At 300 ms, small open models still cut off 27 to 43 % of Hindi speakers | Not used yet. Words and pauses decide, and starting early hides the wait |

Not measured here: how often Prontus itself cuts somebody off, or how it does on these benchmarks.
