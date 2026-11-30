# Patched copy of app/asr_models/faster_whisper_engine.py from
# onerahmet/openai-whisper-asr-webservice v2.0.0, bind-mounted over the stock
# file by r720-omv/mediarr/compose.yaml.
#
# Bazarr's whisperai provider only ever sends task/language/output/encode, and
# not every transcription default has an env in v2. Stock settings invented
# dialogue over music-only stretches and drifted cue timings by seconds. VAD is
# ASR_VAD_FILTER=true in the compose file; the rest lives here. Local changes
# are marked "PATCH":
# 1. word_timestamps=True (cue start/end snapped to spoken words) and
#    hallucination_silence_threshold=2.0 (skip text invented over >2s of
#    silence) on every request.
#    condition_on_previous_text is deliberately left at its default (True).
#    Forcing it False (2026-09-13, 009-1 S01) stopped Whisper carrying
#    punctuation/case between windows: 30-44% of cues came out as lowercase,
#    unpunctuated 10s run-ons mixing speakers.
# 2. WhisperModel.find_alignment is replaced with faster-whisper 1.2.1's own
#    implementation plus the empty-alignment guard from upstream PR #1460
#    (https://github.com/SYSTRAN/faster-whisper/pull/1460, merged 2026-10-05,
#    unreleased). Without it, word_timestamps 500s on some episodes with
#    "IndexError: boolean index did not match indexed array" at
#    time_indices[jumps]. Remove once the image ships a release containing it.
# 3. Long segments are split into word-timed sub-cues: a passage Whisper leaves
#    unpunctuated is otherwise a 10s wall of text. Cues break after sentence
#    punctuation, on a >=1s pause between words, or before 84 chars / 7s.
# 4. words are dropped from the segments after splitting, unless the request
#    asked for them. v2.0.0's app/results.py puts a space before every word
#    that does not start with one and its SRT writer rebuilds the cue text from
#    words, giving "well -known", "9 -1 -1", "$1 ,000 .50", "Biało -czerwona".
#    Without words the writer uses the segment text, which is correct.
# 5. A punctuated initial_prompt is used when the request has none, ONLY for
#    long audio with English output. With condition_on_previous_text on,
#    Whisper keeps whatever style the first window has: 009-1 S01E06 came out
#    20% unpunctuated on one run and 100% lowercase with no punctuation on the
#    next, same settings.
#    Not for short audio or other languages (measured 2026-11-29): on a 10s
#    Polish clip an English or Polish prompt was written INSTEAD of the speech
#    ("Dzień dobry." / "Zaczynajmy."), i.e. a lost voice note, and a Polish
#    prompt took a 15min episode from 5-6% to 17% unpunctuated cues. Callers
#    that send no language (ZeroClaw, Open WebUI) therefore get no prompt.
# 6. The same prompt is put back on a window that has no context because the
#    previous one was decoded at a high fallback temperature. faster-whisper
#    then drops ALL context, the prompt included, and one unprimed window can
#    turn the rest of the episode lowercase and unpunctuated (009-1 S01E07 at
#    4:58: 1 of 5 kept runs, 85% of cues). Tried instead, same episode:
#    ASR_PROMPT_RESET_ON_TEMPERATURE=0.3 (more resets, still collapsed), 1.0
#    (no resets, hallucination loop in 1 of 6), hotwords on every window
#    (stable punctuation but invented lines).
#
# Tied to v2.0.0 (faster-whisper 1.2.1). On an image bump, re-diff this file
# and find_alignment before deploying.

import logging
from dataclasses import replace
from typing import Union

import faster_whisper.transcribe as _fw_transcribe
import numpy as np
from faster_whisper import BatchedInferencePipeline, WhisperModel
from faster_whisper.vad import VadOptions

from app.asr_models.asr_model import ASRModel
from app.config import CONFIG

logger = logging.getLogger(__name__)


# PATCH 2: faster-whisper 1.2.1 find_alignment + PR #1460 guard (see header).
def _find_alignment_guarded(
    self,
    tokenizer,
    text_tokens,
    encoder_output,
    num_frames,
    median_filter_width=7,
):
    if len(text_tokens) == 0:
        return []

    results = self.model.align(
        encoder_output,
        tokenizer.sot_sequence,
        text_tokens,
        num_frames,
        median_filter_width=median_filter_width,
    )
    return_list = []
    for result, text_token in zip(results, text_tokens):
        text_token_probs = result.text_token_probs
        alignments = result.alignments
        if len(alignments) == 0:
            # PATCH (upstream PR #1460): align() can return no alignment for a
            # tiny window; give that segment no word timestamps instead of
            # crashing on time_indices[jumps].
            return_list.append([])
            continue
        text_indices = np.array([pair[0] for pair in alignments])
        time_indices = np.array([pair[1] for pair in alignments])

        words, word_tokens = tokenizer.split_to_word_tokens(
            text_token + [tokenizer.eot]
        )
        if len(word_tokens) <= 1:
            # return on eot only
            # >>> np.pad([], (1, 0))
            # array([0.])
            # This results in crashes when we lookup jump_times with float, like
            # IndexError: arrays used as indices must be of integer (or boolean) type
            return_list.append([])
            continue
        word_boundaries = np.pad(
            np.cumsum([len(t) for t in word_tokens[:-1]]), (1, 0)
        )
        if len(word_boundaries) <= 1:
            return_list.append([])
            continue

        jumps = np.pad(np.diff(text_indices), (1, 0), constant_values=1).astype(
            bool
        )
        jump_times = time_indices[jumps] / self.tokens_per_second
        start_times = jump_times[word_boundaries[:-1]]
        end_times = jump_times[word_boundaries[1:]]
        word_probabilities = [
            np.mean(text_token_probs[i:j])
            for i, j in zip(word_boundaries[:-1], word_boundaries[1:])
        ]

        return_list.append(
            [
                dict(
                    word=word,
                    tokens=tokens,
                    start=start,
                    end=end,
                    probability=probability,
                )
                for word, tokens, start, end, probability in zip(
                    words, word_tokens, start_times, end_times, word_probabilities
                )
            ]
        )
    return return_list


_fw_transcribe.WhisperModel.find_alignment = _find_alignment_guarded


# PATCH 5: primes Whisper's first window with normal sentence punctuation.
DEFAULT_INITIAL_PROMPT = "Hello. Welcome back, everyone! Let's begin."
PROMPT_MIN_SECONDS = 120

# PATCH 6: re-prime windows left without context by a temperature reset. The
# model runs one request at a time (model_lock), so an attribute is safe.
_get_prompt = WhisperModel.get_prompt


def _get_prompt_reprimed(self, tokenizer, previous_tokens, *args, **kwargs):
    text = getattr(self, "reprime_prompt", None)
    if not previous_tokens and text:
        previous_tokens = tokenizer.encode(" " + text.strip())
    return _get_prompt(self, tokenizer, previous_tokens, *args, **kwargs)


WhisperModel.get_prompt = _get_prompt_reprimed

# PATCH 3: readable-subtitle limits: two 42-char lines, ~7s on screen, break on a real pause.
CUE_MAX_CHARS = 84
CUE_MAX_SECONDS = 7.0
CUE_PAUSE_SECONDS = 1.0
CUE_MIN_CHARS_AT_SENTENCE_END = 15


def _split_segment(seg):
    """Split one segment that is too long to read into word-timed sub-cues (see header)."""
    words = [w for w in (seg.words or []) if w.word.strip()]
    text = seg.text.strip()
    if not words or (len(text) <= CUE_MAX_CHARS and seg.end - seg.start <= CUE_MAX_SECONDS):
        return [seg]
    chunks, cur = [], []
    for w in words:
        if cur:
            cur_text = "".join(x.word for x in cur).strip()
            too_long = len(cur_text + w.word) > CUE_MAX_CHARS
            too_slow = w.end - cur[0].start > CUE_MAX_SECONDS
            paused = w.start - cur[-1].end >= CUE_PAUSE_SECONDS
            sentence_end = cur_text[-1:] in ".!?…" and len(cur_text) >= CUE_MIN_CHARS_AT_SENTENCE_END
            if too_long or too_slow or paused or sentence_end:
                chunks.append(cur)
                cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return [
        replace(
            seg,
            start=chunk[0].start,
            end=max(chunk[-1].end, chunk[0].start + 0.3),
            text="".join(x.word for x in chunk).strip(),
            tokens=[],
            words=chunk,
        )
        for chunk in chunks
    ]


def _readable_cues(segments, keep_words):
    """Yield split, renumbered segments; words only if requested (PATCH 3 and 4).

    A generator, so /v1 streaming still delivers each segment as it is decoded.
    """
    number = 0
    for seg in segments:
        for cue in _split_segment(seg):
            number += 1
            yield replace(cue, id=number, words=cue.words if keep_words else None)


class FasterWhisperASR(ASRModel):

    def _load_model(self):
        return WhisperModel(
            model_size_or_path=CONFIG.MODEL_NAME,
            device=CONFIG.DEVICE,
            compute_type=CONFIG.MODEL_QUANTIZATION,
            download_root=CONFIG.MODEL_PATH,
            cpu_threads=CONFIG.CPU_THREADS or 0,
        )

    def _transcribe(
            self,
            audio,
            task: Union[str, None],
            language: Union[str, None],
            initial_prompt: Union[str, None],
            vad_filter: Union[bool, None],
            word_timestamps: Union[bool, None],
            options: Union[dict, None],
    ):
        options_dict = {"task": task}
        if language:
            options_dict["language"] = language
        # PATCH 5: translate always outputs English.
        english_output = task == "translate" or language == "en"
        if not initial_prompt and english_output and len(audio) >= PROMPT_MIN_SECONDS * CONFIG.SAMPLE_RATE:
            initial_prompt = DEFAULT_INITIAL_PROMPT
            # PATCH 6: only for our own prompt, never a caller's.
            self.model.reprime_prompt = DEFAULT_INITIAL_PROMPT
        else:
            self.model.reprime_prompt = None
        if initial_prompt:
            options_dict["initial_prompt"] = initial_prompt
        if vad_filter:
            options_dict["vad_filter"] = True
        # PATCH 1: forced, Bazarr cannot request these.
        options_dict["word_timestamps"] = True
        options_dict["hallucination_silence_threshold"] = 2.0
        if options.get("temperature") is not None:
            options_dict["temperature"] = options["temperature"]
        if CONFIG.PROMPT_RESET_ON_TEMPERATURE is not None:
            options_dict["prompt_reset_on_temperature"] = CONFIG.PROMPT_RESET_ON_TEMPERATURE
        if CONFIG.CONDITION_ON_PREVIOUS_TEXT is not None:
            options_dict["condition_on_previous_text"] = CONFIG.CONDITION_ON_PREVIOUS_TEXT
        vad_parameters = {**self._vad_parameters(), **(options.get("vad") or {})}
        if vad_parameters and (vad_filter or CONFIG.BATCH_SIZE):
            options_dict["vad_parameters"] = vad_parameters
        beam_size = CONFIG.BEAM_SIZE or 5
        logger.debug("Transcribing with beam_size=%s batch_size=%s %s", beam_size, CONFIG.BATCH_SIZE, options_dict)
        if CONFIG.BATCH_SIZE:
            segment_generator, info = BatchedInferencePipeline(self.model).transcribe(
                audio, beam_size=beam_size, batch_size=CONFIG.BATCH_SIZE, **options_dict
            )
        else:
            segment_generator, info = self.model.transcribe(audio, beam_size=beam_size, **options_dict)
        logger.debug("Detected language %s (%.2f)", info.language, info.language_probability)
        return {
            "language": options_dict.get("language", info.language),
            # PATCH 3 and 4.
            "segments": _readable_cues(segment_generator, bool(word_timestamps)),
        }

    def _detect_language(self, audio, vad_filter=False):
        parameters = self._vad_parameters()
        language, probability, _ = self.model.detect_language(
            audio, vad_filter=vad_filter, vad_parameters=VadOptions(**parameters) if parameters else None
        )
        return language, probability

    @staticmethod
    def _vad_parameters():
        settings = {
            "threshold": CONFIG.VAD_THRESHOLD,
            "min_silence_duration_ms": CONFIG.VAD_MIN_SILENCE_MS,
            "speech_pad_ms": CONFIG.VAD_SPEECH_PAD_MS,
        }
        return {key: value for key, value in settings.items() if value is not None}
