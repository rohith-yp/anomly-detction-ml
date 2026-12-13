import { forwardRef, useEffect, useImperativeHandle, useRef, type VideoHTMLAttributes } from 'react';
import Hls from 'hls.js';

import { appendMediaToken, getAuthToken } from '../utils/api';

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

    // Media endpoints require auth; attach the token for tag-based playback.
    const tokenizedSrc = appendMediaToken(src);

    if (!isHlsSource(src)) {
      video.src = tokenizedSrc;
      if (autoPlay) {
        void video.play().catch(() => undefined);
      }
      return;
    }

    if (video.canPlayType('application/vnd.apple.mpegurl')) {
      // Native HLS (Safari): the playlist carries the token; relative segment
      // requests cannot, so server-HLS on Safari may need a same-origin deploy.
      video.src = tokenizedSrc;
      if (autoPlay) {
        void video.play().catch(() => undefined);
      }
      return;
    }

    if (!Hls.isSupported()) {
      video.src = tokenizedSrc;
      return;
    }

    const authToken = getAuthToken();
    const hls = new Hls({
      enableWorker: true,
      lowLatencyMode: true,
      // HLS.js fetches the playlist AND each segment via XHR; setting the bearer
      // header here authenticates every request, including relative segment
      // URLs that would otherwise drop a ?token= query param.
      xhrSetup: (xhr: XMLHttpRequest) => {
        if (authToken) xhr.setRequestHeader('Authorization', `Bearer ${authToken}`);
      },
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
      src={isHlsSource(src) ? undefined : appendMediaToken(src)}
      crossOrigin="anonymous"
      autoPlay={autoPlay}
      muted={muted}
      playsInline={playsInline}
      {...rest}
    />
  );
});
