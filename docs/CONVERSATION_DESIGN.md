# GeoRadio: Conversation Design

## Principles

1. **Ears only.** Never say "look", "tap" or "see the screen".
2. **Short.** Alerts take at most 12 s and answers 1–2 sentences.
3. **Yes/no over open questions.** It's easier to answer with a helmet on.
4. **Speak the user's mix.** If they say "office kitna door hai", the reply is "Office abhi 8 kilometre hai, around 25 minutes."
5. **Interruptible.** A tap on the intercom button always stops the host and listens.
6. **Quiet when it matters.** At over 30 km/h, talk only for P0/P1. Spots wait until the user is crawling or stopped.

## Sample ride (Bengaluru, Hinglish user, 8:55 am)

```
[BT connects]  🔔  "Good morning! Office jaa rahe ho? Abhi 34 minute lag rahe hain. Music chalu karta hoon."
[music]
[jam ahead, P0, music ducks]
  "Aage 600 metre slow traffic hai, Silk Board ke paas. Clear hone mein kareeb 12 minute.
   Service road se jaaoge to 5 minute bachenge. Switch karein?"
User: "Haan."
  "Done. 200 metre baad left lo, service road pe."
[crawling, jam block 10 min]
  "Quick local update: HSR Layout mein aaj BBMP water supply 2 baje tak band rahega…" (30 s)
[music]
  "Ek baat, 300 metre aage Rameshwaram Cafe hai, 4.6 rating. Dosa lena hai?"
User: "Nahi, skip."
  "Okay."   (signal: POI food morning = slight negative)
User: [tap] "Kuch tech news sunao."
  "Sure. Aaj ki tech news…"
User: [tap] "Office kab tak pahunchunga?"
  "9:31 tak, kareeb 22 minute."
  "Traffic clear ho raha hai, ab smooth hai."   (end of block)
```

## Kannada snippet

```
"ಮುಂದೆ 600 ಮೀಟರ್ ನಿಧಾನ ಟ್ರಾಫಿಕ್ ಇದೆ. ಸುಮಾರು 12 ನಿಮಿಷ ಆಗುತ್ತೆ. ಸರ್ವಿಸ್ ರೋಡ್‌ನಲ್ಲಿ ಹೋದ್ರೆ 5 ನಿಮಿಷ ಉಳಿಯುತ್ತೆ. ಬದಲಾಯಿಸೋಣವಾ?"
User: "ಹೌದು" / "ಬೇಡ"
```

## Tamil snippet

```
"முன்னால 600 மீட்டர் ட்ராஃபிக் மெதுவா இருக்கு. சுமார் 12 நிமிஷம் ஆகும். சர்வீஸ் ரோடு வழியா போனா 5 நிமிஷம் மிச்சம். மாத்தலாமா?"
User: "சரி" / "வேண்டாம்"
```

## Fast-path intents (no LLM needed, about 300 ms)

| Intent | Examples (hi / kn / ta / en) |
|---|---|
| yes | haan, ha, theek hai, chalo · haudu, sari · aamaa, sari · yes, okay, sure |
| no | nahi, mat · beda, illa · vendaam, illa · no, nope |
| skip | skip, aage, next, agla · mundina · aduthathu |
| stop talking | sirf music, chup · bari music · music mattum · just music |
| louder/quieter | awaaz badhao/kam karo · … |

Anything else goes to the LLM with tools.

## Failure handling

- Bad STT confidence → "Sorry, phir se bolna?" (at most once, then "Koi baat nahi" and resume).
- No network → one line, then buffered audio continues.
- Tool error → a graceful fallback ("Petrol pump abhi nahi mil raha, thodi der mein try karta hoon").
