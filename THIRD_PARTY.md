# Third-party work

Nothing below is included in this repository. The build or `scripts/fetch_models.py` downloads it from its own source. Check the terms yourself before using it for anything beyond trying the demo.

| Part | Used for | License named by its source |
|---|---|---|
| [FluidAudio](https://github.com/FluidInference/FluidAudio) (commit `7e73ea3`) | Running the speech and voice models with Core ML | Apache-2.0. It brings parts of its own; see its `ThirdPartyLicenses` folder |
| [Parakeet Realtime EOU 120M](https://huggingface.co/nvidia/parakeet_realtime_eou_120m-v1), [Core ML version](https://huggingface.co/FluidInference/parakeet-realtime-eou-120m-coreml) | Streaming speech to text | [NVIDIA Open Model License](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/) |
| WeSpeaker ResNet34, [Core ML version](https://huggingface.co/FluidInference/speaker-diarization-coreml) | Voiceprints | CC BY 4.0; the page's `NOTICE.md` has the attribution |
| [Qwen3.5-4B](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF), 4-bit GGUF by Unsloth | Suggested lines, notes, summary | Apache-2.0 |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | Running the language model | MIT |

The demo call is made on your own Mac with Apple's built-in voices. Its sound is not included here.
