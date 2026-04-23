import { forwardRef, useEffect, useImperativeHandle, useRef, type VideoHTMLAttributes } from 'react';
import Hls from 'hls.js';

type VideoProps = VideoHTMLAttributes<HTMLVideoElement>;

function isHlsSource(src?: string | null): boolean {
  return Boolean(src && src.toLowerCase().includes('.m3u8'));
}

export const HlsVideoPlayer = forwardRef<HTMLVideoElement, VideoProps>(function HlsVideoPlayer(
  { src, autoPlay, muted, playsInline, ...rest },
  forwardedRef
) {
  const localRef = useRef<HTMLVideoElement | null>(null);

  useImperativeHandle(forwardedRef, () => localRef.current as HTMLVideoElement, []);

  useEffect(() => {
    const video = localRef.current;
    if (!video) return;

    video.muted = Boolean(muted);
    video.playsInline = Boolean(playsInline);

    if (!src) {
      video.removeAttribute('src');
      video.load();
      return;
    }

    if (!isHlsSource(src)) {
      video.src = src;
      if (autoPlay) {
        void video.play().catch(() => undefined);
      }
      return;
    }

    if (video.canPlayType('application/vnd.apple.mpegurl')) {
      video.src = src;
      if (autoPlay) {
        void video.play().catch(() => undefined);
      }
      return;
    }

    if (!Hls.isSupported()) {
      video.src = src;
      return;
    }

    const hls = new Hls({
      enableWorker: true,
      lowLatencyMode: true,
    });
    hls.loadSource(src);
    hls.attachMedia(video);
    hls.on(Hls.Events.MANIFEST_PARSED, () => {
      if (autoPlay) {
        void video.play().catch(() => undefined);
      }
    });

    return () => {
      hls.destroy();
    };
  }, [autoPlay, muted, playsInline, src]);

  return (
    <video
      ref={localRef}
      src={isHlsSource(src) ? undefined : src}
      autoPlay={autoPlay}
      muted={muted}
      playsInline={playsInline}
      {...rest}
    />
  );
});
