<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/leap-ai/leap-voice-over/main/artwork/mobile-dark.webp">
  <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/leap-ai/leap-voice-over/main/artwork/mobile.webp">
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/leap-ai/leap-voice-over/main/artwork/desktop-dark.webp">
  <img src="https://raw.githubusercontent.com/leap-ai/leap-voice-over/main/artwork/desktop.webp" width="100%" alt="Text to speech. Estimate the cost of your script before making a recording.">
</picture>

# Text to speech with Python and the Leap API

[Listen to the voices on Leap](https://www.tryleap.ai/recipes/voice-over?utm_source=github&utm_medium=referral&utm_campaign=leap_examples&utm_content=leap-voice-over_gallery) or estimate a script locally. Pick a voice, confirm a quote and save the MP3. [TypeScript](#typescript) and [curl](#curl) also show how to check prices without a key.

[Use this template](https://github.com/leap-ai/leap-voice-over/generate) · [Voice-over guide](https://www.tryleap.ai/docs/examples/speech-and-music?utm_source=github&utm_medium=referral&utm_campaign=leap_examples&utm_content=leap-voice-over_docs) · [Voice-over samples](https://www.tryleap.ai/recipes/voice-over?utm_source=github&utm_medium=referral&utm_campaign=leap_examples&utm_content=leap-voice-over_product) · [Get an API key](https://app.tryleap.ai/go/api?utm_source=github&utm_medium=referral&utm_campaign=leap_examples&utm_content=leap-voice-over_readme)

**Estimate the cost for free with Python 3.11 or later.** The script reads public prices online. Your text stays on your computer. [Make a recording](#make-a-recording-in-python) with a workspace key. Review the free quote before you spend credit.

```sh
git clone https://github.com/leap-ai/leap-voice-over.git
cd leap-voice-over && python3 voice.py example.txt
```

The CLI reads the [public voice-over catalog entry](https://api.tryleap.ai/v1/public/models/leap/voice-over@1). It counts characters locally after trimming whitespace at both ends. Only the model lookup goes over the network.

```text
Voices: Jasper, Iris, Grant
93 characters. Estimated cost $0.00465.
Script stayed local. No credits used.
```

This sample uses the rate at publication. Voices and prices can change. The [workspace quote](https://www.tryleap.ai/docs/pricing) is the amount to review before a run. An estimate can differ for Unicode text.

### TypeScript

Run [estimate.mts](estimate.mts) with Node.js 24.2 or newer. It uses integer arithmetic to preserve fractions of a cent.

```sh
node estimate.mts example.txt
```

### curl

Read the same per-character price and voice choices with curl and jq.

```sh
curl -fsS https://api.tryleap.ai/v1/public/models/leap/voice-over@1 \
  | jq '{rate: .pricing.usd, unit: .pricing.unit, voices: [.input_schema.properties.voice.oneOf[].const]}'
```

## Make a recording in Python

1. Put a UTF-8 script in the ignored `scripts/` directory. Use text you have permission to share. The current preset accepts up to 4,000 characters.
2. [Create a workspace key](https://app.tryleap.ai/go/api?utm_source=github&utm_medium=referral&utm_campaign=leap_examples&utm_content=leap-voice-over_setup). New keys include both `generations:read` and `generations:write`. The same key can check a quote and start a paid recording. Keep the key out of source files, logs and command history.
3. Set `LEAP_API_KEY` in the environment through your secret manager or a hidden prompt. In Bash, use `read -rs -p "Leap API key: " LEAP_API_KEY` followed by `export LEAP_API_KEY`. The CLI does not read a dotenv file.

**Free quote.** This sends your text and voice choice to Leap. It does not create a recording.

```sh
python3 voice.py example.txt --voice Iris --quote
```

**Paid generation.** The CLI asks you to type `GENERATE`. It checks the price again and stops if it changed. A quote does not lock the price. A successful run uses paid credit.

```sh
python3 voice.py example.txt --voice Iris --generate --out narration.mp3
```

The CLI prints a generation ID, polls the [generation endpoint](https://www.tryleap.ai/docs/generations) and downloads the result without forwarding the key. It never overwrites a file. Unset the key after use with `unset LEAP_API_KEY`.

### Recover a recording

If you lose the connection after submission, check your runs in Leap. Starting again with `--generate` creates a new request and can spend credit again. Stopping this program does not cancel a run.

To fetch the existing run, set the key again if needed and replace `GENERATION_ID` below with the ID printed by the CLI or shown in Leap.

```sh
python3 voice.py --resume GENERATION_ID --out recovered.mp3
```

Resume only reads an existing run. If a download fails, check the result in Leap. The example expects an MP3 of at most 32 MB from Leap's signed file endpoint.

## Test offline

```sh
python3 -m unittest -v
node --test estimate.test.mts
```

The tests simulate quotes, a price change, a lost response, polling, saving and recovery. They make no requests and create no actual speech. The live generation path requires a funded workspace.

The header is a Leap brand illustration. The MIT license applies to the code.

[More Leap examples](https://github.com/leap-ai) · [MIT license](LICENSE)

[AI voice generator](https://www.tryleap.ai/tools/ai-voice-generator) · [All eight GitHub examples](https://www.tryleap.ai/docs/examples/github?utm_source=github&utm_medium=referral&utm_campaign=leap_examples&utm_content=leap-voice-over_examples) · [Leap API and MCP](https://www.tryleap.ai/developers?utm_source=github&utm_medium=referral&utm_campaign=leap_examples&utm_content=leap-voice-over_developers)
