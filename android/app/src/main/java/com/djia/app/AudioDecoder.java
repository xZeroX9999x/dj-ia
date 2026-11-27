package com.djia.app;

import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Map;

/**
 * Sustituto de ffmpeg en la APK: decodifica con los códecs de Android (MediaExtractor + MediaCodec)
 * y devuelve PCM mono float32 little-endian a outRate Hz, igual que "ffmpeg -ac 1 -ar outRate -f f32le".
 */
public class AudioDecoder {

    public static byte[] decode(String src, Map<String, String> headers, int outRate, int maxSec) throws Exception {
        MediaExtractor ex = new MediaExtractor();
        MediaCodec codec = null;
        try {
            if (headers != null && !headers.isEmpty()) ex.setDataSource(src, headers);
            else ex.setDataSource(src);
            MediaFormat fmt = null;
            for (int i = 0; i < ex.getTrackCount(); i++) {
                MediaFormat f = ex.getTrackFormat(i);
                String mime = f.getString(MediaFormat.KEY_MIME);
                if (mime != null && mime.startsWith("audio/")) {
                    ex.selectTrack(i);
                    fmt = f;
                    break;
                }
            }
            if (fmt == null) throw new Exception("sin pista de audio");
            codec = MediaCodec.createDecoderByType(fmt.getString(MediaFormat.KEY_MIME));
            codec.configure(fmt, null, null, 0);
            codec.start();

            int rate = fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE);
            int ch = fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
            boolean isFloat = false;
            long maxOut = (long) outRate * maxSec;
            ByteArrayOutputStream out = new ByteArrayOutputStream(outRate * 4 * 240);
            ByteBuffer one = ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN);
            // remuestreo con promedio por bloques (filtro de caja: evita casi todo el aliasing al bajar de 44,1/48 kHz)
            double sum = 0, next = 0;
            int cnt = 0;
            long inFrames = 0, outN = 0;
            boolean inDone = false;
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();

            while (outN < maxOut) {
                if (!inDone) {
                    int ii = codec.dequeueInputBuffer(10000);
                    if (ii >= 0) {
                        int n = ex.readSampleData(codec.getInputBuffer(ii), 0);
                        if (n < 0) {
                            codec.queueInputBuffer(ii, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                            inDone = true;
                        } else {
                            codec.queueInputBuffer(ii, 0, n, ex.getSampleTime(), 0);
                            ex.advance();
                        }
                    }
                }
                int oi = codec.dequeueOutputBuffer(info, 10000);
                if (oi == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    MediaFormat of = codec.getOutputFormat();
                    rate = of.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                    ch = of.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                    isFloat = of.containsKey(MediaFormat.KEY_PCM_ENCODING)
                            && of.getInteger(MediaFormat.KEY_PCM_ENCODING) == android.media.AudioFormat.ENCODING_PCM_FLOAT;
                    continue;
                }
                if (oi < 0) continue;
                ByteBuffer b = codec.getOutputBuffer(oi).order(ByteOrder.LITTLE_ENDIAN);
                b.position(info.offset);
                b.limit(info.offset + info.size);
                double step = (double) rate / outRate;
                int bytesPer = isFloat ? 4 : 2;
                int frames = info.size / (bytesPer * ch);
                for (int f = 0; f < frames && outN < maxOut; f++) {
                    float m = 0;
                    for (int c = 0; c < ch; c++) m += isFloat ? b.getFloat() : b.getShort() / 32768f;
                    sum += m / ch;
                    cnt++;
                    inFrames++;
                    if (inFrames >= next + step) {
                        one.clear();
                        one.putFloat((float) (sum / cnt));
                        out.write(one.array(), 0, 4);
                        outN++;
                        next += step;
                        sum = 0;
                        cnt = 0;
                    }
                }
                codec.releaseOutputBuffer(oi, false);
                if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) break;
            }
            if (outN == 0) throw new Exception("sin audio decodificado");
            return out.toByteArray();
        } finally {
            if (codec != null) {
                try { codec.stop(); } catch (Exception ignored) { }
                codec.release();
            }
            ex.release();
        }
    }
}
