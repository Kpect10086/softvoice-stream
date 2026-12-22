// One writer and one Core Audio consumer. Never read a microphone or change a route.
// Only the producer calls Python. The render callback never allocates or waits.
#include <AudioToolbox/AudioToolbox.h>
#include <mach/mach_time.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { RATE = 24000, LIMIT = 30 * RATE, START = 120 * RATE / 1000 };

typedef struct {
    AudioUnit unit;
    bool silent;
    _Atomic unsigned int available;
    _Atomic bool end, done, error;
    unsigned int consumed, gaps, missing, tail;
    bool starved, found;
    uint64_t start, signal_host;
    unsigned int signal_offset;
    int16_t samples[LIMIT];
} Output;

static OSStatus render(void *context, AudioUnitRenderActionFlags *flags,
                       const AudioTimeStamp *time, UInt32 bus, UInt32 frames,
                       AudioBufferList *buffers) {
    (void)bus;
    Output *out = context;
    if (buffers->mNumberBuffers != 1 || !buffers->mBuffers[0].mData ||
        buffers->mBuffers[0].mDataByteSize < frames * sizeof(float)) {
        atomic_store(&out->error, true);
        return kAudio_ParamError;
    }
    float *dst = buffers->mBuffers[0].mData;
    memset(dst, 0, sizeof(float) * frames);
    if (out->silent) *flags |= kAudioUnitRenderAction_OutputIsSilence;
    const bool end = atomic_load(&out->end);
    const unsigned int available = atomic_load(&out->available);
    if ((!end && available < START) || atomic_load(&out->done)) return noErr;
    const unsigned int left = available - out->consumed;
    const unsigned int n = left < frames ? left : frames;
    // Use the same threshold as the HTTP benchmark, including for muted runs.
    if (!out->found) {
        for (unsigned int i = 0; i < n; ++i) {
            int sample = out->samples[out->consumed + i];
            if (sample < -327 || sample > 327) {
                out->found = true;
                if (time->mFlags & kAudioTimeStampHostTimeValid) {
                    out->signal_host = time->mHostTime;
                    out->signal_offset = i;
                }
                break;
            }
        }
    }
    if (!out->silent) {
        for (unsigned int i = 0; i < n; ++i) {
            dst[i] = out->samples[out->consumed + i] / 32768.0f;
        }
    }
    out->consumed += n;
    if (end && out->consumed == available) {
        if (++out->tail >= 3) atomic_store(&out->done, true);
    } else if (n < frames) {
        if (!out->starved) ++out->gaps;
        out->starved = true;
        out->missing += frames - n;
    } else {
        out->starved = false;
    }
    return noErr;
}

void sv_close(Output *out) {
    if (!out) return;
    if (out->unit) {
        AudioOutputUnitStop(out->unit);
        AudioUnitUninitialize(out->unit);
        AudioComponentInstanceDispose(out->unit);
    }
    free(out);
}

Output *sv_open(int silent) {
    const AudioComponentDescription spec = {
        .componentType = kAudioUnitType_Output,
        .componentSubType = kAudioUnitSubType_DefaultOutput,
        .componentManufacturer = kAudioUnitManufacturer_Apple
    };
    AudioComponent component = AudioComponentFindNext(NULL, &spec);
    if (!component) return NULL;
    Output *out = calloc(1, sizeof(*out));
    if (!out) return NULL;
    out->silent = silent != 0;
    const AudioStreamBasicDescription mono = {
        .mSampleRate = RATE, .mFormatID = kAudioFormatLinearPCM,
        .mFormatFlags = kAudioFormatFlagsNativeFloatPacked | kAudioFormatFlagIsNonInterleaved,
        .mBytesPerPacket = 4, .mFramesPerPacket = 1, .mBytesPerFrame = 4,
        .mChannelsPerFrame = 1, .mBitsPerChannel = 32
    };
    const AURenderCallbackStruct cb = {render, out};
    if (AudioComponentInstanceNew(component, &out->unit) ||
        AudioUnitSetProperty(out->unit, kAudioUnitProperty_StreamFormat,
                             kAudioUnitScope_Input, 0, &mono, sizeof(mono)) ||
        AudioUnitSetProperty(out->unit, kAudioUnitProperty_SetRenderCallback,
                             kAudioUnitScope_Input, 0, &cb, sizeof(cb)) ||
        AudioUnitInitialize(out->unit) || AudioOutputUnitStart(out->unit)) {
        sv_close(out);
        return NULL;
    }
    out->start = mach_absolute_time();
    return out;
}

// Read only after sv_finish succeeds. Host time is a scheduling estimate.
double sv_signal_ms(Output *out) {
    mach_timebase_info_data_t scale;
    if (!atomic_load(&out->done) || out->signal_host < out->start ||
        mach_timebase_info(&scale) != KERN_SUCCESS || !scale.denom) return -1.0;
    return (out->signal_host - out->start) * (double)scale.numer / scale.denom / 1e6
         + out->signal_offset * 1000.0 / RATE;
}

int sv_write(Output *out, const int16_t *src, unsigned int count) {
    const unsigned int offset = atomic_load(&out->available);
    if (count > LIMIT - offset || atomic_load(&out->error) || atomic_load(&out->end)) return -1;
    memcpy(out->samples + offset, src, count * sizeof(int16_t));
    atomic_store(&out->available, offset + count);
    return 0;
}

int sv_finish(Output *out, unsigned int *gaps, unsigned int *missing) {
    atomic_store(&out->end, true);
    for (unsigned int i = 0; i < 3500; ++i) {
        if (atomic_load(&out->error)) return -1;
        if (atomic_load(&out->done)) {
            *gaps = out->gaps;
            *missing = out->missing;
            return (int) out->consumed;
        }
        usleep(10000);
    }
    return -1;
}
