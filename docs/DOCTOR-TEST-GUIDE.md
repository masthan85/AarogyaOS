# Trying AarogyaOS: a guide for testing doctors

Thank you for testing AarogyaOS. In about 30 minutes you will hold a role-played consultation on your phone, watch it turn into a transcript, and check the notes the software suggests. Your feedback decides what gets fixed first.

## Before you start: one rule

**Use invented patients only.** A colleague plays the patient, with a made-up name, age and complaint. Never enter a real patient's name, phone number, reports or voice, and do not record a real consultation. This is a test system: the audio goes to a speech service and the transcript to an AI service, and neither has an agreement in place for real patient data. Every screen of the test app reminds you of this.

## What you need

- An Android phone (an iPhone only if you were sent a TestFlight invitation).
- The install link and your sign-in details, which the AarogyaOS team sends you privately: organisation, email and password.
- A colleague to play the patient, and a quiet room for the first try.

## 1. Install the app

- **From a link**: open it on your phone, download AarogyaOS and allow the install when Android asks. Android may warn that the app is not from the Play Store; that is expected for a test build.
- **From Google Play**: open the tester invitation, accept it, then install AarogyaOS from the Play Store.
- **iPhone**: accept the TestFlight invitation, then install from TestFlight.

## 2. Sign in

Enter the organisation, email and password you were given. If the app asks you to set up two-step sign-in, follow the screen.

## 3. Prepare a test patient

If the team has not already set one up for you:

1. Open **Patients**, choose **Register new patient** and enter invented details.
2. On the patient's page, open **Consent**. Record the patient's agreement to audio recording, speech transcription and AI processing. This is the step a real clinic would do with the patient.
3. Choose **Add to queue**.

## 4. Hold the consultation

1. Open **Queue** and choose **Start consultation** for your test patient.
2. On the **Conversation** tab, leave **Let software suggest notes** switched on and press **Start AI consultation**. Allow the microphone when the phone asks.
3. Talk as you normally would. Try English, Hindi or another language you use with patients, and mix them if that is natural. Include a medicine by name, a dose, an allergy, how long the problem has lasted, and something the patient denies (for example, "no chest pain").
4. Watch the lines appear. Each is labelled with who spoke; tap **Correct this line** if a line is wrong, and note how often you needed to.
5. Press **Stop** when you finish.

## 5. Check what the software suggests

- **Draft EMR** shows the record the software prepared. Each entry quotes the words it came from. **Accept**, **Edit** or **Reject** each one; nothing enters the chart until you accept it.
- **Assist** shows proposals from the conversation, such as an allergy that was mentioned.
- Finish the visit as you would: diagnosis, prescription and **Complete visit** if you like.

Try two or three scenarios: a simple fever, a follow-up for a chronic condition, and something with several medicines.

## 6. Send your feedback

Copy this table into a message or a sheet, one row per scenario. Note the time of anything odd, which helps the team find it.

| Question | Your answer |
|---|---|
| Scenario and languages used | |
| How accurate was the transcript? (1 = unusable, 5 = hardly any errors) | |
| Words it got wrong (especially medicines, doses, numbers) | |
| Were the speakers labelled correctly? | |
| How long after speaking did the text appear? | |
| Were the suggested notes correct? Anything missed? | |
| Anything it suggested that you would never accept? | |
| Would you use this in a real consultation? What would stop you? | |
| Anything confusing on screen, or slower than paper | |
| Time of anything that went wrong, and what you saw | |

## If something goes wrong

| What you see | What to do |
|---|---|
| "Cannot reach the server" | Check your internet connection and try again. If it persists, tell the team the time it happened |
| "Consent needed before recording" | Record the three consents on the patient's **Consent** page |
| Recording starts but no text appears | Check the microphone permission for AarogyaOS in the phone's settings, then tell the team |
| A phone call or locking the screen stopped the recording | Expected: recording pauses so nothing is recorded in the background. Press **Resume** |
| No suggestions appear | Check that **Let software suggest notes** was on and the patient gave consent to AI processing |
