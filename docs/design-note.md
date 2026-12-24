# Margaret voice prototype: design note

Live demo: <https://grannybot-ai.vercel.app> | Code: <https://github.com/shaithereal/margaret-voice-prototype>

## Design choices

- **The AI speaks; code decides.** An AI model writes Margaret's words and labels each student message from a fixed list. Plain Python turns the labels into trust and agitation, and controls consent, safety stops and scores, so those rules can be read and tested.
- **Manner changes her behaviour.** Listening and offering choice build trust. Rushing or ignoring her refusal raises agitation. Each mood gives the model different instructions, and a short line of body language, such as folding her arms, shows how she feels. If she becomes too upset, the scene pauses.
- **Consent can't be forced.** She can agree only when trust is high, agitation is low and the student has asked. Pressure withdraws it. Agreeing to a shower earns no marks.
- **Memory.** She receives the recent conversation, plus the student's name and promises.
- **Student distress comes first.** Clear phrases stop the role-play before the AI is called. Subtler messages get two AI checks, so ordinary nerves don't end the scene. The student is directed to a trainer.
- **A voice that fits her.** A blended British voice is made on the laptop, then lowered and given a slight tremor, breath and occasional hesitations. Shakiness and pace follow her mood. A clear yes or no is never stammered, and the trainer message uses a steady voice.
- **Reflection, then honest feedback.** Students are asked what they would do differently before they see any scores. Scores and quotes come from the student's actual words. The AI only words the comment.
- **Prompted, not fine-tuned.** Prompt changes could be tested in minutes and met the brief. Thinking mode is off because it made replies too slow for speech.
- **Local AI, with Groq as an option.** Qwen3.5 4B runs on my laptop through Ollama. If a Groq key is set, Groq's larger Qwen3.8 27B answers first and the local model is the automatic backup.
- **Online demo.** Vercel serves the page and an ngrok tunnel passes messages to my laptop. Requests are limited so one visitor can't block the others.
- **Privacy.** The app keeps conversations in memory only. In the online demo, messages pass through Vercel and ngrok, and go to Groq if it is on. Margaret is fictional and no real data is used.

## Limitations

- A small model sometimes invents a detail or mislabels a message. In my own check the local model labelled 49 of 50 test messages as expected. That is a small set, not a clinical validation, and Groq has not had this check.
- Distress detection can miss someone. It supports a trainer and does not replace one.
- It judges words only, not the student's tone of voice, pace or body language.
- Voice input depends on the browser, may struggle with accents or noise, and may send audio to the browser maker. Margaret's voice is still a computer voice, and its ageing has not been judged by listeners or care staff.
- The scoring rules have not been reviewed by care professionals. English only. It runs on one computer, so the online demo stops when my laptop is off.

## Cost per session

| Item | Measured or estimated |
|---|---|
| AI and speech fees | None with the local model. Groq's free use is limited, so the local model takes over |
| Usage for a 10-turn session | About 12,500 tokens in and 450 out, over 21 model calls (measured) |
| GPU time | About 15 seconds at roughly 49 W (measured) |
| Electricity | Under ₹0.10, assuming a 5-minute session, a 100 W laptop and ₹8 per unit (estimate) |

This leaves out the computer itself. Running the model on a hosted server would add server or API costs.

## Next steps

1. Have care trainers review the scoring, the distress wording and sample conversations.
2. Test with students who have different accents, and add speech recognition that runs locally.
3. Use a warmer, more natural voice, and consider pace and tone.
4. Add more residents and situations that trainers can edit.
5. Consider fine-tuning only if trainer-reviewed examples show that prompting falls short.

In the demo video, the narrator is an AI voice from ElevenLabs. Margaret's voice is the app's own.
