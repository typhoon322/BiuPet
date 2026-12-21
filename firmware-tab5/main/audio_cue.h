#pragma once

void audio_cue_init(void);
void audio_play_completion(void);
void audio_announce_completion(const char *title);
void audio_play_wav(const unsigned char *data, int len);
int audio_record_wav(unsigned char *out, int cap, int seconds);
void audio_record_prepare(void);
void audio_record_stop(void);
